package fr.cytech.integration

import org.apache.spark.sql.SparkSession

/** Exercise 1 - Data collection: NYC TLC parquet -> data/raw -> RustFS (bucket nyc-raw, prefix nyc_raw/).
  *
  * TODO
  *   1. Download one monthly yellow-taxi parquet into data/raw
  *   2. Upload it to RustFS under nyc_raw/
  *   3. Download directly into RustFS (no local copy)
  */
object Main {

  def main(args: Array[String]): Unit = {
    val spark = SparkSession.builder()
      .appName("ex1-data-collection")
      .master("local[*]")
      .config("spark.hadoop.fs.s3a.endpoint", sys.env.getOrElse("S3_ENDPOINT", "http://localhost:9000"))
      .config("spark.hadoop.fs.s3a.access.key", sys.env.getOrElse("S3_ACCESS_KEY", "rustfsadmin"))
      .config("spark.hadoop.fs.s3a.secret.key", sys.env.getOrElse("S3_SECRET_KEY", "rustfsadmin"))
      .config("spark.hadoop.fs.s3a.path.style.access", "true")
      .config("spark.hadoop.fs.s3a.connection.ssl.enabled", "false")
      .config("spark.hadoop.fs.s3a.impl", "org.apache.hadoop.fs.s3a.S3AFileSystem")
      .getOrCreate()

    println(s"Spark ${spark.version} is up")
    // TODO: implementation

    spark.stop()
  }
}
