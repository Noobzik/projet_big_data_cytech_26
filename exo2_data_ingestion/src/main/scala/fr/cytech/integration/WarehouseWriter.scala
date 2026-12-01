package fr.cytech.integration

import java.sql.{Connection, Date, DriverManager}
import java.time.YearMonth
import java.util.Properties

import scala.util.Using

import org.apache.logging.log4j.LogManager
import org.apache.spark.sql.{DataFrame, SaveMode, SparkSession}

/**
 * Branche 2 de l'exo 2 : écrit les courses validées du mois dans fact_trip (modèle en flocon de l'exo 3)
 * et tient à jour les tables de suivi ops.ingestion_log et ops.dq_metrics lues par le dashboard.
 *
 * Relancer un mois le remplace : ses lignes de fact_trip sont supprimées avant l'écriture. La suppression
 * et l'écriture Spark (plusieurs connexions en parallèle) ne sont pas dans une même transaction : si le job
 * échoue entre les deux, ops.ingestion_log passe à « failed » et il suffit de relancer le mois.
 */
final class WarehouseWriter(spark: SparkSession, config: WarehouseConfig) extends ValidatedSink {

  private val log = LogManager.getLogger(getClass)

  /** Taille des lots d'INSERT et nombre de connexions d'écriture en parallèle. */
  private val BatchSize = 10000
  private val WriterConnections = 8

  private def properties: Properties = {
    val props = new Properties()
    props.setProperty("user", config.user)
    props.setProperty("password", config.password)
    props.setProperty("driver", "org.postgresql.Driver")
    props
  }

  private def withConnection[A](body: Connection => A): A =
    Using.resource(DriverManager.getConnection(config.jdbcUrl, properties))(body)

  override def write(valid: DataFrame, month: YearMonth): Unit = {
    updateLog(month, "started")
    ensureDates(month)

    val facts = FactTrip.build(valid, readDimensions(), month)
    val unresolved = FactTrip.unresolved(facts).count()
    if (unresolved > 0)
      throw new IllegalStateException(
        s"$unresolved courses de $month ont un identifiant absent des dimensions de l'exo 3 " +
          "(fournisseur, tarif, paiement ou zone) : contrat YAML et insertion.sql ne sont plus alignés.")

    val deleted = deleteMonth(month)
    if (deleted > 0) log.info(s"fact_trip : $deleted lignes de $month supprimées avant réécriture")

    facts
      .repartition(WriterConnections)
      .write
      .mode(SaveMode.Append)
      .option("batchsize", BatchSize.toString)
      .jdbc(config.jdbcUrl, "public.fact_trip", properties)
    log.info(s"fact_trip : courses de $month écrites dans ${config.database}")
  }

  /** À appeler après une ingestion réussie : comptages du mois et rejets par règle, pour le dashboard. */
  def recordSuccess(report: IngestionReport): Unit = {
    updateLog(report.month, "success", Some((report.read, report.valid, report.rejected)))
    withConnection { conn =>
      Using.resource(conn.prepareStatement(
        """INSERT INTO ops.dq_metrics (source_month, rule_name, rejected_rows)
          |VALUES (?, ?, ?)
          |ON CONFLICT (source_month, rule_name)
          |DO UPDATE SET rejected_rows = EXCLUDED.rejected_rows, measured_at = CURRENT_TIMESTAMP""".stripMargin)) { st =>
        report.rejectsByReason.foreach { case (rule, rejected) =>
          st.setDate(1, firstDay(report.month))
          st.setString(2, rule)
          st.setLong(3, rejected)
          st.addBatch()
        }
        st.executeBatch()
      }
    }
  }

  /** À appeler si l'ingestion échoue : le dashboard montre le mois en échec. */
  def recordFailure(month: YearMonth): Unit = updateLog(month, "failed")

  private def firstDay(month: YearMonth): Date = Date.valueOf(month.atDay(1))

  /** Une ligne par mois dans ops.ingestion_log, mise à jour à chaque étape (started, puis success ou failed). */
  private def updateLog(month: YearMonth, status: String, counts: Option[(Long, Long, Long)] = None): Unit =
    withConnection { conn =>
      Using.resource(conn.prepareStatement(
        """INSERT INTO ops.ingestion_log (source_month, status, rows_read, rows_valid, rows_rejected)
          |VALUES (?, ?, ?, ?, ?)
          |ON CONFLICT (source_month) DO UPDATE SET
          |  status = EXCLUDED.status,
          |  rows_read = EXCLUDED.rows_read,
          |  rows_valid = EXCLUDED.rows_valid,
          |  rows_rejected = EXCLUDED.rows_rejected,
          |  ingested_at = CURRENT_TIMESTAMP""".stripMargin)) { st =>
        val (read, valid, rejected) = counts.getOrElse((0L, 0L, 0L))
        st.setDate(1, firstDay(month))
        st.setString(2, status)
        st.setLong(3, read)
        st.setLong(4, valid)
        st.setLong(5, rejected)
        st.executeUpdate()
      }
    }

  /**
   * insertion.sql ne charge dim_date que d'octobre 2024 à mars 2025. Pour pouvoir ingérer n'importe quel mois,
   * on ajoute les jours manquants du mois, avec les mêmes calculs que insertion.sql (sans toucher aux existants).
   */
  private def ensureDates(month: YearMonth): Unit = withConnection { conn =>
    Using.resource(conn.prepareStatement(
      """INSERT INTO dim_date (date_key, day_of_month, month_num, year_num, day_of_week, is_weekend)
        |SELECT day::DATE,
        |       EXTRACT(DAY FROM day)::SMALLINT,
        |       EXTRACT(MONTH FROM day)::SMALLINT,
        |       EXTRACT(YEAR FROM day)::SMALLINT,
        |       EXTRACT(ISODOW FROM day)::SMALLINT,
        |       EXTRACT(ISODOW FROM day) IN (6, 7)
        |FROM generate_series(?::DATE, ?::DATE, INTERVAL '1 day') AS dates(day)
        |ON CONFLICT (date_key) DO NOTHING""".stripMargin)) { st =>
      st.setDate(1, firstDay(month))
      st.setDate(2, Date.valueOf(month.atEndOfMonth()))
      st.executeUpdate()
    }
  }

  private def deleteMonth(month: YearMonth): Int = withConnection { conn =>
    Using.resource(conn.prepareStatement("DELETE FROM fact_trip WHERE source_year = ? AND source_month = ?")) { st =>
      st.setInt(1, month.getYear)
      st.setInt(2, month.getMonthValue)
      st.executeUpdate()
    }
  }

  private def readTable(query: String): DataFrame =
    spark.read.jdbc(config.jdbcUrl, s"($query) AS dim", properties)

  private def readDimensions(): Dimensions = Dimensions(
    vendor = readTable("SELECT vendor_id, vendor_key FROM dim_vendor"),
    rateCode = readTable("SELECT rate_code_id, rate_code_key FROM dim_rate_code"),
    paymentType = readTable("SELECT payment_type_id, payment_type_key FROM dim_payment_type"),
    location = readTable("SELECT location_id, location_key FROM dim_location")
  )
}
