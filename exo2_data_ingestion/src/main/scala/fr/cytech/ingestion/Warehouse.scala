package fr.cytech.ingestion

import java.sql.{Connection, SQLException}

import scala.util.Using

import org.apache.spark.sql.DataFrame
import org.apache.spark.sql.functions._

/**
 * Branch 2: loads one cleaned month into the PostgreSQL data warehouse of exercise 3.
 *
 * It follows the monthly load procedure of exo3_sql_olap/creation.sql, which makes the load
 * idempotent (re-running a month replaces it):
 *   1. open the load in etl_load
 *   2. delete_month(year, month)
 *   3. append the trips to fact_trip (Spark JDBC)
 *   4. refresh_agg_month(year, month)
 *   5. close the load in etl_load (status and row counts)
 * If a step fails, the load is marked as failed and the error is raised again.
 */
object Warehouse {

  /** Columns written to fact_trip: the cleaned columns plus the two warehouse keys. */
  val FactColumns: Seq[String] = Cleaner.CleanColumns ++ Seq("pickup_date_id", "load_id")

  /** Number of parallel JDBC connections used to write the trips, and rows sent per batch. */
  val WriteConnections = 4
  val BatchSize = 10000

  /**
   * Adds the warehouse keys to the cleaned trips ("transformations in memory" of the subject).
   *
   *  - pickup_date_id: key of dim_date, YYYYMMDD. Computed from year / month / day of the
   *    pickup, which do not depend on the session time zone.
   *  - load_id: the etl_load row of this run (lineage).
   */
  def toFactRows(valid: DataFrame, loadId: Int): DataFrame = {
    val pickup = col("pickup_datetime")
    valid
      .withColumn("pickup_date_id", year(pickup) * 10000 + month(pickup) * 100 + dayofmonth(pickup))
      .withColumn("load_id", lit(loadId))
      .select(FactColumns.map(col): _*)
  }

  /**
   * Checks, before any heavy work, that PostgreSQL is reachable and that its calendar (dim_date)
   * covers the month: otherwise every insert would fail on the foreign key.
   */
  def checkReady(year: Int, month: Int): Unit = {
    val days =
      try Using.resource(WarehouseConfig.connection()) { conn =>
        queryLong(conn, "SELECT count(*) FROM dim_date WHERE year = ? AND month = ?", year, month)
      } catch {
        case e: SQLException => throw new IllegalStateException(
          s"cannot query the data warehouse at ${WarehouseConfig.Url} (is PostgreSQL running? " +
            "docker compose up -d at the root of the repo): " + e.getMessage, e)
      }
    if (days == 0)
      throw new IllegalStateException(f"dim_date has no day in $year-$month%02d: the warehouse calendar " +
        "(exo3_sql_olap/insertion.sql) covers 2020 to 2030")
  }

  /**
   * Loads the cleaned trips of one month.
   *
   * @param valid      cleaned trips (columns of Cleaner.CleanColumns)
   * @param counts     row counts of the cleaning, stored in etl_load
   * @param sourcePath raw parquet the trips come from, stored in etl_load
   * @return the load_id of this run
   */
  def load(valid: DataFrame, counts: Ingestion.Counts, sourcePath: String, year: Int, month: Int): Int =
    Using.resource(WarehouseConfig.connection()) { conn =>
      val loadId = openLoad(conn, sourcePath, year, month)
      println(s"Branch 2: load $loadId opened in etl_load")
      try {
        val deleted = queryLong(conn, "SELECT delete_month(?, ?)", year, month)
        println(s"Branch 2: $deleted trips of a previous load of this month deleted")

        println(s"Branch 2: writing ${counts.valid} trips to fact_trip ...")
        toFactRows(valid, loadId).write
          .mode("append") // the table already exists (exercise 3): Spark only inserts rows
          .option("numPartitions", WriteConnections)
          .option("batchsize", BatchSize)
          .jdbc(WarehouseConfig.Url, "fact_trip", WarehouseConfig.jdbcProperties)

        val aggregates = queryLong(conn, "SELECT refresh_agg_month(?, ?)", year, month)
        println(s"Branch 2: $aggregates rows written to agg_trip_daily")

        closeLoad(conn, loadId, "success", counts, Some(counts.valid))
        loadId
      } catch {
        case e: Throwable =>
          closeLoad(conn, loadId, "failed", counts, None)
          throw e
      }
    }

  // ---------------------------------------------------------------------------
  // etl_load
  // ---------------------------------------------------------------------------

  private def openLoad(conn: Connection, sourcePath: String, year: Int, month: Int): Int =
    Using.resource(conn.prepareStatement(
      "INSERT INTO etl_load (source_path, year, month) VALUES (?, ?, ?) RETURNING load_id")) { st =>
      st.setString(1, sourcePath)
      st.setInt(2, year)
      st.setInt(3, month)
      Using.resource(st.executeQuery()) { rs =>
        rs.next()
        rs.getInt(1)
      }
    }

  private def closeLoad(conn: Connection, loadId: Int, status: String, counts: Ingestion.Counts,
                        loaded: Option[Long]): Unit =
    Using.resource(conn.prepareStatement(
      """UPDATE etl_load
        |SET status = ?, rows_read = ?, rows_loaded = ?, rows_rejected = ?, finished_at = CURRENT_TIMESTAMP
        |WHERE load_id = ?""".stripMargin)) { st =>
      st.setString(1, status)
      st.setLong(2, counts.read)
      loaded match {
        case Some(n) => st.setLong(3, n)
        case None    => st.setNull(3, java.sql.Types.BIGINT)
      }
      st.setLong(4, counts.rejected)
      st.setInt(5, loadId)
      st.executeUpdate()
    }

  /** Runs a query returning a single number, with integer parameters. */
  private def queryLong(conn: Connection, sql: String, params: Int*): Long =
    Using.resource(conn.prepareStatement(sql)) { st =>
      params.zipWithIndex.foreach { case (value, i) => st.setInt(i + 1, value) }
      Using.resource(st.executeQuery()) { rs =>
        rs.next()
        rs.getLong(1)
      }
    }
}
