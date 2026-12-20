package fr.cytech.integration

import org.apache.spark.sql.SparkSession

/** Une seule SparkSession locale pour toutes les suites de la JVM de test, avec les réglages du job. */
trait SparkTestSession {
  def spark: SparkSession = SparkTestSession.spark
}

object SparkTestSession {
  lazy val spark: SparkSession = {
    val session = SparkSession.builder()
      .master("local[2]")
      .appName("exo2_tests")
      .config("spark.ui.enabled", "false")
      .config("spark.sql.shuffle.partitions", "1")
      .config(SparkSettings.SessionConf)
      .getOrCreate()
    session.sparkContext.setLogLevel("WARN")
    session
  }
}
