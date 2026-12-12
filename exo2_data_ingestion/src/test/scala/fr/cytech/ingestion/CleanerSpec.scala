package fr.cytech.ingestion

import java.time.LocalDateTime

import org.apache.spark.sql.{DataFrame, SparkSession}
import org.scalatest.BeforeAndAfterAll
import org.scalatest.funsuite.AnyFunSuite

/**
 * A raw trip with the column names and types of the 2024 TLC files.
 * The default values describe a valid trip (Midtown -> JFK, March 15th 2024); each test changes
 * only the field it checks.
 */
case class RawTrip(
  VendorID: Option[Int] = Some(2),
  tpep_pickup_datetime: Option[LocalDateTime] = Some(LocalDateTime.of(2024, 3, 15, 8, 42)),
  tpep_dropoff_datetime: Option[LocalDateTime] = Some(LocalDateTime.of(2024, 3, 15, 9, 10)),
  passenger_count: Option[Long] = Some(1L),
  trip_distance: Option[Double] = Some(17.5),
  RatecodeID: Option[Long] = Some(2L),
  store_and_fwd_flag: Option[String] = Some("N"),
  PULocationID: Option[Int] = Some(161),
  DOLocationID: Option[Int] = Some(132),
  payment_type: Option[Long] = Some(1L),
  fare_amount: Option[Double] = Some(70.0),
  extra: Option[Double] = Some(0.0),
  mta_tax: Option[Double] = Some(0.5),
  tip_amount: Option[Double] = Some(15.0),
  tolls_amount: Option[Double] = Some(6.94),
  improvement_surcharge: Option[Double] = Some(1.0),
  total_amount: Option[Double] = Some(95.69),
  congestion_surcharge: Option[Double] = Some(2.5),
  Airport_fee: Option[Double] = Some(1.75)
)

class CleanerSpec extends AnyFunSuite with BeforeAndAfterAll {

  private lazy val spark: SparkSession = {
    val session = SparkSession.builder()
      .appName("CleanerSpec")
      .master("local[1]")
      .config("spark.ui.enabled", "false")
      .config("spark.sql.shuffle.partitions", "1")
      .getOrCreate()
    session.sparkContext.setLogLevel("WARN")
    session
  }

  import spark.implicits._

  override def afterAll(): Unit = spark.stop()

  private def march(day: Int, hour: Int, minute: Int): Option[LocalDateTime] =
    Some(LocalDateTime.of(2024, 3, day, hour, minute))

  /** Cleans the given trips as if they came from the file of March 2024. */
  private def clean(trips: RawTrip*): Cleaner.Result =
    Cleaner.clean(spark.createDataset(trips).toDF(), 2024, 3)

  /** The reject reason of a single trip, or None if it is kept. */
  private def rejectReason(trip: RawTrip): Option[String] =
    clean(trip).rejected.select("reject_reason").as[String].collect().headOption

  private def assertRejected(trip: RawTrip, reason: String): Unit = {
    val result = clean(trip)
    assert(result.valid.count() == 0, "the trip should not be kept")
    assert(rejectReason(trip).contains(reason))
  }

  private def assertKept(trip: RawTrip): Unit = {
    val result = clean(trip)
    assert(result.valid.count() == 1, s"the trip should be kept, rejected as ${rejectReason(trip)}")
    assert(result.rejected.count() == 0)
  }

  private def singleValid(trip: RawTrip): DataFrame = {
    val valid = clean(trip).valid
    assert(valid.count() == 1)
    valid
  }

  // ---------------------------------------------------------------------------
  // Schema
  // ---------------------------------------------------------------------------

  test("a valid trip is kept, with the warehouse column names") {
    val valid = singleValid(RawTrip())
    assert(valid.columns.toSeq == Cleaner.CleanColumns)
    val row = valid.first()
    assert(row.getAs[Int]("vendor_id") == 2)
    assert(row.getAs[Int]("pickup_location_id") == 161)
    assert(row.getAs[Double]("airport_fee") == 1.75)
  }

  test("columns missing from older files are added as NULL") {
    val row = singleValid(RawTrip()).first()
    assert(row.isNullAt(row.fieldIndex("cbd_congestion_fee")))
  }

  test("raw types that change between years end up with the same schema") {
    // in some years passenger_count is a double instead of a long
    val raw = spark.createDataset(Seq(RawTrip())).toDF()
      .withColumn("passenger_count", $"passenger_count".cast("double"))
    val schema = Cleaner.clean(raw, 2024, 3).valid.schema
    assert(schema("passenger_count").dataType.typeName == "integer")
    assert(schema("pickup_datetime").dataType.typeName == "timestamp_ntz")
  }

  // ---------------------------------------------------------------------------
  // Rejection rules
  // ---------------------------------------------------------------------------

  test("a trip with a missing required value is rejected") {
    assertRejected(RawTrip(PULocationID = None), Cleaner.Reason.MissingValue)
  }

  test("a trip picked up outside the file's month is rejected") {
    assertRejected(RawTrip(tpep_pickup_datetime = Some(LocalDateTime.of(2024, 2, 29, 23, 50))),
      Cleaner.Reason.OutsideMonth)
    assertRejected(RawTrip(tpep_pickup_datetime = Some(LocalDateTime.of(2002, 12, 31, 10, 0))),
      Cleaner.Reason.OutsideMonth)
  }

