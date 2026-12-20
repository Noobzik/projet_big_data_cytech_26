package fr.cytech.ingestion

import java.time.LocalDateTime

import org.apache.spark.sql.{Row, SparkSession}
import org.scalatest.funsuite.AnyFunSuite

/** Tests of the in-memory transformation of branch 2 (no PostgreSQL needed). */
class WarehouseSpec extends AnyFunSuite {

  private lazy val spark: SparkSession = TestSpark.spark

  import spark.implicits._

  /** Cleans the given raw trips (March 2024) and turns the valid ones into fact_trip rows. */
  private def factRows(trips: RawTrip*): Array[Row] = {
    val valid = Cleaner.clean(spark.createDataset(trips).toDF(), 2024, 3).valid
    Warehouse.toFactRows(valid, loadId = 42).collect()
  }

  test("fact rows have the columns of fact_trip, in order") {
    val valid = Cleaner.clean(spark.createDataset(Seq(RawTrip())).toDF(), 2024, 3).valid
    assert(Warehouse.toFactRows(valid, 1).columns.toSeq == Cleaner.CleanColumns ++ Seq("pickup_date_id", "load_id"))
  }

  test("pickup_date_id is the pickup date as YYYYMMDD") {
    val row = factRows(RawTrip()).head // pickup on 2024-03-15
    assert(row.getAs[Int]("pickup_date_id") == 20240315)
  }

  test("pickup_date_id uses the pickup, not the dropoff, for a trip ending the next month") {
    val row = factRows(RawTrip(
      tpep_pickup_datetime = Some(LocalDateTime.of(2024, 3, 31, 23, 50)),
      tpep_dropoff_datetime = Some(LocalDateTime.of(2024, 4, 1, 0, 20)))).head
    assert(row.getAs[Int]("pickup_date_id") == 20240331)
  }

  test("every row gets the load_id of the run") {
    val rows = factRows(RawTrip(), RawTrip(PULocationID = Some(1)))
    assert(rows.length == 2)
    assert(rows.forall(_.getAs[Int]("load_id") == 42))
  }

  test("pickup_date_id does not depend on the session time zone (daylight saving time)") {
    // 2024-03-31 02:30 does not exist in Europe/Paris; the date must still be March 31st
    val trip = RawTrip(
      tpep_pickup_datetime = Some(LocalDateTime.of(2024, 3, 31, 2, 30)),
      tpep_dropoff_datetime = Some(LocalDateTime.of(2024, 3, 31, 2, 50)))
    val previous = spark.conf.get("spark.sql.session.timeZone")
    spark.conf.set("spark.sql.session.timeZone", "Europe/Paris")
    try assert(factRows(trip).head.getAs[Int]("pickup_date_id") == 20240331)
    finally spark.conf.set("spark.sql.session.timeZone", previous)
  }
}
