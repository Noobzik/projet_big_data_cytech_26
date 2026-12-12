package fr.cytech.ingestion

import java.util.TimeZone

import org.apache.spark.sql.SparkSession

/** Spark and RustFS (S3-compatible data lake) settings for exercise 2. */
object SparkConfig {

  val Endpoint  = "http://localhost:9000/"
  val AccessKey = "rustfsadmin"
  val SecretKey = "rustfsadmin"

  /** Bucket holding the raw NYC taxi parquet files written by exercise 1. */
  val RawBucket = "nyc-raw"

  /** Bucket holding the cleaned trips written by branch 1 (read by exercise 5). */
  val CleanBucket = "nyc-clean"

  /** Folder of one month of raw trips, as written by exercise 1. */
  def rawMonthPath(year: Int, month: Int): String =
    f"s3a://$RawBucket/yellow/year=$year%04d/month=$month%02d/"

  /** Folder of one month of clean trips (same layout as the raw data). */
  def cleanMonthPath(year: Int, month: Int): String =
    f"s3a://$CleanBucket/yellow/year=$year%04d/month=$month%02d/"

  /**
   * Folder where Spark writes its temporary files (shuffle, spills).
   * Kept inside the repo's data/ folder (ignored by git) instead of the system temp folder.
   */
  val LocalDir = "../data/tmp/spark"

  /**
   * Creates a local SparkSession able to read and write s3a:// paths on RustFS.
   *
   * Time zone: the trip times have no time zone (New York local time), but two layers convert
   * them through a time zone, which defaults to the computer's. In Europe/Paris,
   * 2024-03-31 02:00-02:59 does not exist (daylight saving time) and is shifted by one hour:
   *  - Spark SQL functions (timestampdiff, unix_timestamp, ...) use the session time zone;
   *  - the JDBC writer of branch 2 uses the time zone of the JVM (java.util.TimeZone).
   * Both are set to UTC, which has no daylight saving time, so the times are written unchanged
   * and the results do not depend on the computer the job runs on.
   */
  def sparkSession(appName: String): SparkSession = {
    TimeZone.setDefault(TimeZone.getTimeZone("UTC"))
    val spark = SparkSession.builder()
      .appName(appName)
      .master("local[*]")
      .config("spark.local.dir", LocalDir)
      .config("spark.sql.session.timeZone", "UTC")
      // same setting for the executors if the job is sent to a cluster (spark-submit)
      .config("spark.executor.extraJavaOptions", "-Duser.timezone=UTC")
      .config("spark.hadoop.fs.s3a.access.key", AccessKey)
      .config("spark.hadoop.fs.s3a.secret.key", SecretKey)
      .config("spark.hadoop.fs.s3a.endpoint", Endpoint)
      .config("spark.hadoop.fs.s3a.path.style.access", "true")
      .config("spark.hadoop.fs.s3a.connection.ssl.enabled", "false")
      .config("spark.hadoop.fs.s3a.attempts.maximum", "1")
      .config("spark.hadoop.fs.s3a.connection.establish.timeout", "6000")
      .config("spark.hadoop.fs.s3a.connection.timeout", "5000")
      // buffer uploads in memory instead of local temp files (avoids the Hadoop local FS on Windows)
      .config("spark.hadoop.fs.s3a.fast.upload.buffer", "bytebuffer")
      .getOrCreate()
    spark.sparkContext.setLogLevel("WARN")
    spark
  }
}
