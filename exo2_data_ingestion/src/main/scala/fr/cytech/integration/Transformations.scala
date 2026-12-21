package fr.cytech.integration

import org.apache.spark.sql.DataFrame
import org.apache.spark.sql.functions._

object Transformations {

  /** Met les colonnes aux noms et types de la table de faits fact_trip. */
  def toFact(clean: DataFrame): DataFrame =
    clean.select(
      col("VendorID").cast("int").as("vendor_id"),
      date_format(col("tpep_pickup_datetime"), "yyyyMMdd").cast("int").as("pickup_date_key"),
      col("tpep_pickup_datetime").as("pickup_ts"),
      col("tpep_dropoff_datetime").as("dropoff_ts"),
      col("PULocationID").cast("int").as("pu_location_id"),
      col("DOLocationID").cast("int").as("do_location_id"),
      col("RatecodeID").cast("int").as("rate_code_id"),
      col("payment_type").cast("int").as("payment_type_id"),
      col("store_and_fwd_flag").as("store_and_fwd_flag"),
      col("passenger_count").cast("int").as("passenger_count"),
      col("trip_distance"),
      col("fare_amount"),
      col("extra"),
      col("mta_tax"),
      col("tip_amount"),
      col("tolls_amount"),
      col("improvement_surcharge"),
      col("congestion_surcharge"),
      col("Airport_fee").as("airport_fee"),
      col("cbd_congestion_fee"),
      col("total_amount")
    )
}
