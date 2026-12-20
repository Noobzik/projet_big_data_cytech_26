import org.apache.spark.sql.{DataFrame, SparkSession}
import org.scalatest.{BeforeAndAfterAll, Suite}

/** Petit jeu synthétique : les tests ne téléchargent aucun mois TLC. */
trait SparkPourTests extends BeforeAndAfterAll { self: Suite =>
  protected var spark: SparkSession = _

  override protected def beforeAll(): Unit = {
    super.beforeAll()
    spark = SparkSession.builder().master("local[2]").appName("Tests-ingestion-taxis")
      .config("spark.ui.enabled", "false")
      .config("spark.driver.host", "127.0.0.1")
      .config("spark.driver.bindAddress", "127.0.0.1")
      .config("spark.sql.session.timeZone", "UTC")
      .config("spark.sql.shuffle.partitions", "2")
      .getOrCreate()
    spark.sparkContext.setLogLevel("ERROR")
  }

  protected def course: DataFrame = spark.sql(
    """SELECT 1 AS VendorID,
      |TIMESTAMP_NTZ '2026-09-30 23:59:59.250000' AS tpep_pickup_datetime,
      |TIMESTAMP_NTZ '2026-10-01 00:00:01.750000' AS tpep_dropoff_datetime,
      |CAST(1 AS DOUBLE) AS passenger_count, CAST(1.25 AS DOUBLE) AS trip_distance,
      |CAST(1 AS DOUBLE) AS RatecodeID, 'N' AS store_and_fwd_flag,
      |161 AS PULocationID, 132 AS DOLocationID, 1 AS payment_type,
      |CAST(10 AS DOUBLE) AS fare_amount, CAST(1 AS DOUBLE) AS extra,
      |CAST(0.5 AS DOUBLE) AS mta_tax, CAST(2 AS DOUBLE) AS tip_amount,
      |CAST(0 AS DOUBLE) AS tolls_amount, CAST(1 AS DOUBLE) AS improvement_surcharge,
      |CAST(14.5 AS DOUBLE) AS total_amount, CAST(0 AS DOUBLE) AS congestion_surcharge,
      |CAST(0 AS DOUBLE) AS Airport_fee, CAST(0 AS DOUBLE) AS cbd_congestion_fee,
      |'dispatch' AS request_source, CAST(array() AS ARRAY<STRING>) AS indicateurs_qualite""".stripMargin)

  override protected def afterAll(): Unit = {
    try if (spark != null) spark.stop()
    finally super.afterAll()
  }
}
