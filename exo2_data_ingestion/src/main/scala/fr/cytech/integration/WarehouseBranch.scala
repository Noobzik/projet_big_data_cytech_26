package fr.cytech.integration

import java.sql.{Connection, DriverManager, Timestamp}
import java.time.Instant
import java.util.Properties

import org.apache.spark.sql.{DataFrame, SaveMode, SparkSession}

import scala.util.Using

/** Branche 2, charge les courses valides d'un mois dans la table de faits du Data Warehouse.
  *
  * Le job transforme les courses et contrôle les clés en mémoire, crée puis vide la partition du mois, écrit en JDBC en
  * parallèle, vérifie le nombre de lignes chargées et note le tout dans etl_load_log et etl_rejection_stats.
  */
final class WarehouseBranch(config: JobConfig) {

  private val FactTable = "fact_trip"

  /** Vérifie que la base répond et que le modèle de l'Ex 3 existe, sinon arrête le job avec un message clair. */
  def checkConnection(): Unit = {
    val factTable =
      try withConnection(connection => Option(queryString(connection, s"SELECT to_regclass('$FactTable')::text")))
      catch {
        case e: java.sql.SQLException =>
          throw new IllegalStateException(
            s"PostgreSQL injoignable (${config.postgresHost}:${config.postgresPort}) : lancer docker compose up -d " +
              s"(${e.getMessage})",
            e
          )
      }
    if (factTable.isEmpty)
      throw new IllegalStateException(s"la table $FactTable n'existe pas : creation.sql (Ex 3) n'a pas été exécuté")
  }

  /** Charge le mois du bilan et renvoie le nombre de lignes de sa partition après chargement. */
  def load(spark: SparkSession, validTrips: DataFrame, report: QualityReport, startedAt: Instant): Long = {
    val facts = FactTransformations.toFactRows(validTrips)

    // 1. Chaque clé doit exister dans sa dimension, sinon on s'arrête avant d'écrire quoi que ce soit
    val dimensions = FactTransformations.DimensionKeys.map(_.dimensionTable).distinct
      .map(table => table -> spark.read.jdbc(config.jdbcUrl, table, connectionProperties))
      .toMap
    val missing = FactTransformations.missingKeys(facts, dimensions)
    if (missing.nonEmpty) {
      val details = missing.map { case (key, values) => s"${key.factColumn} absents de ${key.dimensionTable} : " +
        values.mkString(", ") }
      throw new IllegalStateException(s"clés inconnues des dimensions, rien n'a été chargé (${details.mkString(" ; ")})")
    }

    // 2. Partition du mois créée si besoin puis vidée, relancer le job remplace donc le mois sans doublon
    val partition = withConnection { connection =>
      val name = queryString(connection, "SELECT ensure_fact_trip_partition(?)", java.sql.Date.valueOf(report.month.atDay(1)))
      execute(connection, s"""TRUNCATE TABLE "$name"""")
      name
    }

    // 3. Écriture JDBC sur plusieurs connexions en parallèle, par lots de 10 000 lignes
    facts.repartition(config.jdbcWritePartitions).write.mode(SaveMode.Append).jdbc(config.jdbcUrl, FactTable,
      connectionProperties)

    // 4. Contrôle et suivi du chargement
    withConnection { connection =>
      val loaded = queryString(connection, s"""SELECT count(*)::text FROM "$partition"""").toLong
      execute(connection, s"""ANALYZE "$partition"""")
      recordLoad(connection, report, loaded, startedAt)
      loaded
    }
  }

  /** Recalcule les agrégats du tableau de bord (vues matérialisées de l'Ex 3), une fois tous les mois chargés. */
  def refreshDashboardViews(): Unit = withConnection(connection => execute(connection, "SELECT refresh_dashboard_views()"))

  private def recordLoad(connection: Connection, report: QualityReport, loaded: Long, startedAt: Instant): Unit = {
    val month = java.sql.Date.valueOf(report.month.atDay(1))
    connection.setAutoCommit(false)
    try {
      Using.resource(connection.prepareStatement(
        """INSERT INTO etl_load_log (source_month, source_file, rows_read, rows_valid, rows_rejected, rows_loaded,
          |                          started_at) VALUES (?, ?, ?, ?, ?, ?, ?)""".stripMargin)) { insert =>
        insert.setDate(1, month)
        insert.setString(2, config.rawUri(report.month))
        insert.setLong(3, report.rowsRead)
        insert.setLong(4, report.rowsValid)
        insert.setLong(5, report.rowsRejected)
        insert.setLong(6, loaded)
        insert.setTimestamp(7, Timestamp.from(startedAt))
        insert.executeUpdate()
      }
      Using.resource(connection.prepareStatement("DELETE FROM etl_rejection_stats WHERE source_month = ?")) { delete =>
        delete.setDate(1, month)
        delete.executeUpdate()
      }
      Using.resource(connection.prepareStatement(
        "INSERT INTO etl_rejection_stats (source_month, rule_code, rows_rejected) VALUES (?, ?, ?)")) { insert =>
        report.rejectionsByRule.foreach { case (rule, count) =>
          insert.setDate(1, month)
          insert.setString(2, rule)
          insert.setLong(3, count)
          insert.addBatch()
        }
        insert.executeBatch()
      }
      connection.commit()
    } catch {
      case e: Throwable =>
        connection.rollback()
        throw e
    }
  }

  private def connectionProperties: Properties = {
    val properties = new Properties()
    properties.put("user", config.postgresUser)
    properties.put("password", config.postgresPassword)
    properties.put("driver", "org.postgresql.Driver")
    properties.put("batchsize", "10000")
    properties
  }

  private def withConnection[A](body: Connection => A): A =
    Using.resource(DriverManager.getConnection(config.jdbcUrl, config.postgresUser, config.postgresPassword))(body)

  private def execute(connection: Connection, sql: String): Unit =
    Using.resource(connection.createStatement())(_.execute(sql))

  /** Première colonne de la première ligne d'une requête, en texte (null si la valeur est nulle). */
  private def queryString(connection: Connection, sql: String, parameters: AnyRef*): String =
    Using.resource(connection.prepareStatement(sql)) { statement =>
      parameters.zipWithIndex.foreach { case (value, index) => statement.setObject(index + 1, value) }
      Using.resource(statement.executeQuery()) { result =>
        result.next()
        result.getString(1)
      }
    }
}
