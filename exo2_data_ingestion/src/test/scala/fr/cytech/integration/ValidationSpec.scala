package fr.cytech.integration

import java.time.{LocalDateTime, YearMonth}

import org.apache.spark.sql.types._
import org.scalatest.flatspec.AnyFlatSpec
import org.scalatest.matchers.should.Matchers

/** Tests de la branche 1, chaque règle du contrat une par une sur de petits DataFrames. */
class ValidationSpec extends AnyFlatSpec with Matchers with SparkTestSession {

  import spark.implicits._

  private val october = YearMonth.of(2026, 10)

  /** Motifs de rejet de chaque course, dans l'ordre. */
  private def reasonsOf(trips: Trip*): Seq[Seq[String]] =
    Validation
      .withRejectionReasons(trips.toDF(), october)
      .select(Validation.ReasonsColumn)
      .as[Seq[String]]
      .collect()
      .toSeq

  private def reasonsOf(trip: Trip): Seq[String] = reasonsOf(Seq(trip): _*).head

  "Validation" should "accepter une course conforme au contrat" in {
    reasonsOf(Trip()) shouldBe empty
  }

  it should "accepter une course Flex Fare, avec ses colonnes nulles autorisées" in {
    reasonsOf(Trip.flexFare) shouldBe empty
  }

  it should "accepter 0 passager, une distance nulle et les codes inconnus prévus par le contrat (99, zones 264-265)" in {
    reasonsOf(Trip(passenger_count = Some(0), trip_distance = Some(0.0), RatecodeID = Some(99),
      PULocationID = Some(264), DOLocationID = Some(265))) shouldBe empty
  }

  it should "rejeter un VendorID absent ou hors de la liste du contrat" in {
    reasonsOf(Trip(VendorID = Some(3))) shouldBe Seq("vendor_invalide")
    reasonsOf(Trip(VendorID = None)) shouldBe Seq("vendor_invalide")
  }

  it should "rejeter une prise en charge hors du mois du fichier, bornes comprises" in {
    val lastSecondOfSeptember = LocalDateTime.of(2026, 9, 30, 23, 59, 59)
    reasonsOf(Trip(tpep_pickup_datetime = Some(lastSecondOfSeptember))) should contain("hors_mois_fichier")
    reasonsOf(Trip(tpep_pickup_datetime = Some(LocalDateTime.of(2026, 10, 1, 0, 0)),
      tpep_dropoff_datetime = Some(LocalDateTime.of(2026, 10, 1, 0, 10)))) shouldBe empty
    reasonsOf(Trip(tpep_pickup_datetime = Some(LocalDateTime.of(2026, 11, 1, 0, 0)),
      tpep_dropoff_datetime = Some(LocalDateTime.of(2026, 11, 1, 0, 10)))) shouldBe Seq("hors_mois_fichier")
  }

  it should "rejeter une date manquante sans la compter dans les autres règles de date" in {
    reasonsOf(Trip(tpep_dropoff_datetime = None)) shouldBe Seq("date_manquante")
  }

  it should "rejeter une dépose avant ou à l'heure de la prise en charge" in {
    val pickup = LocalDateTime.of(2026, 10, 15, 8, 0)
    reasonsOf(Trip(tpep_dropoff_datetime = Some(pickup))) shouldBe Seq("duree_negative_ou_nulle")
    reasonsOf(Trip(tpep_dropoff_datetime = Some(pickup.minusMinutes(5)))) shouldBe Seq("duree_negative_ou_nulle")
    // moins d'une seconde, soit 0 en secondes entières, comme dans la contrainte CHECK de fact_trip
    reasonsOf(Trip(tpep_dropoff_datetime = Some(pickup.plusNanos(500000000L)))) shouldBe Seq("duree_negative_ou_nulle")
  }

  it should "rejeter une course de plus de 6 heures" in {
    val pickup = LocalDateTime.of(2026, 10, 15, 8, 0)
    reasonsOf(Trip(tpep_dropoff_datetime = Some(pickup.plusHours(6)))) shouldBe empty
    reasonsOf(Trip(tpep_dropoff_datetime = Some(pickup.plusHours(6).plusSeconds(1)))) shouldBe Seq("duree_excessive")
  }

  it should "rejeter un nombre de passagers hors de 0 à 9" in {
    reasonsOf(Trip(passenger_count = Some(10))) shouldBe Seq("passagers_invalide")
    reasonsOf(Trip(passenger_count = Some(-1))) shouldBe Seq("passagers_invalide")
  }

