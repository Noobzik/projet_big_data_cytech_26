package fr.cytech.integration

import org.apache.spark.sql.{Column, DataFrame}
import org.apache.spark.sql.functions._
import org.apache.spark.sql.types._

import java.time.YearMonth

/**
 * Logique métier pure (sans I/O) : facilement testable avec un petit DataFrame.
 *
 *  - [[normalize]]  : harmonise le schéma (noms et types varient selon les années)
 *  - [[validate]]   : applique le contrat de données NYC TLC (branche 1)
 *  - [[toFactTrip]] : transforme une course valide en ligne de fact_trip (branche 2)
 */
object Transformations {

  val ValidVendors: Seq[Int] = Seq(1, 2, 6, 7)
  val ValidRateCodes: Seq[Int] = Seq(1, 2, 3, 4, 5, 6, 99)
  val ValidPaymentTypes: Seq[Int] = 0 to 6
  val UnknownRateCode = 99
  val MaxTripHours = 24
  val MaxTripDistance = 200.0

  val MoneyColumns: Seq[String] = Seq(
    "fare_amount", "extra", "mta_tax", "tip_amount", "tolls_amount", "improvement_surcharge",
    "congestion_surcharge", "airport_fee", "cbd_congestion_fee", "total_amount"
  )

  /** Schéma canonique de la donnée nettoyée (sortie de la branche 1). */
  val CanonicalColumns: Seq[(String, DataType)] = Seq(
    "vendor_id" -> IntegerType,
    "pickup_datetime" -> TimestampType,
    "dropoff_datetime" -> TimestampType,
    "passenger_count" -> IntegerType,
    "trip_distance" -> DoubleType,
    "rate_code_id" -> IntegerType,
    "store_and_fwd_flag" -> StringType,
    "pu_location_id" -> IntegerType,
    "do_location_id" -> IntegerType,
    "payment_type" -> IntegerType
  ) ++ MoneyColumns.map(_ -> DoubleType)

  /** Correspondance nom source (en minuscules) -> nom canonique. */
  private val Renames: Map[String, String] = Map(
    "vendorid" -> "vendor_id",
    "tpep_pickup_datetime" -> "pickup_datetime",
    "tpep_dropoff_datetime" -> "dropoff_datetime",
    "ratecodeid" -> "rate_code_id",
    "pulocationid" -> "pu_location_id",
    "dolocationid" -> "do_location_id"
  )

  /**
   * Renomme et caste les colonnes vers le schéma canonique.
   * Les colonnes absentes (ex. cbd_congestion_fee avant 2025) sont créées à null.
   */
  def normalize(raw: DataFrame): DataFrame = {
    val byName = raw.columns.map(c => Renames.getOrElse(c.toLowerCase, c.toLowerCase) -> c).toMap
    val cols: Seq[Column] = CanonicalColumns.map { case (name, tpe) =>
      byName.get(name) match {
        case Some(src) => col(s"`$src`").cast(tpe).as(name)
        case None => lit(null).cast(tpe).as(name)
      }
    }
    raw.select(cols: _*)
  }

  /**
   * Nettoyage + règles du contrat de données (dictionnaire NYC TLC Yellow Taxi).
   * Les valeurs manquantes "réparables" sont complétées, les lignes incohérentes rejetées.
   *
   * @param month mois attendu du fichier : les courses hors de ce mois sont rejetées
   */
  def validate(df: DataFrame, month: YearMonth): DataFrame = {
    val start = tsLit(month.atDay(1).atStartOfDay())
    val end = tsLit(month.plusMonths(1).atDay(1).atStartOfDay())
    val durationSec = unix_timestamp(col("dropoff_datetime")) - unix_timestamp(col("pickup_datetime"))

    val filled = df
      .withColumn("rate_code_id", coalesce(col("rate_code_id"), lit(UnknownRateCode)))
      .withColumn("store_and_fwd_flag", upper(trim(col("store_and_fwd_flag"))))
      .na.fill(0.0, MoneyColumns.filterNot(_ == "total_amount").filterNot(_ == "fare_amount"))

    filled.filter(
      col("vendor_id").isin(ValidVendors: _*) &&
        col("pickup_datetime").isNotNull && col("dropoff_datetime").isNotNull &&
        col("pickup_datetime") >= start && col("pickup_datetime") < end &&
        durationSec > 0 && durationSec <= MaxTripHours * 3600 &&
        (col("passenger_count").isNull || col("passenger_count").between(0, 9)) &&
        col("trip_distance").between(0.0, MaxTripDistance) &&
        col("rate_code_id").isin(ValidRateCodes: _*) &&
        (col("store_and_fwd_flag").isNull || col("store_and_fwd_flag").isin("Y", "N")) &&
        col("pu_location_id").between(1, 265) && col("do_location_id").between(1, 265) &&
        col("payment_type").isin(ValidPaymentTypes: _*) &&
        col("fare_amount") >= 0 && col("tip_amount") >= 0 && col("tolls_amount") >= 0 &&
        col("total_amount") >= 0
    )
  }

  /** Clé de date AAAAMMJJ, alignée sur dim_date.date_id. */
  def dateKey(ts: Column): Column = date_format(ts, "yyyyMMdd").cast(IntegerType)

  /** Transformation en mémoire vers le format de la table de faits du Data Warehouse. */
  def toFactTrip(valid: DataFrame, sourceFile: String): DataFrame = {
    val keys: Seq[Column] = Seq(
      col("vendor_id").cast(ShortType),
      dateKey(col("pickup_datetime")).as("pickup_date_id"),
      hour(col("pickup_datetime")).cast(ShortType).as("pickup_hour_id"),
      dateKey(col("dropoff_datetime")).as("dropoff_date_id"),
      hour(col("dropoff_datetime")).cast(ShortType).as("dropoff_hour_id"),
      col("pu_location_id").cast(ShortType),
      col("do_location_id").cast(ShortType),
      col("rate_code_id").cast(ShortType),
      col("payment_type").cast(ShortType).as("payment_type_id"),
      col("pickup_datetime"),
      col("dropoff_datetime"),
      col("store_and_fwd_flag"),
      col("passenger_count").cast(ShortType),
      round(col("trip_distance"), 2).cast(DecimalType(8, 2)).as("trip_distance"),
      round((unix_timestamp(col("dropoff_datetime")) - unix_timestamp(col("pickup_datetime"))) / 60.0, 2)
        .cast(DecimalType(8, 2)).as("trip_duration_min")
    )
    val amounts = MoneyColumns.map(c => round(col(c), 2).cast(DecimalType(10, 2)).as(c))
    valid.select(keys ++ amounts :+ lit(sourceFile).as("source_file"): _*)
  }

  private def tsLit(ldt: java.time.LocalDateTime): Column = lit(java.sql.Timestamp.valueOf(ldt))
}
