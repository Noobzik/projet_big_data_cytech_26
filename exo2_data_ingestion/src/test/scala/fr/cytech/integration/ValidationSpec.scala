package fr.cytech.integration

import java.sql.Timestamp
import java.time.{Instant, LocalDateTime, YearMonth}

import scala.jdk.CollectionConverters._

import org.apache.spark.sql.{DataFrame, Row}
import org.apache.spark.sql.types._
import org.scalatest.funsuite.AnyFunSuite

class ValidationSpec extends AnyFunSuite with SparkTestSession {

  private val contract = Contract.load().fold(e => throw new IllegalStateException(e), identity)
  private val jan2025 = YearMonth.of(2025, 1)

  /** Colonnes et types d'un fichier TLC de 2025, tels que lus dans le parquet. */
  private val rawSchema: Seq[(String, DataType)] = Seq(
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

  private val pickup = LocalDateTime.of(2025, 1, 15, 8, 30)

  /** Une course valide pour toutes les règles du contrat. */
  private val validTrip: Map[String, Any] = Map(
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

  private def trip(overrides: (String, Any)*): Map[String, Any] = validTrip ++ overrides

  private def rawDf(rows: Seq[Map[String, Any]], schema: Seq[(String, DataType)] = rawSchema): DataFrame = {
    val struct = StructType(schema.map { case (name, dataType) => StructField(name, dataType, nullable = true) })
    val data = rows.map(row => Row.fromSeq(schema.map { case (name, _) => row.getOrElse(name, null) }))
    spark.createDataFrame(data.asJava, struct)
  }

  private def reasons(df: DataFrame): List[List[String]] =
    df.collect().toList.map(row => row.getSeq[String](row.fieldIndex(Validation.RejectReasons)).toList)

  private def validateOne(row: Map[String, Any], schema: Seq[(String, DataType)] = rawSchema): ValidationResult =
    Validation.validate(rawDf(Seq(row), schema), contract, jan2025)

  /** Pour chaque règle du contrat : une modification de la course valide qui ne viole que cette règle. */
  private val violations: Seq[(String, Seq[(String, Any)])] = Seq(
    "vendor_valide" -> Seq("VendorID" -> 3),
    "ratecode_valide" -> Seq("RatecodeID" -> 7L),
    "paiement_valide" -> Seq("payment_type" -> 7L),
    "zones_valides" -> Seq("DOLocationID" -> 266),
    "depose_apres_prise_en_charge" -> Seq("tpep_dropoff_datetime" -> pickup),
    "prise_en_charge_dans_le_mois" -> Seq(
      "tpep_pickup_datetime" -> LocalDateTime.of(2024, 12, 31, 23, 50),
      "tpep_dropoff_datetime" -> LocalDateTime.of(2025, 1, 1, 0, 10)),
    "distance_positive" -> Seq("trip_distance" -> 0.0),
    "montants_positifs" -> Seq("tip_amount" -> -1.0),
    "store_and_fwd_valide" -> Seq("store_and_fwd_flag" -> "X")
  )

  test("chaque règle du contrat a un cas de test") {
    assert(violations.map(_._1).toSet == contract.rules.map(_.name).toSet)
  }

  violations.foreach { case (rule, overrides) =>
    test(s"règle $rule : la ligne valide est gardée, la ligne invalide est rejetée") {
      val result = Validation.validate(rawDf(Seq(validTrip, trip(overrides: _*))), contract, jan2025)
      assert(result.valid.count() == 1)
      assert(reasons(result.rejected) == List(List(rule)))
    }
  }

  test("une ligne qui viole deux règles a deux raisons, dans l'ordre du contrat") {
    val result = validateOne(trip("VendorID" -> 3, "trip_distance" -> 0.0))
    assert(reasons(result.rejected) == List(List("vendor_valide", "distance_positive")))
  }

  test("une course Flex Fare sans ratecode ni passagers est gardée avec ratecode_id = 99") {
    val result = validateOne(trip("payment_type" -> 0L, "RatecodeID" -> null, "passenger_count" -> null))
    val row = result.valid.collect().head
    assert(row.getAs[Int]("ratecode_id") == 99)
    assert(row.isNullAt(row.fieldIndex("passenger_count")))
    assert(result.rejected.isEmpty)
  }

  test("un fichier sans cbd_congestion_fee obtient la colonne à 0") {
    val before2025 = rawSchema.filterNot(_._1 == "cbd_congestion_fee")
    val oct2024 = trip(
      "tpep_pickup_datetime" -> LocalDateTime.of(2024, 10, 3, 18, 0),
      "tpep_dropoff_datetime" -> LocalDateTime.of(2024, 10, 3, 18, 25))
    val result = Validation.validate(rawDf(Seq(oct2024), before2025), contract, YearMonth.of(2024, 10))
    assert(result.valid.collect().head.getAs[Double]("cbd_congestion_fee") == 0.0)
  }

  test("Airport_fee est renommé en airport_fee, quelle que soit sa casse") {
    Seq("Airport_fee", "airport_fee", "AIRPORT_FEE").foreach { name =>
      val schema = rawSchema.map { case (n, t) => if (n == "Airport_fee") name -> t else n -> t }
      val row = (validTrip - "Airport_fee") + (name -> 1.75)
      val valid = validateOne(row, schema).valid
      assert(valid.columns.count(_.equalsIgnoreCase("airport_fee")) == 1, name)
      assert(valid.collect().head.getAs[Double]("airport_fee") == 1.75, name)
    }
  }

  test("le renommage ignore une colonne absente") {
    val renamed = Validation.rename(rawDf(Seq(validTrip), rawSchema.filterNot(_._1 == "VendorID")), contract)
    assert(!renamed.columns.contains("vendor_id"))
    assert(renamed.columns.contains("pickup_datetime"))
  }

  test("le schéma de sortie respecte exactement output_schema (noms, ordre, types)") {
    val withExtra = rawSchema :+ ("colonne_en_trop" -> StringType)
    val result = validateOne(validTrip + ("colonne_en_trop" -> "x"), withExtra)
    val expected = contract.outputSchema.map(c => c.name -> c.dataType)
    assert(result.valid.schema.fields.toSeq.map(f => f.name -> f.dataType) == expected)
    assert(result.rejected.schema.fields.toSeq.map(f => f.name -> f.dataType).init == expected)
    assert(result.rejected.schema.last.name == Validation.RejectReasons)
    assert(result.rejected.schema.last.dataType.isInstanceOf[ArrayType])
    assert(result.rejected.schema.last.dataType.asInstanceOf[ArrayType].elementType == StringType)
  }

  test("une colonne absente de output_schema après préparation fait échouer avec son nom") {
    val error = intercept[IllegalArgumentException](validateOne(validTrip, rawSchema.filterNot(_._1 == "trip_distance")))
    assert(error.getMessage.contains("trip_distance"))
  }

  test("une condition qui vaut null fait échouer la règle") {
    assert(reasons(validateOne(trip("trip_distance" -> null)).rejected) == List(List("distance_positive")))
    val rule = Rule("passagers_positifs", "", "passenger_count > 0")
    val annotated = Validation.applyRules(rawDf(Seq(trip("passenger_count" -> null))), Seq(rule), jan2025)
    assert(reasons(annotated) == List(List("passagers_positifs")))
  }

  test("une valeur non nulle qui ne se convertit pas est rejetée avec type_invalide:<colonne>") {
    val overflow = validateOne(trip("passenger_count" -> 5000000000L))
    assert(reasons(overflow.rejected) == List(List("type_invalide:passenger_count")))
    assert(overflow.valid.isEmpty)

    val textVendor = rawSchema.map { case (n, t) => if (n == "VendorID") n -> StringType else n -> t }
    val notANumber = validateOne(trip("VendorID" -> "abc"), textVendor)
    assert(reasons(notANumber.rejected) == List(List("type_invalide:vendor_id", "vendor_valide")))
  }

  test("une date passe dans le pipeline sans changer d'heure") {
    val expected = LocalDateTime.of(2025, 1, 15, 8, 30)
    val fromNtz = validateOne(trip("tpep_pickup_datetime" -> expected)).valid
    assert(fromNtz.collect().head.getAs[LocalDateTime]("pickup_datetime") == expected)

    // Parquet marqué « UTC » : Spark lit un timestamp avec fuseau, que le cast doit ramener à la même heure.
    val ltzSchema = rawSchema.map { case (n, t) => if (n.startsWith("tpep_")) n -> TimestampType else n -> t }
    val ltzTrip = trip(
      "tpep_pickup_datetime" -> Timestamp.from(Instant.parse("2025-01-15T08:30:00Z")),
      "tpep_dropoff_datetime" -> Timestamp.from(Instant.parse("2025-01-15T08:50:00Z")))
    val fromLtz = validateOne(ltzTrip, ltzSchema).valid.collect().head
    assert(fromLtz.getAs[LocalDateTime]("pickup_datetime") == expected)
    assert(fromLtz.getAs[LocalDateTime]("dropoff_datetime") == expected.plusMinutes(20))
  }

  test("${year} et ${month} sont remplacés, une autre variable est refusée") {
    assert(Validation.resolveCondition("year(d) = ${year} AND month(d) = ${month}", jan2025) == "year(d) = 2025 AND month(d) = 1")
    assert(intercept[IllegalArgumentException](Validation.resolveCondition("x = ${jour}", jan2025)).getMessage.contains("${jour}"))
  }

  test("une condition invalide fait échouer avec le nom de la règle") {
    val df = rawDf(Seq(validTrip))
    Seq("syntaxe" -> "trip_distance >", "colonne" -> "colonne_inconnue > 0", "type" -> "trip_distance + 1").foreach {
      case (name, condition) =>
        val error = intercept[IllegalArgumentException](Validation.applyRules(df, Seq(Rule(name, "", condition)), jan2025))
        assert(error.getMessage.startsWith(s"Règle $name"), error.getMessage)
    }
  }

  test("les colonnes techniques sont ajoutées avec le mois du fichier") {
    val ingestedAt = Instant.parse("2025-02-01T10:00:00Z")
    val valid = Validation.withTechnicalColumns(validateOne(validTrip).valid, "yellow_tripdata_2025-01.parquet", ingestedAt, jan2025)
    assert(valid.columns.takeRight(4).toSeq == Seq("source_file", "ingested_at", "year", "month"))
    val row = valid.collect().head
    assert(row.getAs[String]("source_file") == "yellow_tripdata_2025-01.parquet")
    assert(row.getAs[Timestamp]("ingested_at").toInstant == ingestedAt)
    assert(row.getAs[Int]("year") == 2025 && row.getAs[Int]("month") == 1)
  }

  test("les rejets sont comptés par raison") {
    val rows = Seq(validTrip, trip("VendorID" -> 3), trip("VendorID" -> 3, "trip_distance" -> 0.0))
    val rejected = Validation.validate(rawDf(rows), contract, jan2025).rejected
    assert(Validation.rejectsByRule(rejected) == Map("vendor_valide" -> 2L, "distance_positive" -> 1L))
  }
}
