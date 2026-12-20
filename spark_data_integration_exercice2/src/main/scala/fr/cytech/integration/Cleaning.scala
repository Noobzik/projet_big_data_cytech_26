package fr.cytech.integration

import org.apache.spark.sql.{Column, DataFrame}
import org.apache.spark.sql.functions._

/** Règles de validation des courses NYC Yellow Taxi,
  * d'après le dictionnaire de données officiel TLC.
  */
object Cleaning {

  val ValidVendors: Seq[Int]     = Seq(1, 2, 6, 7)
  val ValidRateCodes: Seq[Long]  = Seq(1L, 2L, 3L, 4L, 5L, 6L, 99L)
  val MaxDurationSeconds: Long   = 24L * 3600L
  val MaxDistanceMiles: Double   = 100.0
  val MaxTotalAmount: Double     = 1000.0

  private val durationSeconds: Column =
    unix_timestamp(col("tpep_dropoff_datetime")) - unix_timestamp(col("tpep_pickup_datetime"))

  /** Corrections (aucune ligne supprimée) :
    * R3 : RatecodeID vide -> 99 (code officiel « inconnu »)
    * R10 : passenger_count = 0 -> vide (inconnu)
    */
  def normalize(df: DataFrame): DataFrame =
    df.withColumn("RatecodeID", coalesce(col("RatecodeID"), lit(99L)))
      .withColumn("passenger_count",
        when(col("passenger_count") === 0, lit(null).cast("long")).otherwise(col("passenger_count")))

  /** Règles de rejet : une ligne est valide si toutes les conditions sont vraies. */
  def rules(month: String): Seq[(String, Column)] = Seq(
    "R1 VendorID connu"         -> col("VendorID").isin(ValidVendors: _*),
    "R2 payment_type 0 a 6"     -> col("payment_type").between(0, 6),
    "R3 RatecodeID connu"       -> col("RatecodeID").isin(ValidRateCodes: _*),
    "R4 store_and_fwd Y/N"      -> (col("store_and_fwd_flag").isNull || col("store_and_fwd_flag").isin("Y", "N")),
    "R5 zones 1 a 265"          -> (col("PULocationID").between(1, 265) && col("DOLocationID").between(1, 265)),
    "R6 date dans le mois"      -> (date_format(col("tpep_pickup_datetime"), "yyyy-MM") === month),
    "R7 duree entre 0 et 24 h"  -> (durationSeconds > 0 && durationSeconds <= MaxDurationSeconds),
    // round(..., 2) : la table de faits stocke NUMERIC(8,2), 0.004 deviendrait 0.00
    "R8 distance 0 a 100 miles" -> (round(col("trip_distance"), 2) > 0 && col("trip_distance") <= MaxDistanceMiles),
    "R9 montants valides"       -> (col("fare_amount") >= 0 && col("total_amount") > 0 &&
                                    col("total_amount") <= MaxTotalAmount)
  )

  /** Condition globale : une valeur vide dans une règle compte comme invalide. */
  def isValid(rules: Seq[(String, Column)]): Column =
    rules.map { case (_, c) => coalesce(c, lit(false)) }.reduce(_ && _)
}
