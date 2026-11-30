package fr.cytech.integration

import java.time.LocalDateTime

import scala.jdk.CollectionConverters._

import org.apache.spark.sql.{DataFrame, Row}
import org.apache.spark.sql.types._

/** Courses brutes construites à la main, avec les colonnes et les types d'un fichier TLC. */
trait TestTrips extends SparkTestSession {

  /** Colonnes et types d'un fichier TLC de 2025, tels que lus dans le parquet. */
  protected val rawSchema: Seq[(String, DataType)] = Seq(
    "VendorID" -> IntegerType,
    "tpep_pickup_datetime" -> TimestampNTZType,
    "tpep_dropoff_datetime" -> TimestampNTZType,
    "passenger_count" -> LongType,
    "trip_distance" -> DoubleType,
    "RatecodeID" -> LongType,
    "store_and_fwd_flag" -> StringType,
    "PULocationID" -> IntegerType,
    "DOLocationID" -> IntegerType,
    "payment_type" -> LongType,
    "fare_amount" -> DoubleType,
    "extra" -> DoubleType,
    "mta_tax" -> DoubleType,
    "tip_amount" -> DoubleType,
    "tolls_amount" -> DoubleType,
    "improvement_surcharge" -> DoubleType,
    "total_amount" -> DoubleType,
    "congestion_surcharge" -> DoubleType,
    "Airport_fee" -> DoubleType,
    "cbd_congestion_fee" -> DoubleType
  )

  protected val pickup = LocalDateTime.of(2025, 1, 15, 8, 30)

  /** Une course valide pour toutes les règles du contrat. */
  protected val validTrip: Map[String, Any] = Map(
    "VendorID" -> 2,
    "tpep_pickup_datetime" -> pickup,
    "tpep_dropoff_datetime" -> pickup.plusMinutes(20),
    "passenger_count" -> 1L,
    "trip_distance" -> 2.5,
    "RatecodeID" -> 1L,
    "store_and_fwd_flag" -> "N",
    "PULocationID" -> 161,
    "DOLocationID" -> 236,
    "payment_type" -> 1L,
    "fare_amount" -> 15.6,
    "extra" -> 0.0,
    "mta_tax" -> 0.5,
    "tip_amount" -> 3.0,
    "tolls_amount" -> 0.0,
    "improvement_surcharge" -> 1.0,
    "total_amount" -> 23.35,
    "congestion_surcharge" -> 2.5,
    "Airport_fee" -> 0.0,
    "cbd_congestion_fee" -> 0.75
  )

  protected def trip(overrides: (String, Any)*): Map[String, Any] = validTrip ++ overrides

  protected def rawDf(rows: Seq[Map[String, Any]], schema: Seq[(String, DataType)] = rawSchema): DataFrame = {
    val struct = StructType(schema.map { case (name, dataType) => StructField(name, dataType, nullable = true) })
    val data = rows.map(row => Row.fromSeq(schema.map { case (name, _) => row.getOrElse(name, null) }))
    spark.createDataFrame(data.asJava, struct)
  }

  protected def reasons(df: DataFrame): List[List[String]] =
    df.collect().toList.map(row => row.getSeq[String](row.fieldIndex(Validation.RejectReasons)).toList)
}
