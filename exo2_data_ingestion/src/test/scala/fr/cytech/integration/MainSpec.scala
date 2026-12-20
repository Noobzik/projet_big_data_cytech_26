package fr.cytech.integration

import java.sql.Timestamp
import org.apache.spark.sql.SparkSession
import org.scalatest.flatspec.AnyFlatSpec
import org.scalatest.matchers.should.Matchers

// Une course simplifiée : par défaut, toutes les valeurs sont valides
case class Course(
  VendorID: Int = 2,
  tpep_pickup_datetime: Timestamp = Timestamp.valueOf("2025-01-15 10:00:00"),
  tpep_dropoff_datetime: Timestamp = Timestamp.valueOf("2025-01-15 10:20:00"),
  passenger_count: Option[Long] = Some(1L),
  trip_distance: Double = 3.5,
  RatecodeID: Option[Long] = Some(1L),
  store_and_fwd_flag: Option[String] = Some("N"),
  PULocationID: Int = 132,
  DOLocationID: Int = 236,
  payment_type: Long = 1L,
  fare_amount: Double = 15.0,
  total_amount: Double = 20.0
)

class MainSpec extends AnyFlatSpec with Matchers {

  val spark: SparkSession = SparkSession.builder()
    .appName("Exo2-Tests")
    .master("local[1]")
    .getOrCreate()
  spark.sparkContext.setLogLevel("WARN")

  import spark.implicits._

  // Renvoie true si cleanData garde la course
  def estGardee(course: Course): Boolean = {
    val df = Seq(course).toDF()
    Main.cleanData(df, 2025, 1).count() == 1
  }

  "fileName" should "donner le nom du fichier de janvier 2025" in {
    Main.fileName(2025, 1) shouldBe "yellow_tripdata_2025-01.parquet"
  }

  "cleanData" should "garder une course valide" in {
    estGardee(Course()) shouldBe true
  }

  it should "supprimer un VendorID inconnu" in {
    estGardee(Course(VendorID = 3)) shouldBe false
  }

  it should "supprimer un RatecodeID inconnu" in {
    estGardee(Course(RatecodeID = Some(7L))) shouldBe false
  }

  it should "supprimer un payment_type inconnu" in {
    estGardee(Course(payment_type = 9L)) shouldBe false
  }

  it should "supprimer un store_and_fwd_flag autre que Y ou N" in {
    estGardee(Course(store_and_fwd_flag = Some("X"))) shouldBe false
  }

  it should "supprimer une course Flex Fare sans informations (valeurs vides)" in {
    val flexFare = Course(
      payment_type = 0L,
      passenger_count = None,
      RatecodeID = None,
      store_and_fwd_flag = None
    )
    estGardee(flexFare) shouldBe false
  }

  it should "supprimer une zone hors de 1 à 265" in {
    estGardee(Course(PULocationID = 0)) shouldBe false
    estGardee(Course(DOLocationID = 266)) shouldBe false
  }

  it should "supprimer une course dont l'arrivée est avant le départ" in {
    val course = Course(tpep_dropoff_datetime = Timestamp.valueOf("2025-01-15 09:50:00"))
    estGardee(course) shouldBe false
  }

  it should "supprimer une course qui ne démarre pas dans le mois du fichier" in {
    val course = Course(
      tpep_pickup_datetime = Timestamp.valueOf("2024-12-31 23:50:00"),
      tpep_dropoff_datetime = Timestamp.valueOf("2025-01-01 00:10:00")
    )
    estGardee(course) shouldBe false
  }

  it should "supprimer une course avec 0 passager" in {
    estGardee(Course(passenger_count = Some(0L))) shouldBe false
  }

  it should "supprimer une distance nulle ou supérieure à 100 miles" in {
    estGardee(Course(trip_distance = 0.0)) shouldBe false
    estGardee(Course(trip_distance = 150.0)) shouldBe false
  }

  it should "supprimer un tarif négatif ou un total nul" in {
    estGardee(Course(fare_amount = -5.0)) shouldBe false
    estGardee(Course(total_amount = 0.0)) shouldBe false
  }

  it should "ne garder que les courses valides dans un mélange" in {
    val df = Seq(Course(), Course(VendorID = 3), Course(trip_distance = -1.0), Course()).toDF()
    Main.cleanData(df, 2025, 1).count() shouldBe 2
  }
}
