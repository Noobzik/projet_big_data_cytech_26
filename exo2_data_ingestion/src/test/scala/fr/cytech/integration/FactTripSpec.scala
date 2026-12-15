package fr.cytech.integration

import java.math.{BigDecimal => JBigDecimal}
import java.sql.Date
import java.time.{Instant, LocalDateTime, YearMonth}

import org.apache.spark.sql.{DataFrame, Row}
import org.apache.spark.sql.types._
import org.scalatest.funsuite.AnyFunSuite

class FactTripSpec extends AnyFunSuite with TestTrips {

  private val contract = Contract.load().fold(e => throw new IllegalStateException(e), identity)
  private val jan2025 = YearMonth.of(2025, 1)
  private val sourceFile = "s3a://datalake/nyc_raw/yellow_tripdata_2025-01.parquet"

  import SparkTestSession.spark.implicits._

  /** Mêmes correspondances que insertion.sql (exo 3). Les clés de zone sont décalées de 1000 pour les distinguer. */
  private val dims = Dimensions(
    vendor = Seq((1, 1), (2, 2), (6, 3), (7, 4)).toDF("vendor_id", "vendor_key"),
    rateCode = Seq((1, 1), (2, 2), (3, 3), (4, 4), (5, 5), (6, 6), (99, 7)).toDF("rate_code_id", "rate_code_key"),
    paymentType = (0 to 6).map(id => (id, id + 1)).toDF("payment_type_id", "payment_type_key"),
    location = (1 to 265).map(id => (id, id + 1000)).toDF("location_id", "location_key")
  )

  /** Courses brutes -> courses validées avec les colonnes techniques, comme dans le job. */
  private def validated(rows: Seq[Map[String, Any]]): DataFrame = {
    val result = Validation.validate(rawDf(rows), contract, jan2025)
    assert(result.rejected.count() == 0, "les courses de test doivent passer le contrat")
    Validation.withTechnicalColumns(result.valid, sourceFile, Instant.now(), jan2025)
  }

  private def facts(rows: Map[String, Any]*): DataFrame = FactTrip.build(validated(rows), dims, jan2025)

  private def single(rows: Map[String, Any]*): Row = {
    val all = facts(rows: _*).collect()
    assert(all.length == 1)
    all.head
  }

  private def dec(text: String): JBigDecimal = new JBigDecimal(text)

  test("les colonnes et les types correspondent à la table fact_trip de l'exo 3") {
    val schema = facts(validTrip).schema
    assert(schema.fieldNames.toSeq == FactTrip.Columns)
    val types = schema.fields.map(f => f.name -> f.dataType).toMap
    Seq("source_year", "source_month", "pickup_time", "vendor_key", "rate_code_key", "payment_type_key",
      "passenger_count").foreach(name => assert(types(name) == ShortType, name))
    Seq("pickup_location_key", "dropoff_location_key").foreach(name => assert(types(name) == IntegerType, name))
    assert(types("pickup_date") == DateType)
    assert(types("trip_distance") == DecimalType(12, 3))
    assert(types("duration_minutes") == DecimalType(10, 2))
    Seq("fare_amount", "tip_amount", "total_amount", "cbd_congestion_fee")
      .foreach(name => assert(types(name) == DecimalType(12, 2), name))
    assert(types("is_congestion_zone_trip") == BooleanType)
  }

  test("les identifiants TLC sont remplacés par les clés techniques des dimensions") {
    val row = single(trip("VendorID" -> 7, "RatecodeID" -> 99L, "payment_type" -> 1L))
    assert(row.getAs[Short]("vendor_key") == 4)
    assert(row.getAs[Short]("rate_code_key") == 7)
    assert(row.getAs[Short]("payment_type_key") == 2)
    assert(row.getAs[Int]("pickup_location_key") == 1161)
    assert(row.getAs[Int]("dropoff_location_key") == 1236)
  }

  test("date, heure, durée et mois source sont calculés depuis la course") {
    val row = single(trip(
      "tpep_pickup_datetime" -> LocalDateTime.of(2025, 1, 31, 23, 50, 0),
      "tpep_dropoff_datetime" -> LocalDateTime.of(2025, 2, 1, 0, 12, 30)))
    assert(row.getAs[Date]("pickup_date") == Date.valueOf("2025-01-31"))
    assert(row.getAs[Short]("pickup_time") == 23)
    assert(row.getAs[JBigDecimal]("duration_minutes") == dec("22.50"))
    assert(row.getAs[Short]("source_year") == 2025)
    assert(row.getAs[Short]("source_month") == 1)
    assert(row.getAs[String]("source_file") == sourceFile)
  }

  test("les montants sont arrondis au centime et la distance au millième") {
    val row = single(trip("fare_amount" -> 15.604, "trip_distance" -> 2.4567))
    assert(row.getAs[JBigDecimal]("fare_amount") == dec("15.60"))
    assert(row.getAs[JBigDecimal]("trip_distance") == dec("2.457"))
    assert(row.getAs[JBigDecimal]("total_amount") == dec("23.35"))
  }

  test("une course est dans la zone de péage urbain si elle paie le cbd_congestion_fee") {
    val rows = facts(trip("cbd_congestion_fee" -> 0.75), trip("cbd_congestion_fee" -> 0.0))
      .select("cbd_congestion_fee", "is_congestion_zone_trip").collect()
      .map(r => r.getAs[JBigDecimal](0) -> r.getBoolean(1)).toSet
    assert(rows == Set(dec("0.75") -> true, dec("0.00") -> false))
  }

  test("un fichier sans cbd_congestion_fee (avant 2025) donne un péage à 0, hors zone") {
    val schema = rawSchema.filterNot(_._1 == "cbd_congestion_fee")
    val raw = rawDf(Seq(validTrip), schema)
    val valid = Validation.withTechnicalColumns(
      Validation.validate(raw, contract, jan2025).valid, sourceFile, Instant.now(), jan2025)
    val row = FactTrip.build(valid, dims, jan2025).collect().head
    assert(row.getAs[JBigDecimal]("cbd_congestion_fee") == dec("0.00"))
    assert(!row.getAs[Boolean]("is_congestion_zone_trip"))
  }

  test("un nombre de passagers absent reste nul (colonne facultative de fact_trip)") {
    val row = single(trip("passenger_count" -> null))
    assert(row.isNullAt(row.fieldIndex("passenger_count")))
  }

  test("un identifiant absent d'une dimension est détecté avant l'écriture") {
    val withoutHelix = dims.copy(vendor = Seq((1, 1), (2, 2), (6, 3)).toDF("vendor_id", "vendor_key"))
    val built = FactTrip.build(validated(Seq(validTrip, trip("VendorID" -> 7))), withoutHelix, jan2025)
    assert(built.count() == 2, "aucune course n'est perdue par les jointures")
    assert(FactTrip.unresolved(built).count() == 1)
    assert(FactTrip.unresolved(facts(validTrip)).count() == 0)
  }
}
