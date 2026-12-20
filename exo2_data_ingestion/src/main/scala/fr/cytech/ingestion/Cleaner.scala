package fr.cytech.ingestion

import org.apache.spark.sql.{Column, DataFrame}
import org.apache.spark.sql.functions._

/**
 * Cleaning rules of exercise 2, shared by both branches (clean parquet and PostgreSQL).
 *
 * Principle: only invalid rows are rejected (they break the TLC data dictionary, a constraint of
 * the warehouse, or physics). Atypical but real rows (refunds, zero distances, very high fares)
 * are kept; exercise 5 chooses its own training data. See the README for the figures behind each rule.
 */
object Cleaner {

  /** Above these values a trip is considered impossible and rejected. */
  val MaxDurationMinutes: Double = 24 * 60
  val MaxDistanceMiles: Double = 500.0

  /** Passenger counts outside this range mean "not filled in" and become NULL. */
  val MinPassengers: Int = 1
  val MaxPassengers: Int = 6

  /** Rate code given to trips without one (Flex Fare trips), "Null/unknown" in the dictionary. */
  val UnknownRateCode: Int = 99

  /** Reasons written in the `reject_reason` column of the rejected rows. */
  object Reason {
    val MissingValue = "missing_required_value"
    val OutsideMonth = "pickup_outside_month"
    val DropoffBeforePickup = "dropoff_before_pickup"
    val UnknownVendor = "unknown_vendor"
    val UnknownRateCode = "unknown_rate_code"
    val UnknownPaymentType = "unknown_payment_type"
    val UnknownLocation = "unknown_location"
    val InvalidStoreAndFwdFlag = "invalid_store_and_fwd_flag"
    val NegativeDistance = "negative_distance"
    val DurationTooLong = "duration_over_24h"
    val DistanceTooLong = "distance_over_500_miles"
  }

  /** Columns of a cleaned trip, with the names of the warehouse (fact_trip). */
  val CleanColumns: Seq[String] = Seq(
    "vendor_id", "pickup_datetime", "dropoff_datetime", "passenger_count", "trip_distance",
    "rate_code_id", "store_and_fwd_flag", "pickup_location_id", "dropoff_location_id", "payment_type_id",
    "fare_amount", "extra", "mta_tax", "tip_amount", "tolls_amount", "improvement_surcharge",
    "total_amount", "congestion_surcharge", "airport_fee", "cbd_congestion_fee")

  /** Columns that may not be NULL in fact_trip. */
  private val RequiredColumns: Seq[String] = Seq(
    "vendor_id", "pickup_datetime", "dropoff_datetime", "trip_distance", "pickup_location_id",
    "dropoff_location_id", "payment_type_id", "fare_amount", "extra", "mta_tax", "tip_amount",
    "tolls_amount", "improvement_surcharge", "total_amount")

  /**
   * Result of the cleaning of one month.
   *
   * @param valid    cleaned trips, with the columns of [[CleanColumns]]
   * @param rejected rejected trips, with the same columns plus `reject_reason`
   */
  case class Result(valid: DataFrame, rejected: DataFrame)

  /**
   * Cleans the raw trips of one monthly file.
   *
   * @param raw       raw trips, as published by the TLC (columns VendorID, tpep_pickup_datetime, ...)
   * @param fileYear  year of the file: trips whose pickup is in another month are rejected
   * @param fileMonth month of the file (1 to 12)
   */
  def clean(raw: DataFrame, fileYear: Int, fileMonth: Int): Result = {
    val withReason = normalize(raw).withColumn("reject_reason", rejectReason(fileYear, fileMonth))
    val valid = fix(withReason.filter(col("reject_reason").isNull)).select(CleanColumns.map(col): _*)
    val rejected = withReason.filter(col("reject_reason").isNotNull)
    Result(valid, rejected)
  }

