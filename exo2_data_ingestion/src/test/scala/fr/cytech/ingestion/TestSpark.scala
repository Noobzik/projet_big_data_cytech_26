package fr.cytech.ingestion

import org.apache.spark.sql.SparkSession

/**
 * Local Spark session shared by all the test suites (no RustFS, no PostgreSQL).
 * It is stopped when the test JVM exits.
 */
object TestSpark {

  lazy val spark: SparkSession = {
    val session = SparkSession.builder()
      .appName("exo2-tests")
      .master("local[1]")
      .config("spark.ui.enabled", "false")
      .config("spark.sql.shuffle.partitions", "1")
      .config("spark.sql.session.timeZone", "UTC") // same as SparkConfig
      .getOrCreate()
    session.sparkContext.setLogLevel("WARN")
    session
  }
}
