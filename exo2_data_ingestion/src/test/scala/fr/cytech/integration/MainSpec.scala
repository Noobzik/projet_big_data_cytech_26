package fr.cytech.integration

import org.apache.spark.sql.{DataFrame, SparkSession}
import org.scalatest.BeforeAndAfterAll
import org.scalatest.funsuite.AnyFunSuite

import java.sql.Timestamp
import java.time.YearMonth

class MainSpec extends AnyFunSuite with BeforeAndAfterAll {

  private lazy val spark: SparkSession = SparkSession.builder()
    .master("local[1]")
    .appName("tests")
    .config("spark.sql.session.timeZone", "UTC")
    .config("spark.ui.enabled", "false")
    .getOrCreate()

  override def afterAll(): Unit = spark.stop()

  private val Jan = YearMonth.of(2025, 1)

  /** Une course brute, au format du fichier NYC TLC, modifiable via `copy`. */
  case class RawTrip(
    VendorID: Option[Int] = Some(2),
    tpep_pickup_datetime: Timestamp = Timestamp.valueOf("2025-01-10 08:00:00"),
    tpep_dropoff_datetime: Timestamp = Timestamp.valueOf("2025-01-10 08:20:00"),
    passenger_count: Option[Long] = Some(1L),
    trip_distance: Double = 3.5,
    RatecodeID: Option[Long] = Some(1L),
    store_and_fwd_flag: String = "N",
    PULocationID: Int = 161,
    DOLocationID: Int = 236,
    payment_type: Long = 1L,
    fare_amount: Double = 18.4,
    extra: Double = 2.5,
    mta_tax: Double = 0.5,
    tip_amount: Double = 4.0,
    tolls_amount: Double = 0.0,
    improvement_surcharge: Double = 1.0,
    total_amount: Double = 28.65,
    congestion_surcharge: Double = 2.5,
    Airport_fee: Option[Double] = None
  )

  private def df(trips: RawTrip*): DataFrame = spark.createDataFrame(trips)

  private def validCount(trips: RawTrip*): Long =
    Transformations.validate(Transformations.normalize(df(trips: _*)), Jan).count()

  test("normalize renomme les colonnes et ajoute celles qui manquent") {
    val n = Transformations.normalize(df(RawTrip()))
    assert(n.columns.toSeq == Transformations.CanonicalColumns.map(_._1))
    val row = n.collect().head
    assert(row.getAs[Int]("vendor_id") == 2)
    assert(row.isNullAt(row.fieldIndex("cbd_congestion_fee")))
  }

  test("une course correcte passe la validation") {
    assert(validCount(RawTrip()) == 1)
  }

  test("les règles du contrat rejettent les courses invalides") {
    val invalid = Seq(
      RawTrip(VendorID = Some(3)),
      RawTrip(VendorID = None),
      RawTrip(tpep_pickup_datetime = Timestamp.valueOf("2024-12-31 23:00:00")),
      RawTrip(tpep_dropoff_datetime = Timestamp.valueOf("2025-01-10 07:59:00")),
      RawTrip(tpep_dropoff_datetime = Timestamp.valueOf("2025-01-12 08:00:00")),
      RawTrip(passenger_count = Some(12L)),
      RawTrip(trip_distance = -1.0),
      RawTrip(RatecodeID = Some(7L)),
      RawTrip(store_and_fwd_flag = "X"),
      RawTrip(PULocationID = 0),
      RawTrip(DOLocationID = 300),
      RawTrip(payment_type = 9L),
      RawTrip(fare_amount = -5.0),
      RawTrip(total_amount = -10.0)
    )
    invalid.foreach(t => assert(validCount(t) == 0, s"devrait être rejetée : $t"))
  }

  test("les valeurs manquantes réparables sont complétées") {
    val v = Transformations.validate(
      Transformations.normalize(df(RawTrip(RatecodeID = None, passenger_count = None))), Jan).collect()
    assert(v.length == 1)
    assert(v.head.getAs[Int]("rate_code_id") == Transformations.UnknownRateCode)
    assert(v.head.getAs[Double]("airport_fee") == 0.0)
  }

  test("toFactTrip calcule les clés de dimensions et la durée") {
    val valid = Transformations.validate(Transformations.normalize(df(RawTrip())), Jan)
    val f = Transformations.toFactTrip(valid, "yellow_tripdata_2025-01.parquet").collect().head
    assert(f.getAs[Int]("pickup_date_id") == 20250110)
    assert(f.getAs[Short]("pickup_hour_id") == 8)
    assert(f.getAs[java.math.BigDecimal]("trip_duration_min").doubleValue() == 20.0)
    assert(f.getAs[Short]("payment_type_id") == 1)
    assert(f.getAs[String]("source_file") == "yellow_tripdata_2025-01.parquet")
  }

  test("JobConfig lit les variables d'environnement") {
    val c = JobConfig.fromEnv(Map("JDBC_URL" -> "jdbc:postgresql://postgres:5432/nyc_dwh", "JDBC_PARTITIONS" -> "2"))
    assert(c.jdbcUrl.contains("postgres:5432"))
    assert(c.jdbcPartitions == 2)
    assert(c.bucket == "datalake")
  }
}
