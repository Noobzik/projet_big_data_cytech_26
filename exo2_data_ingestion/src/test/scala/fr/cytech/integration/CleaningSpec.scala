package fr.cytech.integration

import java.sql.Timestamp

import org.apache.spark.sql.SparkSession
import org.scalatest.flatspec.AnyFlatSpec
import org.scalatest.matchers.should.Matchers

class CleaningSpec extends AnyFlatSpec with Matchers {

  private val spark = SparkSession.builder()
    .master("local[1]").appName("CleaningSpec").getOrCreate()
  import spark.implicits._

  private val columns = Seq(
    "tpep_pickup_datetime", "tpep_dropoff_datetime", "trip_distance",
    "passenger_count", "fare_amount", "total_amount", "VendorID",
    "RatecodeID", "payment_type", "PULocationID", "DOLocationID"
  )

  private val t1  = Timestamp.valueOf("2025-01-10 10:00:00")
  private val t2  = Timestamp.valueOf("2025-01-10 10:20:00")
  private val feb = Timestamp.valueOf("2025-02-01 10:00:00")

  "validate" should "garder la course valide et rejeter les autres" in {
    val df = Seq(
      (t1, t2, 3.5, 1L, 12.0, 15.0, 1, 1L, 1L, 100, 200),   // valide
      (t1, t2, -1.0, 1L, 12.0, 15.0, 1, 1L, 1L, 100, 200),  // distance négative
      (t2, t1, 3.5, 1L, 12.0, 15.0, 1, 1L, 1L, 100, 200),   // dropoff avant pickup
      (feb, feb, 3.5, 1L, 12.0, 15.0, 1, 1L, 1L, 100, 200), // hors du mois
      (t1, t2, 3.5, 1L, 12.0, 15.0, 3, 1L, 1L, 100, 200),   // vendor inconnu
      (t1, t2, 3.5, 1L, 12.0, 15.0, 1, 1L, 1L, 999, 200)    // zone inexistante
    ).toDF(columns: _*)

    Cleaning.validate(df, 2025, 1).count() shouldBe 1
  }
}
