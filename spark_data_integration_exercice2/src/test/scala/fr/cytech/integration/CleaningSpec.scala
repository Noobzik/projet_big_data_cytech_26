package fr.cytech.integration

import java.sql.Timestamp

import org.apache.spark.sql.{DataFrame, Row, SparkSession}
import org.apache.spark.sql.types._
import org.scalatest.BeforeAndAfterAll
import org.scalatest.funsuite.AnyFunSuite

class CleaningSpec extends AnyFunSuite with BeforeAndAfterAll {

  private var spark: SparkSession = _

  override def beforeAll(): Unit = {
    spark = SparkSession.builder()
      .appName("CleaningSpec")
      .master("local[1]")
      .config("spark.ui.enabled", "false")
      .config("spark.sql.session.timeZone", "UTC")
      .config("spark.sql.shuffle.partitions", "1")
      .getOrCreate()
    spark.sparkContext.setLogLevel("ERROR")
  }

  override def afterAll(): Unit = {
    if (spark != null) spark.stop()
  }

  private val schema = StructType(Seq(
    StructField("VendorID", IntegerType),
    StructField("tpep_pickup_datetime", TimestampType),
    StructField("tpep_dropoff_datetime", TimestampType),
    StructField("passenger_count", LongType),
    StructField("trip_distance", DoubleType),
    StructField("RatecodeID", LongType),
    StructField("store_and_fwd_flag", StringType),
    StructField("PULocationID", IntegerType),
    StructField("DOLocationID", IntegerType),
    StructField("payment_type", LongType),
    StructField("fare_amount", DoubleType),
    StructField("total_amount", DoubleType)
  ))

  private def ts(value: String): Timestamp = Timestamp.valueOf(value)

  private def trip(
      vendor: Integer = 2,
      pickup: String = "2025-01-15 10:00:00",
      dropoff: String = "2025-01-15 10:20:00",
      passengers: java.lang.Long = 1L,
      distance: Double = 2.4,
      rate: java.lang.Long = 1L,
      flag: String = "N",
      pu: Integer = 161,
      dest: Integer = 236,
      payment: java.lang.Long = 1L,
      fare: Double = 12.0,
      total: Double = 15.5
  ): Row = Row(vendor, ts(pickup), ts(dropoff), passengers, distance, rate,
    flag, pu, dest, payment, fare, total)

  private def frame(rows: Row*): DataFrame =
    spark.createDataFrame(spark.sparkContext.parallelize(rows), schema)

  private def kept(df: DataFrame, month: String = "2025-01"): Long = {
    val data = Cleaning.normalize(df)
    data.filter(Cleaning.isValid(Cleaning.rules(month))).count()
  }

  test("une course correcte est conservée") {
    assert(kept(frame(trip())) == 1)
  }

  test("R3 remplace un RatecodeID vide par 99") {
    val out = Cleaning.normalize(frame(trip(rate = null)))
    assert(out.select("RatecodeID").head().getLong(0) == 99L)
    assert(kept(frame(trip(rate = null))) == 1)
  }

  test("R10 remplace 0 passager par une valeur vide") {
    val out = Cleaning.normalize(frame(trip(passengers = 0L)))
    assert(out.select("passenger_count").head().isNullAt(0))
    assert(kept(frame(trip(passengers = 0L))) == 1)
  }

  test("R1 rejette un fournisseur inconnu") {
    assert(kept(frame(trip(vendor = 3))) == 0)
  }

  test("R2 rejette un mode de paiement hors 0-6") {
    assert(kept(frame(trip(payment = 9L))) == 0)
  }

  test("R3 rejette un RatecodeID inconnu") {
    assert(kept(frame(trip(rate = 7L))) == 0)
  }

  test("R4 rejette un indicateur store_and_fwd invalide") {
    assert(kept(frame(trip(flag = "X"))) == 0)
  }

  test("R4 accepte un indicateur vide") {
    assert(kept(frame(trip(flag = null))) == 1)
  }

  test("R5 rejette une zone hors 1-265") {
    assert(kept(frame(trip(pu = 0))) == 0)
    assert(kept(frame(trip(dest = 266))) == 0)
  }

  test("R6 rejette une prise en charge hors du mois du fichier") {
    assert(kept(frame(trip(pickup = "2024-12-31 23:50:00",
                           dropoff = "2025-01-01 00:10:00"))) == 0)
  }

  test("R7 rejette une durée nulle, négative ou de plus de 24 h") {
    assert(kept(frame(trip(dropoff = "2025-01-15 10:00:00"))) == 0)
    assert(kept(frame(trip(dropoff = "2025-01-15 09:50:00"))) == 0)
    assert(kept(frame(trip(dropoff = "2025-01-16 11:00:00"))) == 0)
  }

  test("R8 rejette une distance nulle, trop petite pour NUMERIC(8,2), ou trop longue") {
    assert(kept(frame(trip(distance = 0.0))) == 0)
    assert(kept(frame(trip(distance = 0.004))) == 0)
    assert(kept(frame(trip(distance = 120.0))) == 0)
  }

  test("R9 rejette un tarif négatif ou un total hors bornes") {
    assert(kept(frame(trip(fare = -1.0))) == 0)
    assert(kept(frame(trip(total = 0.0))) == 0)
    assert(kept(frame(trip(total = 1500.0))) == 0)
  }

  test("une course Flex Fare avec champs vides reste valide après correction") {
    assert(kept(frame(trip(rate = null, passengers = null, flag = null,
                           payment = 0L))) == 1)
  }
}
