package fr.cytech.integration

import org.apache.spark.sql.functions._
import org.apache.spark.sql.{Column, DataFrame}

/** The data contract: NYC TLC data dictionary + the constraints of the exo3 warehouse.
  * A row is kept only if it passes every rule. */
object Validation {

  val Vendors      = Seq(1, 2, 6, 7)
  val RateCodes    = Seq(1, 2, 3, 4, 5, 6, 99)
  val PaymentTypes = Seq(0, 1, 2, 3, 4, 5, 6)
  val UnknownRate  = 99

  private val pickup = col("tpep_pickup_datetime")

  /** (name, condition a valid row satisfies) */
  def rules(month: Month): Seq[(String, Column)] = Seq(
    "pickup inside the month"    -> (pickup >= month.start && pickup < month.end),
    "dropoff after pickup"       -> (col("tpep_dropoff_datetime") >= col("tpep_pickup_datetime")),
    "positive distance"          -> (col("trip_distance") > 0),
    "no negative amount"         -> (col("fare_amount") >= 0 && col("total_amount") >= 0),
    "known vendor"               -> col("VendorID").isin(Vendors: _*),
    "known payment type"         -> col("payment_type").isin(PaymentTypes: _*),
    "known rate code or empty"   -> (col("RatecodeID").isNull || col("RatecodeID").isin(RateCodes: _*)),
    "known pickup zone"          -> col("PULocationID").between(1, 265),
    "known dropoff zone"         -> col("DOLocationID").between(1, 265),
    "passengers empty or >= 0"   -> (col("passenger_count").isNull || col("passenger_count") >= 0),
    "store flag empty, Y or N"   -> (col("store_and_fwd_flag").isNull || col("store_and_fwd_flag").isin("Y", "N"))
  )

  /** Keeps valid rows. Flex Fare trips (payment type 0) come without a rate code:
    * they are kept, with the rate code set to 99 "Unknown". */
  def clean(raw: DataFrame, month: Month): DataFrame = {
    val isValid = rules(month).map { case (_, rule) => coalesce(rule, lit(false)) }.reduce(_ && _)

    raw
      .filter(isValid)
      .withColumn("RatecodeID", coalesce(col("RatecodeID"), lit(UnknownRate.toLong)))
  }

  /** Number of rows breaking each rule (a row can break several), in one pass. */
  def report(raw: DataFrame, month: Month): Seq[(String, Long)] = {
    val counts = rules(month).map { case (name, rule) =>
      sum(when(coalesce(rule, lit(false)), 0).otherwise(1)).as(name)
    }
    val row = raw.agg(counts.head, counts.tail: _*).head()

    rules(month).map { case (name, _) => name -> row.getAs[Long](name) }
  }
}
