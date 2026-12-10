package fr.cytech.integration

import org.apache.spark.sql.SparkSession

/** Exercise 2 - Cleaning + multi-branch ingestion (single Spark job).
  *
  *   Parquet (RustFS nyc-raw)
  *     |-> Branch 1: validate against the TLC data dictionary -> clean parquet in RustFS (nyc-clean), for ML
  *     |-> Branch 2: in-memory transformations -> PostgreSQL DWH (snowflake tables from exercise 3)
  */
object Main {

  def main(args: Array[String]): Unit = {
    val spark = SparkSession.builder()
      .appName("ex2-clean-and-ingest")
      .master("local[*]")
      .config("spark.hadoop.fs.s3a.endpoint", sys.env.getOrElse("S3_ENDPOINT", "http://localhost:9000"))
      .config("spark.hadoop.fs.s3a.access.key", sys.env.getOrElse("S3_ACCESS_KEY", "rustfsadmin"))
      .config("spark.hadoop.fs.s3a.secret.key", sys.env.getOrElse("S3_SECRET_KEY", "rustfsadmin"))
      .config("spark.hadoop.fs.s3a.path.style.access", "true")
      .config("spark.hadoop.fs.s3a.connection.ssl.enabled", "false")
      .config("spark.hadoop.fs.s3a.impl", "org.apache.hadoop.fs.s3a.S3AFileSystem")
      .getOrCreate()

    val jdbcUrl = s"jdbc:postgresql://${sys.env.getOrElse("POSTGRES_HOST", "localhost")}:" +
      s"${sys.env.getOrElse("POSTGRES_PORT", "5432")}/${sys.env.getOrElse("POSTGRES_DB", "nyc_dwh")}"

    println(s"Spark ${spark.version} is up, DWH = $jdbcUrl")
    // TODO: branch 1 + branch 2

    spark.stop()
  }
}
