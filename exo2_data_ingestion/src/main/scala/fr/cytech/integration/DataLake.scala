package fr.cytech.integration

import org.apache.spark.sql.functions.lit
import org.apache.spark.sql.{DataFrame, SaveMode, SparkSession}

/** The RustFS data lake: raw files written by exo1, clean files for the ML team. */
final class DataLake(val spark: SparkSession) extends AutoCloseable {

  private val rawBucket   = sys.env.getOrElse("S3_BUCKET_RAW", "nyc-raw")
  private val cleanBucket = sys.env.getOrElse("S3_BUCKET_CLEAN", "nyc-clean")

  val cleanPath = s"s3a://$cleanBucket/yellow_tripdata"

  def readRaw(month: Month): DataFrame = spark.read.parquet(s"s3a://$rawBucket/nyc_raw/${month.fileName}")

  /** Writes one month as `year=YYYY/month=M` partitions, replacing only that month. */
  def writeClean(trips: DataFrame, month: Month): Unit =
    trips
      .withColumn("year",  lit(month.year))
      .withColumn("month", lit(month.month))
      .write
      .mode(SaveMode.Overwrite)
      .partitionBy("year", "month")
      .parquet(cleanPath)

  override def close(): Unit = spark.stop()
}

object DataLake {

  private def env(name: String, default: String): String = sys.env.getOrElse(name, default)

  /** Same S3A settings as the course template. Defaults match docker-compose.yml. */
  def connect(): DataLake = {
    val spark = SparkSession.builder()
      .appName("exo2_data_ingestion")
      .master("local[*]")
      .config("spark.driver.host",                                "localhost")
      .config("spark.driver.bindAddress",                         "127.0.0.1")
      .config("spark.hadoop.fs.s3a.endpoint",                     env("S3_ENDPOINT", "http://localhost:9000"))
      .config("spark.hadoop.fs.s3a.access.key",                   env("S3_ACCESS_KEY", "rustfsadmin"))
      .config("spark.hadoop.fs.s3a.secret.key",                   env("S3_SECRET_KEY", "rustfsadmin"))
      .config("spark.hadoop.fs.s3a.path.style.access",            "true")
      .config("spark.hadoop.fs.s3a.connection.ssl.enabled",       "false")
      .config("spark.hadoop.fs.s3a.attempts.maximum",             "1")
      .config("spark.hadoop.fs.s3a.connection.establish.timeout", "15000")
      .config("spark.hadoop.fs.s3a.connection.timeout",           "15000")
      .config("spark.hadoop.fs.s3a.directory.marker.retention",   "delete")
      .config("spark.sql.sources.partitionOverwriteMode",         "dynamic")
      .config("spark.sql.session.timeZone",                       "UTC")
      .config("spark.sql.debug.maxToStringFields",                "100")
      .getOrCreate()

    spark.sparkContext.setLogLevel("WARN")
    new DataLake(spark)
  }
}
