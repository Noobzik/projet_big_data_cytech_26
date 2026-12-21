package fr.cytech.integration

import java.io.InputStream
import java.net.URI

import org.apache.hadoop.fs.{FileSystem, Path}
import org.apache.spark.sql.SparkSession

/** The `nyc_raw/` folder of the RustFS data lake, reached by Spark through S3A. */
final class DataLake(spark: SparkSession, bucket: String) extends AutoCloseable {

  private val fs = FileSystem.get(URI.create(s"s3a://$bucket/"), spark.sparkContext.hadoopConfiguration)

  def pathOf(month: String): Path = new Path(s"s3a://$bucket/nyc_raw/${TlcSource.fileName(month)}")

  def contains(month: String): Boolean = fs.exists(pathOf(month))

  def write(month: String, in: InputStream): Long = Transfer.write(in, fs, pathOf(month))

  def countRows(month: String): Long = spark.read.parquet(pathOf(month).toString).count()

  override def close(): Unit = spark.stop()
}

object DataLake {

  private def env(name: String, default: String): String = sys.env.getOrElse(name, default)

  /** Same S3A settings as the course template. Defaults match docker-compose.yml. */
  def connect(): DataLake = {
    val spark = SparkSession.builder()
      .appName("exo1_data_retrieval")
      .master("local[*]")
      .config("spark.hadoop.fs.s3a.endpoint",                     env("S3_ENDPOINT", "http://localhost:9000"))
      .config("spark.hadoop.fs.s3a.access.key",                   env("S3_ACCESS_KEY", "rustfsadmin"))
      .config("spark.hadoop.fs.s3a.secret.key",                   env("S3_SECRET_KEY", "rustfsadmin"))
      .config("spark.hadoop.fs.s3a.path.style.access",            "true")
      .config("spark.hadoop.fs.s3a.connection.ssl.enabled",       "false")
      .config("spark.hadoop.fs.s3a.attempts.maximum",             "1")
      .config("spark.hadoop.fs.s3a.connection.establish.timeout", "15000")
      .config("spark.hadoop.fs.s3a.connection.timeout",           "15000")
      .config("spark.hadoop.fs.s3a.fast.upload.buffer",           "bytebuffer")
      .getOrCreate()

    spark.sparkContext.setLogLevel("WARN")
    new DataLake(spark, env("S3_BUCKET_RAW", "nyc-raw"))
  }
}
