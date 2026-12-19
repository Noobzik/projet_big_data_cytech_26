package fr.cytech.integration

import org.apache.spark.sql.{DataFrame, SparkSession}
import org.apache.spark.sql.functions._
import java.time.LocalDate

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

  def main(args: Array[String]): Unit = {
    val year  = if (args.length >= 1) args(0).toInt else 2025
    val month = if (args.length >= 2) args(1).toInt else 1

    val input  = s"s3a://nyc-taxi/nyc_raw/${fileName(year, month)}"
    val output = s"s3a://nyc-taxi/nyc_clean/${fileName(year, month)}"

    val spark = createSparkSession()
    spark.sparkContext.setLogLevel("WARN")

    try {
      val raw = spark.read.parquet(input)
      val cleaned = cleanData(raw, year, month)
      cleaned.write.mode("overwrite").parquet(output)

      println(s"Lignes brutes    : ${raw.count()}")
      println(s"Lignes valides   : ${spark.read.parquet(output).count()}")
      println(s"Parquet écrit    : $output")
    } finally {
      spark.stop()
    }
  }
}