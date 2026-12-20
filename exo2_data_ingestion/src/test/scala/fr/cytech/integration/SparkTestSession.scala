package fr.cytech.integration

import java.time.LocalDateTime

import org.apache.spark.sql.SparkSession
import org.scalatest.{BeforeAndAfterAll, Suite}

/** Une SparkSession locale et légère pour les tests (pas d'interface web, peu de partitions). */
trait SparkTestSession extends BeforeAndAfterAll { self: Suite =>

  lazy val spark: SparkSession = SparkSession
    .builder()
    .appName("tests")
    .master("local[2]")
    .config("spark.ui.enabled", "false")
    .config("spark.sql.shuffle.partitions", "2")
    .config("spark.sql.session.timeZone", "UTC")
    .getOrCreate()

  override def afterAll(): Unit = {
    spark.stop()
    super.afterAll()
  }
}

/** Une course au format du contrat (après TripSchema.normalize). Par défaut, c'est une course valide d'octobre 2026,
  * 3,2 miles en 20 minutes de Midtown Center (161) à l'Upper East Side South (237).
  */
final case class Trip(
    VendorID: Option[Int] = Some(2),
    tpep_pickup_datetime: Option[LocalDateTime] = Some(LocalDateTime.of(2026, 10, 15, 8, 0)),
    tpep_dropoff_datetime: Option[LocalDateTime] = Some(LocalDateTime.of(2026, 10, 15, 8, 20)),
    passenger_count: Option[Int] = Some(1),
    trip_distance: Option[Double] = Some(3.2),
    RatecodeID: Option[Int] = Some(1),
    store_and_fwd_flag: Option[String] = Some("N"),
    PULocationID: Option[Int] = Some(161),
    DOLocationID: Option[Int] = Some(237),
    payment_type: Option[Int] = Some(1),
    fare_amount: Option[Double] = Some(18.4),
    extra: Option[Double] = Some(0.0),
    mta_tax: Option[Double] = Some(0.5),
    tip_amount: Option[Double] = Some(4.0),
    tolls_amount: Option[Double] = Some(0.0),
    improvement_surcharge: Option[Double] = Some(1.0),
    total_amount: Option[Double] = Some(27.15),
    congestion_surcharge: Option[Double] = Some(2.5),
    airport_fee: Option[Double] = Some(0.0),
    cbd_congestion_fee: Option[Double] = Some(0.75),
    request_source: Option[String] = None
)

object Trip {

  /** Une vraie course Flex Fare, avec payment_type 0 et plusieurs colonnes nulles comme dans les fichiers. */
  val flexFare: Trip = Trip(
    payment_type = Some(0),
    passenger_count = None,
    RatecodeID = None,
    store_and_fwd_flag = None,
    congestion_surcharge = None,
    airport_fee = None,
    request_source = Some("HV0003")
  )
}