  it should "rejeter une distance absente, négative ou de plus de 100 miles" in {
    reasonsOf(Trip(trip_distance = None)) shouldBe Seq("distance_invalide")
    reasonsOf(Trip(trip_distance = Some(-0.5))) shouldBe Seq("distance_invalide")
    reasonsOf(Trip(trip_distance = Some(234596.0))) should contain("distance_invalide")
  }

  it should "rejeter une vitesse moyenne de plus de 100 mph" in {
    // 40 miles en 20 minutes, soit 120 mph
    reasonsOf(Trip(trip_distance = Some(40.0))) shouldBe Seq("vitesse_impossible")
  }

  it should "rejeter un RatecodeID, un store_and_fwd_flag ou un payment_type hors des listes du contrat" in {
    reasonsOf(Trip(RatecodeID = Some(7))) shouldBe Seq("ratecode_invalide")
    reasonsOf(Trip(store_and_fwd_flag = Some("X"))) shouldBe Seq("store_and_fwd_invalide")
    reasonsOf(Trip(payment_type = Some(7))) shouldBe Seq("paiement_invalide")
    reasonsOf(Trip(payment_type = None)) shouldBe Seq("paiement_invalide")
  }

  it should "rejeter une zone absente ou hors de 1 à 265" in {
    reasonsOf(Trip(PULocationID = Some(0))) shouldBe Seq("zone_invalide")
    reasonsOf(Trip(DOLocationID = Some(266))) shouldBe Seq("zone_invalide")
    reasonsOf(Trip(DOLocationID = None)) shouldBe Seq("zone_invalide")
  }

  it should "rejeter un montant obligatoire absent, un montant négatif ou un montant de plus de 1 000 $" in {
    reasonsOf(Trip(total_amount = None)) shouldBe Seq("montant_manquant")
    reasonsOf(Trip(mta_tax = Some(-0.5))) shouldBe Seq("montant_negatif")
    reasonsOf(Trip(cbd_congestion_fee = Some(-0.75))) shouldBe Seq("montant_negatif")
    reasonsOf(Trip(tolls_amount = Some(1400.0))) shouldBe Seq("montant_excessif")
  }

  it should "rejeter une source de demande hors du format du contrat" in {
    Seq("CC", "A", "HV0003", "EH0010").foreach(source => reasonsOf(Trip(request_source = Some(source))) shouldBe empty)
    reasonsOf(Trip(request_source = Some("HV3"))) shouldBe Seq("source_demande_invalide")
  }

  it should "garder tous les motifs quand une course enfreint plusieurs règles" in {
    reasonsOf(Trip(VendorID = Some(9), fare_amount = Some(-3.0), PULocationID = Some(0))) shouldBe
      Seq("vendor_invalide", "zone_invalide", "montant_negatif")
  }

  "QualityReport" should "compter les lignes valides et les rejets par règle" in {
    val validated = Validation.withRejectionReasons(
      Seq(Trip(), Trip.flexFare, Trip(VendorID = Some(9)), Trip(VendorID = Some(9), mta_tax = Some(-0.5))).toDF(),
      october
    )
    val report = QualityReport.compute(validated, october)
    report.rowsRead shouldBe 4
    report.rowsValid shouldBe 2
    report.rowsRejected shouldBe 2
    report.rejectionsByRule shouldBe Seq("vendor_invalide" -> 2L, "montant_negatif" -> 1L)
  }

  "TripSchema.normalize" should "ramener un fichier brut au schéma du contrat (noms, types, colonnes absentes)" in {
    // Comme les fichiers de 2025-11 à 2026-05, avec Airport_fee en majuscule, des codes en bigint et sans
    // request_source
    val raw = Seq((2L, 1L, 1L, 1.75, "N")).toDF("VendorID", "passenger_count", "payment_type", "Airport_fee",
      "store_and_fwd_flag")
    val normalized = TripSchema.normalize(raw)
    normalized.columns.toSeq shouldBe TripSchema.ColumnNames
    normalized.schema("VendorID").dataType shouldBe IntegerType
    normalized.schema("tpep_pickup_datetime").dataType shouldBe TimestampNTZType
    normalized.select("airport_fee").as[Double].head() shouldBe 1.75
    normalized.select("request_source").head().isNullAt(0) shouldBe true
    TripSchema.missingColumns(raw) should contain("request_source")
    TripSchema.missingColumns(raw) should not contain "airport_fee"
  }
}
