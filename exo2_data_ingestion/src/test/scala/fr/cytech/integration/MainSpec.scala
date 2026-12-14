package fr.cytech.integration

import java.sql.Timestamp

import org.apache.spark.sql.{DataFrame, SparkSession}
import org.scalatest.BeforeAndAfterAll
import org.scalatest.funsuite.AnyFunSuite

/** One raw NYC TLC row, with the dataset's own column names. */
case class RawTrip(
  VendorID: Int                    = 2,
  tpep_pickup_datetime: Timestamp  = Timestamp.valueOf("2026-01-15 08:00:00"),
  tpep_dropoff_datetime: Timestamp = Timestamp.valueOf("2026-01-15 08:20:00"),
  passenger_count: Option[Long]    = Some(1L),
  trip_distance: Double            = 3.2,
  RatecodeID: Option[Long]         = Some(1L),
  store_and_fwd_flag: String       = "N",
  PULocationID: Int                = 161,
  DOLocationID: Int                = 236,
  payment_type: Long               = 1L,
  fare_amount: Double              = 17.0,
  extra: Double                    = 0.0,
  mta_tax: Double                  = 0.5,
  tip_amount: Double               = 4.0,
  tolls_amount: Double             = 0.0,
  improvement_surcharge: Double    = 1.0,
  total_amount: Double             = 26.0,
  congestion_surcharge: Double     = 2.5,
  Airport_fee: Double              = 0.0,
  cbd_congestion_fee: Double       = 0.75
)

class MainSpec extends AnyFunSuite with BeforeAndAfterAll {

  private lazy val spark = SparkSession.builder()
    .master("local[1]")
    .appName("exo2-test")
    .config("spark.driver.host",        "localhost")
    .config("spark.driver.bindAddress", "127.0.0.1")
    .config("spark.ui.enabled",         "false")
    .getOrCreate()
  import spark.implicits._

  override def afterAll(): Unit = spark.stop()

  private val january = Month.parse("2026-01").get

  private def kept(trips: RawTrip*): DataFrame = Validation.clean(trips.toDF(), january)


  test("months are parsed as yyyy-MM") {
    assert(january.start == "2026-01-01 00:00:00")
    assert(january.end   == "2026-02-01 00:00:00")
    assert(Month.parse("2026-12").get.end == "2027-01-01 00:00:00")

    Seq("2026-13", "2026-1", "january", "").foreach(text => assert(Month.parse(text).isEmpty, text))
  }


  test("a normal trip is kept") {
    assert(kept(RawTrip()).count() == 1)
  }

  test("each broken rule drops the trip") {
    val broken = Seq(
      RawTrip(tpep_pickup_datetime = Timestamp.valueOf("2025-12-31 23:59:00")),
      RawTrip(tpep_pickup_datetime = Timestamp.valueOf("2026-02-01 00:00:00"),
              tpep_dropoff_datetime = Timestamp.valueOf("2026-02-01 00:10:00")),
      RawTrip(tpep_dropoff_datetime = Timestamp.valueOf("2026-01-15 07:00:00")),
      RawTrip(trip_distance = 0.0),
      RawTrip(fare_amount = -5.0),
      RawTrip(total_amount = -5.0),
      RawTrip(VendorID = 3),
      RawTrip(payment_type = 7L),
      RawTrip(RatecodeID = Some(7L)),
      RawTrip(PULocationID = 0),
      RawTrip(DOLocationID = 266),
      RawTrip(passenger_count = Some(-1L)),
      RawTrip(store_and_fwd_flag = "X")
    )

    broken.foreach(trip => assert(kept(trip).count() == 0, trip))
  }

  test("Flex Fare trips are kept, with an unknown rate code") {
    val flexFare = RawTrip(payment_type = 0L, passenger_count = None, RatecodeID = None)
    val row      = kept(flexFare).head()

    assert(row.getAs[Long]("RatecodeID") == Validation.UnknownRate)
    assert(row.isNullAt(row.fieldIndex("passenger_count")))
  }

  test("the report counts the rows breaking each rule") {
    val report = Validation.report(Seq(RawTrip(), RawTrip(trip_distance = 0.0), RawTrip(VendorID = 3)).toDF(), january).toMap

    assert(report("positive distance") == 1)
    assert(report("known vendor") == 1)
    assert(report("no negative amount") == 0)
  }


  test("trips map to the fact_trip columns of exo3") {
    val fact = Warehouse.toFactTrip(Seq(RawTrip()).toDF())

    assert(fact.columns.toSeq == Seq(
      "vendor_id", "rate_code_id", "payment_type_id", "pu_zone_id", "do_zone_id",
      "pickup_datetime", "dropoff_datetime", "passenger_count", "trip_distance", "store_and_fwd_flag",
      "fare_amount", "extra", "mta_tax", "tip_amount", "tolls_amount", "improvement_surcharge",
      "congestion_surcharge", "airport_fee", "cbd_congestion_fee", "total_amount"
    ))
    assert(fact.schema("rate_code_id").dataType.typeName == "integer")
  }
}