  /**
   * Renames the raw columns to the warehouse names and gives them stable types.
   *
   * The raw types change between years (e.g. passenger_count is a double in some files and a
   * long in others) and some columns only exist in recent files (cbd_congestion_fee from 2025),
   * so every month ends up with the same schema.
   */
  def normalize(raw: DataFrame): DataFrame = {
    def source(name: String): Column =
      if (raw.columns.exists(_.equalsIgnoreCase(name))) col(name) else lit(null)
    def asInt(name: String): Column = source(name).cast("int")
    def asDouble(name: String): Column = source(name).cast("double")

    raw.select(
      asInt("VendorID").as("vendor_id"),
      source("tpep_pickup_datetime").cast("timestamp_ntz").as("pickup_datetime"),
      source("tpep_dropoff_datetime").cast("timestamp_ntz").as("dropoff_datetime"),
      asInt("passenger_count").as("passenger_count"),
      asDouble("trip_distance").as("trip_distance"),
      asInt("RatecodeID").as("rate_code_id"),
      source("store_and_fwd_flag").cast("string").as("store_and_fwd_flag"),
      asInt("PULocationID").as("pickup_location_id"),
      asInt("DOLocationID").as("dropoff_location_id"),
      asInt("payment_type").as("payment_type_id"),
      asDouble("fare_amount").as("fare_amount"),
      asDouble("extra").as("extra"),
      asDouble("mta_tax").as("mta_tax"),
      asDouble("tip_amount").as("tip_amount"),
      asDouble("tolls_amount").as("tolls_amount"),
      asDouble("improvement_surcharge").as("improvement_surcharge"),
      asDouble("total_amount").as("total_amount"),
      asDouble("congestion_surcharge").as("congestion_surcharge"),
      asDouble("airport_fee").as("airport_fee"),
      asDouble("cbd_congestion_fee").as("cbd_congestion_fee")
    )
  }

  /**
   * Reason why a normalized trip is rejected, or NULL if it is valid.
   * When a trip breaks several rules, the first one in this list is kept.
   */
  private def rejectReason(fileYear: Int, fileMonth: Int): Column = {
    val pickup = col("pickup_datetime")
    // timestamp + interval is plain arithmetic: unlike timestampdiff, it does not go through the
    // session time zone, so daylight saving time cannot change the result
    val maxDropoff = pickup + expr(s"INTERVAL ${MaxDurationMinutes.toInt} MINUTES")

    def notIn(name: String, allowed: Set[Int]): Column = !col(name).isin(allowed.toSeq: _*)
    def isUnknownZone(name: String): Column =
      !col(name).between(TlcDictionary.MinLocationId, TlcDictionary.MaxLocationId)

    val rules: Seq[(Column, String)] = Seq(
      RequiredColumns.map(name => col(name).isNull).reduce(_ || _) -> Reason.MissingValue,
      (year(pickup) =!= fileYear || month(pickup) =!= fileMonth) -> Reason.OutsideMonth,
      (col("dropoff_datetime") < pickup) -> Reason.DropoffBeforePickup,
      notIn("vendor_id", TlcDictionary.VendorIds) -> Reason.UnknownVendor,
      (col("rate_code_id").isNotNull && notIn("rate_code_id", TlcDictionary.RateCodeIds)) -> Reason.UnknownRateCode,
      notIn("payment_type_id", TlcDictionary.PaymentTypeIds) -> Reason.UnknownPaymentType,
      (isUnknownZone("pickup_location_id") || isUnknownZone("dropoff_location_id")) -> Reason.UnknownLocation,
      (col("store_and_fwd_flag").isNotNull && !col("store_and_fwd_flag").isin(TlcDictionary.StoreAndFwdFlags.toSeq: _*))
        -> Reason.InvalidStoreAndFwdFlag,
      (col("trip_distance") < 0) -> Reason.NegativeDistance,
      (col("dropoff_datetime") > maxDropoff) -> Reason.DurationTooLong,
      (col("trip_distance") > MaxDistanceMiles) -> Reason.DistanceTooLong
    )

    // when(rule 1, reason 1).when(rule 2, reason 2)... : the first matching rule wins, NULL if none
    val (firstRule, firstReason) = rules.head
    rules.tail.foldLeft(when(firstRule, firstReason)) { case (acc, (rule, reason)) => acc.when(rule, reason) }
  }

  /** Corrections applied to the valid trips: missing codes become "unknown". */
  private def fix(trips: DataFrame): DataFrame = {
    val passengers = col("passenger_count")
    trips
      .withColumn("rate_code_id", coalesce(col("rate_code_id"), lit(UnknownRateCode)))
      .withColumn("passenger_count",
        when(passengers.between(MinPassengers, MaxPassengers), passengers).otherwise(lit(null).cast("int")))
  }
}
