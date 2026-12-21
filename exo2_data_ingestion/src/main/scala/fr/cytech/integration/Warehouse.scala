package fr.cytech.integration

import java.sql.{DriverManager, Timestamp}
import java.util.Properties

import org.apache.spark.sql.functions._
import org.apache.spark.sql.{DataFrame, SaveMode}

import scala.util.Using

/** The PostgreSQL data warehouse (snowflake schema of exo3). Only `fact_trip` is written here:
  * the dimensions are loaded once by exo3's insertion.sql. */
object Warehouse {

  private def env(name: String, default: String): String = sys.env.getOrElse(name, default)

  private val url = s"jdbc:postgresql://${env("POSTGRES_HOST", "localhost")}:${env("POSTGRES_PORT", "5432")}/" +
    s"${env("POSTGRES_DB", "nyc_dwh")}?reWriteBatchedInserts=true"

  private val credentials = {
    val properties = new Properties()
    properties.setProperty("user",     env("POSTGRES_USER", "postgres"))
    properties.setProperty("password", env("POSTGRES_PASSWORD", "postgres"))
    properties.setProperty("driver",   "org.postgresql.Driver")
    properties
  }

  /** NYC TLC columns -> fact_trip columns. */
  def toFactTrip(trips: DataFrame): DataFrame = trips.select(
    col("VendorID").cast("int")             as "vendor_id",
    col("RatecodeID").cast("int")           as "rate_code_id",
    col("payment_type").cast("int")         as "payment_type_id",
    col("PULocationID").cast("int")         as "pu_zone_id",
    col("DOLocationID").cast("int")         as "do_zone_id",
    col("tpep_pickup_datetime")             as "pickup_datetime",
    col("tpep_dropoff_datetime")            as "dropoff_datetime",
    col("passenger_count").cast("int")      as "passenger_count",
    col("trip_distance")                    as "trip_distance",
    col("store_and_fwd_flag")               as "store_and_fwd_flag",
    col("fare_amount")                      as "fare_amount",
    col("extra")                            as "extra",
    col("mta_tax")                          as "mta_tax",
    col("tip_amount")                       as "tip_amount",
    col("tolls_amount")                     as "tolls_amount",
    col("improvement_surcharge")            as "improvement_surcharge",
    col("congestion_surcharge")             as "congestion_surcharge",
    col("Airport_fee")                      as "airport_fee",
    col("cbd_congestion_fee")               as "cbd_congestion_fee",
    col("total_amount")                     as "total_amount"
  )

  /** Replaces the month in fact_trip, so running the job twice never duplicates trips. */
  def load(trips: DataFrame, month: Month): Unit = {
    deleteMonth(month)

    toFactTrip(trips)
      .write
      .mode(SaveMode.Append)
      .option("batchsize", 10000)
      .option("numPartitions", 4)
      .jdbc(url, "fact_trip", credentials)
  }

  private def deleteMonth(month: Month): Unit =
    Using.resource(DriverManager.getConnection(url, credentials)) { connection =>
      val delete = connection.prepareStatement(
        "DELETE FROM fact_trip WHERE pickup_datetime >= ? AND pickup_datetime < ?")

      delete.setTimestamp(1, Timestamp.valueOf(month.start))
      delete.setTimestamp(2, Timestamp.valueOf(month.end))
      delete.executeUpdate()
    }
}