  test("a trip that ends in the next month is kept (only the pickup counts)") {
    assertKept(RawTrip(tpep_pickup_datetime = march(31, 23, 50),
      tpep_dropoff_datetime = Some(LocalDateTime.of(2024, 4, 1, 0, 20))))
  }

  test("a dropoff before the pickup is rejected") {
    assertRejected(RawTrip(tpep_dropoff_datetime = march(15, 8, 0)), Cleaner.Reason.DropoffBeforePickup)
  }

  test("codes outside the TLC data dictionary are rejected") {
    assertRejected(RawTrip(VendorID = Some(3)), Cleaner.Reason.UnknownVendor)
    assertRejected(RawTrip(RatecodeID = Some(7L)), Cleaner.Reason.UnknownRateCode)
    assertRejected(RawTrip(payment_type = Some(9L)), Cleaner.Reason.UnknownPaymentType)
    assertRejected(RawTrip(PULocationID = Some(0)), Cleaner.Reason.UnknownLocation)
    assertRejected(RawTrip(DOLocationID = Some(266)), Cleaner.Reason.UnknownLocation)
    assertRejected(RawTrip(store_and_fwd_flag = Some("X")), Cleaner.Reason.InvalidStoreAndFwdFlag)
  }

  test("a negative distance is rejected") {
    assertRejected(RawTrip(trip_distance = Some(-1.0)), Cleaner.Reason.NegativeDistance)
  }

  test("a trip longer than 24 hours is rejected") {
    assertRejected(RawTrip(tpep_dropoff_datetime = march(16, 9, 0)), Cleaner.Reason.DurationTooLong)
  }

  test("the 24 hour rule does not depend on the session time zone (daylight saving time)") {
    // 24 h 55 min in New York time. In Europe/Paris, 2024-03-31 02:10 does not exist (clocks go
    // from 02:00 to 03:00): a computation through the Paris time zone would find 23 h 55 min.
    val trip = RawTrip(tpep_pickup_datetime = march(31, 2, 10),
      tpep_dropoff_datetime = Some(LocalDateTime.of(2024, 4, 1, 3, 5)))
    val previous = spark.conf.get("spark.sql.session.timeZone")
    spark.conf.set("spark.sql.session.timeZone", "Europe/Paris")
    try assertRejected(trip, Cleaner.Reason.DurationTooLong)
    finally spark.conf.set("spark.sql.session.timeZone", previous)
  }

  test("a trip of more than 500 miles is rejected") {
    assertRejected(RawTrip(trip_distance = Some(176836.3)), Cleaner.Reason.DistanceTooLong)
  }

  test("when several rules are broken, the first one is reported") {
    assertRejected(RawTrip(tpep_pickup_datetime = Some(LocalDateTime.of(2024, 2, 1, 8, 0)), VendorID = Some(3)),
      Cleaner.Reason.OutsideMonth)
  }

  test("valid and rejected trips are split, nothing is lost") {
    val result = clean(RawTrip(), RawTrip(VendorID = Some(3)), RawTrip(trip_distance = Some(0.0)))
    assert(result.valid.count() == 2)
    assert(result.rejected.count() == 1)
  }

  // ---------------------------------------------------------------------------
  // Atypical but real trips are kept
  // ---------------------------------------------------------------------------

  test("refunds (negative amounts) are kept") {
    assertKept(RawTrip(payment_type = Some(4L), fare_amount = Some(-70.0), total_amount = Some(-95.69)))
  }

  test("zero distances, zero durations and very high fares are kept") {
    assertKept(RawTrip(trip_distance = Some(0.0)))
    assertKept(RawTrip(tpep_dropoff_datetime = march(15, 8, 42)))
    assertKept(RawTrip(fare_amount = Some(900.0), total_amount = Some(950.0)))
  }

  test("Flex Fare trips (payment 0, no rate code, no passenger count) are kept") {
    assertKept(RawTrip(payment_type = Some(0L), RatecodeID = None, passenger_count = None,
      store_and_fwd_flag = None, congestion_surcharge = None, Airport_fee = None))
  }

  // ---------------------------------------------------------------------------
  // Corrections
  // ---------------------------------------------------------------------------

  test("a missing rate code becomes 99 (unknown)") {
    val row = singleValid(RawTrip(RatecodeID = None)).first()
    assert(row.getAs[Int]("rate_code_id") == Cleaner.UnknownRateCode)
  }

  test("a passenger count of 0 or above 6 becomes NULL (unknown)") {
    Seq(0L, 7L, 9L).foreach { n =>
      val row = singleValid(RawTrip(passenger_count = Some(n))).first()
      assert(row.isNullAt(row.fieldIndex("passenger_count")), s"passenger_count = $n should become NULL")
    }
  }

  test("a passenger count between 1 and 6 is kept") {
    Seq(1L, 6L).foreach { n =>
      val row = singleValid(RawTrip(passenger_count = Some(n))).first()
      assert(row.getAs[Int]("passenger_count") == n)
    }
  }
}
