package fr.cytech.integration

import org.apache.spark.sql.DataFrame
import org.apache.spark.sql.functions._
import org.apache.spark.sql.types.{DecimalType, IntegerType, ShortType}

/** Branche 2, transforme une course valide en ligne de la table de faits `fact_trip` (modèle en flocon de l'Ex 3). */
object FactTransformations {

  /** Code du dictionnaire pour un tarif inconnu. Un RatecodeID absent (course Flex Fare) devient 99. */
  val UnknownRateCode = 99

  /** Les dix montants du contrat, stockés en numeric(8,2) (au centime près) dans le Data Warehouse. */
  val Amounts: Seq[String] = Validation.RequiredAmounts ++ Validation.OptionalAmounts

  /** Une clé étrangère de fact_trip, avec sa colonne, sa table de dimension et la clé de cette dimension. */
  final case class DimensionKey(factColumn: String, dimensionTable: String, dimensionColumn: String)

  val DimensionKeys: Seq[DimensionKey] = Seq(
    DimensionKey("pickup_date_id", "dim_date", "date_id"),
    DimensionKey("pickup_time_id", "dim_time", "time_id"),
    DimensionKey("pickup_location_id", "dim_location", "location_id"),
    DimensionKey("dropoff_location_id", "dim_location", "location_id"),
    DimensionKey("vendor_id", "dim_vendor", "vendor_id"),
    DimensionKey("rate_code_id", "dim_rate_code", "rate_code_id"),
    DimensionKey("payment_type_id", "dim_payment_type", "payment_type_id")
  )

  /** Colonnes écrites dans fact_trip (trip_id est généré par PostgreSQL). */
  val FactColumns: Seq[String] =
    DimensionKeys.map(_.factColumn) ++
      Seq("store_and_forward", "request_source", "passenger_count", "trip_distance", "trip_duration_s") ++ Amounts

  /** Transforme les courses valides (schéma du contrat) en lignes de fact_trip. */
  def toFactRows(validTrips: DataFrame): DataFrame = {
    val pickup = col("tpep_pickup_datetime")
    val keys = Seq(
      (year(pickup) * 10000 + month(pickup) * 100 + dayofmonth(pickup)).as("pickup_date_id"), // AAAAMMJJ
      (hour(pickup) * 60 + minute(pickup)).cast(ShortType).as("pickup_time_id"), // minute de la journée
      col("PULocationID").cast(ShortType).as("pickup_location_id"),
      col("DOLocationID").cast(ShortType).as("dropoff_location_id"),
      col("VendorID").cast(ShortType).as("vendor_id"),
      coalesce(col("RatecodeID"), lit(UnknownRateCode)).cast(ShortType).as("rate_code_id"),
      col("payment_type").cast(ShortType).as("payment_type_id")
    )
    val attributes = Seq(
      when(col("store_and_fwd_flag") === "Y", true).when(col("store_and_fwd_flag") === "N", false)
        .as("store_and_forward"),
      col("request_source"),
      col("passenger_count").cast(ShortType).as("passenger_count"),
      col("trip_distance").cast(DecimalType(6, 2)).as("trip_distance"),
      Validation.durationSeconds.cast(IntegerType).as("trip_duration_s")
    )
    val amounts = Amounts.map(name => col(name).cast(DecimalType(8, 2)).as(name))
    validTrips.select(keys ++ attributes ++ amounts: _*)
  }

  /** Renvoie, pour chaque clé étrangère, les valeurs absentes de sa dimension (anti-jointure, 10 exemples au plus).
    * La liste doit être vide avant d'écrire dans PostgreSQL.
    *
    * @param dimensions tables de dimension lues dans le Data Warehouse, par nom de table
    */
  def missingKeys(facts: DataFrame, dimensions: Map[String, DataFrame]): Seq[(DimensionKey, Seq[Long])] =
    DimensionKeys.flatMap { key =>
      val known = dimensions(key.dimensionTable).select(col(key.dimensionColumn).cast("long").as("key"))
      val missing = facts
        .select(col(key.factColumn).cast("long").as("key"))
        .distinct()
        .join(broadcast(known), Seq("key"), "left_anti")
        .limit(10)
        .collect()
        .map(_.getLong(0))
        .toSeq
        .sorted
      if (missing.isEmpty) None else Some(key -> missing)
    }
}
