package fr.cytech.integration

import java.time.YearMonth

import org.apache.spark.sql.{Column, DataFrame}
import org.apache.spark.sql.functions._
import org.apache.spark.sql.types.{DecimalType, IntegerType, ShortType}

/**
 * Tables de correspondance entre les identifiants TLC et les clés techniques du modèle en flocon (exo 3).
 * Chaque DataFrame a deux colonnes : l'identifiant TLC et la clé, avec les noms de la table PostgreSQL.
 */
final case class Dimensions(vendor: DataFrame, rateCode: DataFrame, paymentType: DataFrame, location: DataFrame)

/**
 * Branche 2 : transforme les courses validées (schéma de nyc_clean) en lignes de fact_trip.
 * Transformation pure (aucune écriture) : testable sur des DataFrames construits à la main.
 */
object FactTrip {

  /** Colonnes de fact_trip écrites par Spark, dans l'ordre de la table (trip_key est généré par PostgreSQL). */
  val Columns: Seq[String] = Seq(
    "source_file", "source_year", "source_month", "pickup_date", "pickup_time",
    "vendor_key", "rate_code_key", "payment_type_key", "pickup_location_key", "dropoff_location_key",
    "passenger_count", "trip_distance", "duration_minutes",
    "fare_amount", "extra", "mta_tax", "tip_amount", "tolls_amount", "improvement_surcharge",
    "congestion_surcharge", "airport_fee", "cbd_congestion_fee", "total_amount", "is_congestion_zone_trip"
  )

  /** Clés obtenues par jointure : une valeur nulle signifie un identifiant absent de la dimension. */
  val KeyColumns: Seq[String] =
    Seq("vendor_key", "rate_code_key", "payment_type_key", "pickup_location_key", "dropoff_location_key")

  private val Amounts = Seq(
    "fare_amount", "extra", "mta_tax", "tip_amount", "tolls_amount", "improvement_surcharge",
    "congestion_surcharge", "airport_fee", "cbd_congestion_fee", "total_amount"
  )

  private def money(name: String): Column = col(name).cast(DecimalType(12, 2)).as(name)

  def build(valid: DataFrame, dims: Dimensions, month: YearMonth): DataFrame = {
    // Les dimensions sont petites (au plus 265 lignes) : diffusées à chaque exécuteur, sans shuffle.
    val vendor = broadcast(dims.vendor.select(col("vendor_id").as("d_vendor_id"), col("vendor_key")))
    val rateCode = broadcast(dims.rateCode.select(col("rate_code_id").as("d_rate_code_id"), col("rate_code_key")))
    val payment = broadcast(
      dims.paymentType.select(col("payment_type_id").as("d_payment_type_id"), col("payment_type_key")))
    val pickupZone = broadcast(
      dims.location.select(col("location_id").as("d_pu_location_id"), col("location_key").as("pickup_location_key")))
    val dropoffZone = broadcast(
      dims.location.select(col("location_id").as("d_do_location_id"), col("location_key").as("dropoff_location_key")))

    // Jointures externes : une course sans correspondance garde une clé nulle, détectée par unresolved().
    val joined = valid
      .join(vendor, col("vendor_id") === col("d_vendor_id"), "left")
      .join(rateCode, col("ratecode_id") === col("d_rate_code_id"), "left")
      .join(payment, col("payment_type") === col("d_payment_type_id"), "left")
      .join(pickupZone, col("pu_location_id") === col("d_pu_location_id"), "left")
      .join(dropoffZone, col("do_location_id") === col("d_do_location_id"), "left")

    val durationSeconds = expr("timestampdiff(SECOND, pickup_datetime, dropoff_datetime)")

    joined.select(
      (Seq(
        col("source_file"),
        lit(month.getYear).cast(ShortType).as("source_year"),
        lit(month.getMonthValue).cast(ShortType).as("source_month"),
        to_date(col("pickup_datetime")).as("pickup_date"),
        // dim_time a une ligne par heure : time_key = heure de prise en charge (0 à 23).
        hour(col("pickup_datetime")).cast(ShortType).as("pickup_time"),
        col("vendor_key").cast(ShortType).as("vendor_key"),
        col("rate_code_key").cast(ShortType).as("rate_code_key"),
        col("payment_type_key").cast(ShortType).as("payment_type_key"),
        col("pickup_location_key").cast(IntegerType).as("pickup_location_key"),
        col("dropoff_location_key").cast(IntegerType).as("dropoff_location_key"),
        col("passenger_count").cast(ShortType).as("passenger_count"),
        col("trip_distance").cast(DecimalType(12, 3)).as("trip_distance"),
        round(durationSeconds / 60.0, 2).cast(DecimalType(10, 2)).as("duration_minutes")
      ) ++ Amounts.map(money) ++ Seq(
        // Course facturée du péage urbain de Manhattan (CBD Congestion Relief Zone, depuis le 5 janvier 2025).
        (coalesce(col("cbd_congestion_fee"), lit(0.0)) > 0).as("is_congestion_zone_trip")
      )): _*
    )
      // fact_trip impose cbd_congestion_fee NOT NULL (0 par défaut) : un supplément absent vaut 0.
      .withColumn("cbd_congestion_fee", coalesce(col("cbd_congestion_fee"), lit(0).cast(DecimalType(12, 2))))
      .select(Columns.map(col): _*)
  }

  /** Lignes dont au moins une clé de dimension n'a pas été trouvée (elles violeraient une clé étrangère). */
  def unresolved(facts: DataFrame): DataFrame =
    facts.filter(KeyColumns.map(name => col(name).isNull).reduce(_ || _))
}
