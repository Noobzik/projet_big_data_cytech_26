package fr.cytech.integration

import org.apache.spark.sql.{DataFrame, SparkSession}
import org.apache.spark.sql.functions._
import java.time.LocalDate


import java.sql.DriverManager
import java.util.Properties
import scala.util.Using


object Main {

  def createSparkSession(): SparkSession = {
    SparkSession.builder()
      .appName("Exo2-DataIngestion")
      .master("local[*]")
      .config("spark.hadoop.fs.s3a.access.key", "rustfsadmin")
      .config("spark.hadoop.fs.s3a.secret.key", "rustfsadmin")
      .config("spark.hadoop.fs.s3a.endpoint", "http://localhost:9000")
      .config("spark.hadoop.fs.s3a.path.style.access", "true")
      .config("spark.hadoop.fs.s3a.connection.ssl.enabled", "false")
      .getOrCreate()
  }

  def fileName(year: Int, month: Int): String =
    f"yellow_tripdata_$year-$month%02d.parquet"

  // on garde uniquement les lignes qui respectent le contrat de New York

  def cleanData(df: DataFrame, year: Int, month: Int): DataFrame = {
    val monthStart = LocalDate.of(year, month, 1)
    val monthEnd = monthStart.plusMonths(1)

    df
      .na.drop(Seq("passenger_count", "RatecodeID", "store_and_fwd_flag"))
      .filter(col("VendorID").isin(1, 2, 6, 7))
      .filter(col("RatecodeID").isin(1, 2, 3, 4, 5, 6, 99))
      .filter(col("payment_type").isin(1,2,3,4,5,6))
      .filter(col("store_and_fwd_flag").isin("Y","N"))
      .filter(col("PULocationID").between(1, 265) && col("DOLocationID").between(1, 265))
      .filter(col("tpep_pickup_datetime") >= lit(monthStart.toString) &&
        col("tpep_pickup_datetime") <  lit(monthEnd.toString))
      .filter(col("tpep_dropoff_datetime") > col("tpep_pickup_datetime"))
      .filter(col("passenger_count") > 0)
      .filter(col("trip_distance") > 0 && col("trip_distance") < 100)
      .filter(col("fare_amount") >= 0 && col("total_amount") > 0)
  }
  def toFactTrip(spark: SparkSession, cleaned: DataFrame): DataFrame = {
    cleaned.createOrReplaceTempView("clean_trips")
    spark.sql("""
      SELECT
        CAST(date_format(tpep_pickup_datetime, 'yyyyMMdd') AS INT) AS pickup_date_id,
        VendorID                  AS vendor_id,
        CAST(RatecodeID AS INT)   AS rate_code_id,
        CAST(payment_type AS INT) AS payment_type_id,
        PULocationID              AS pu_location_id,
        DOLocationID              AS do_location_id,
        tpep_pickup_datetime      AS pickup_datetime,
        tpep_dropoff_datetime     AS dropoff_datetime,
        store_and_fwd_flag,
        CAST(passenger_count AS INT) AS passenger_count,
        trip_distance,
        fare_amount,
        extra,
        mta_tax,
        tip_amount,
        tolls_amount,
        improvement_surcharge,
        congestion_surcharge,
        Airport_fee               AS airport_fee,
        cbd_congestion_fee,
        total_amount
      FROM clean_trips
    """)
  }

  def deleteMonth(jdbcUrl: String, user: String, password: String, year: Int, month: Int): Unit = {
    val firstDay = year * 10000 + month * 100 + 1
    val lastDay  = year * 10000 + month * 100 + 31
    Using(DriverManager.getConnection(jdbcUrl, user, password)) { connection =>
      val statement = connection.prepareStatement("DELETE FROM fact_trip WHERE pickup_date_id BETWEEN ? AND ?")
      statement.setInt(1, firstDay)
      statement.setInt(2, lastDay)
      statement.executeUpdate()
    }.get
  }

  def writeToPostgres(df: DataFrame, jdbcUrl: String, user: String, password: String): Unit = {
    val properties = new Properties()
    properties.setProperty("user", user)
    properties.setProperty("password", password)
    properties.setProperty("driver", "org.postgresql.Driver")
    df.write.mode("append").jdbc(jdbcUrl, "fact_trip", properties)
  }

  def main(args: Array[String]): Unit = {
    val year  = if (args.length >= 1) args(0).toInt else 2025
    val month = if (args.length >= 2) args(1).toInt else 1

    val input  = s"s3a://nyc-taxi/nyc_raw/${fileName(year, month)}"
    val output = s"s3a://nyc-taxi/nyc_clean/${fileName(year, month)}"

    val jdbcUrl  = sys.env.getOrElse("POSTGRES_URL", "jdbc:postgresql://localhost:5432/nyc_dwh")
    val user     = sys.env.getOrElse("POSTGRES_USER", "nyc")
    val password = sys.env.getOrElse("POSTGRES_PASSWORD", "nyc")

    val spark = createSparkSession()
    spark.sparkContext.setLogLevel("WARN")

    try {
      val raw     = spark.read.parquet(input)
      val cleaned = cleanData(raw, year, month).cache()
      cleaned.write.mode("overwrite").parquet(output)

      deleteMonth(jdbcUrl, user, password, year, month)
      writeToPostgres(toFactTrip(spark, cleaned), jdbcUrl, user, password)

      println(s"Lignes brutes  : ${raw.count()}")
      println(s"Lignes valides : ${cleaned.count()}")
    } finally {
      spark.stop()
    }
  }
}