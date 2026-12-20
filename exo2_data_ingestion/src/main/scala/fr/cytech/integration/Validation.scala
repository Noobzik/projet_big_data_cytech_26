package fr.cytech.integration

import java.time.YearMonth

import org.apache.spark.sql.{Column, DataFrame}
import org.apache.spark.sql.functions._

/** Branche 1 de l'Ex 2, qui valide les courses selon le contrat de la TLC et quelques règles de bon sens.
  *
  * Chaque règle est vraie quand la course est invalide. On garde tous les motifs d'une course pour compter les
  * rejets règle par règle, et une course sans motif est valide.
  *
  * Une valeur absente passe quand le contrat l'autorise. Les courses Flex Fare (payment_type = 0) n'ont ni nombre
  * de passagers, ni RatecodeID, ni store_and_fwd_flag, ni congestion_surcharge, ni airport_fee.
  */
object Validation {

  /** Une règle, avec son code de rejet, son explication et la condition vraie quand la course l'enfreint. */
  final case class Rule(code: String, description: String, violated: Column)

  /** Motifs de rejet de la course, liste vide si elle est valide. */
  val ReasonsColumn = "rejection_reasons"

  // Valeurs autorisées par le dictionnaire de la TLC
  val VendorIds: Seq[Int] = Seq(1, 2, 6, 7)
  val RateCodes: Seq[Int] = Seq(1, 2, 3, 4, 5, 6, 99)
  val PaymentTypes: Seq[Int] = 0 to 6
  val StoreAndForwardFlags: Seq[String] = Seq("Y", "N")
  val MinLocationId = 1 // la zone 264 est inconnue, la 265 est hors de New York
  val MaxLocationId = 265
  val RequestSourcePattern = "^(CC|A|HV[0-9]{4}|EH[0-9]{4})$"

  // Bornes de bon sens, tirées des 12 mois chargés et justifiées dans le rapport
  val MaxPassengers = 9
  val MaxDistanceMiles = 100.0
  val MaxDurationSeconds: Long = 6L * 3600
  val MaxSpeedMph = 100.0
  val MaxAmount = 1000.0

  /** Montants toujours renseignés. */
  val RequiredAmounts: Seq[String] =
    Seq("fare_amount", "extra", "mta_tax", "tip_amount", "tolls_amount", "improvement_surcharge", "total_amount")

  /** Montants qui peuvent manquer, pour une course Flex Fare ou dans les fichiers d'avant le péage CBD (2025). */
  val OptionalAmounts: Seq[String] = Seq("congestion_surcharge", "airport_fee", "cbd_congestion_fee")

  private val pickup = col("tpep_pickup_datetime")
  private val dropoff = col("tpep_dropoff_datetime")
  private val distance = col("trip_distance")

  /** Durée de la course en secondes, absente si une des deux dates manque. */
  val durationSeconds: Column = timestamp_diff("SECOND", pickup, dropoff)

  /** Vitesse moyenne en mph, calculée seulement quand la durée est positive. */
  val speedMph: Column = when(durationSeconds > 0, distance * 3600 / durationSeconds)

  def rules(month: YearMonth): Seq[Rule] = {
    val monthStart = lit(month.atDay(1).atStartOfDay())
    val nextMonthStart = lit(month.plusMonths(1).atDay(1).atStartOfDay())
    val amounts = (RequiredAmounts ++ OptionalAmounts).map(col)
    Seq(
      Rule("vendor_invalide", "VendorID absent ou hors de {1, 2, 6, 7}",
        col("VendorID").isNull || !col("VendorID").isin(VendorIds: _*)),
      Rule("date_manquante", "date de prise en charge ou de dépose absente", pickup.isNull || dropoff.isNull),
      Rule("hors_mois_fichier", "prise en charge en dehors du mois du fichier",
        pickup < monthStart || pickup >= nextMonthStart),
      Rule("duree_negative_ou_nulle", "dépose avant la prise en charge, ou moins d'une seconde après",
        durationSeconds <= 0),
      Rule("duree_excessive", "course de plus de 6 heures", durationSeconds > MaxDurationSeconds),
      Rule("passagers_invalide", "nombre de passagers hors de 0 à 9 (absent autorisé)",
        col("passenger_count") < 0 || col("passenger_count") > MaxPassengers),
      Rule("distance_invalide", "distance absente, négative ou supérieure à 100 miles",
        distance.isNull || distance < 0 || distance > MaxDistanceMiles),
      Rule("vitesse_impossible", "vitesse moyenne supérieure à 100 mph", speedMph > MaxSpeedMph),
      Rule("ratecode_invalide", "RatecodeID hors de {1, 2, 3, 4, 5, 6, 99} (absent autorisé)",
        col("RatecodeID").isNotNull && !col("RatecodeID").isin(RateCodes: _*)),
      Rule("store_and_fwd_invalide", "store_and_fwd_flag autre que Y ou N (absent autorisé)",
        col("store_and_fwd_flag").isNotNull && !col("store_and_fwd_flag").isin(StoreAndForwardFlags: _*)),
      Rule("zone_invalide", "zone de départ ou d'arrivée absente ou hors de 1 à 265",
        Seq("PULocationID", "DOLocationID").map(c => col(c).isNull || !col(c).between(MinLocationId, MaxLocationId))
          .reduce(_ || _)),
      Rule("paiement_invalide", "payment_type absent ou hors de 0 à 6",
        col("payment_type").isNull || !col("payment_type").isin(PaymentTypes: _*)),
      Rule("montant_manquant", "un montant obligatoire est absent", RequiredAmounts.map(col(_).isNull).reduce(_ || _)),
      Rule("montant_negatif", "un montant est négatif (ligne d'annulation ou de correction)",
        amounts.map(_ < 0).reduce(_ || _)),
      Rule("montant_excessif", "un montant dépasse 1 000 $", amounts.map(_ > MaxAmount).reduce(_ || _)),
      Rule("source_demande_invalide", "request_source hors de CC, A, HVxxxx, EHxxxx (absent autorisé)",
        col("request_source").isNotNull && !col("request_source").rlike(RequestSourcePattern))
    )
  }

  /** Ajoute les motifs de rejet. Une condition nulle (valeur absente autorisée) ne rejette pas la course. */
  def withRejectionReasons(trips: DataFrame, month: YearMonth): DataFrame = {
    val reasons = rules(month).map(rule => when(coalesce(rule.violated, lit(false)), lit(rule.code)))
    trips.withColumn(ReasonsColumn, filter(array(reasons: _*), _.isNotNull))
  }

  val isValid: Column = size(col(ReasonsColumn)) === 0
}
