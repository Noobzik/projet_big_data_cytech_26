package fr.cytech.integration

import java.sql.Timestamp
import java.time.{Instant, LocalDateTime, YearMonth}

import org.apache.spark.sql.DataFrame
import org.apache.spark.sql.types._
import org.scalatest.funsuite.AnyFunSuite

class ValidationSpec extends AnyFunSuite with TestTrips {

  private val contract = Contract.load().fold(e => throw new IllegalStateException(e), identity)
  private val jan2025 = YearMonth.of(2025, 1)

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
    "store_and_fwd_valide" -> Seq("store_and_fwd_flag" -> "X"),
    "mta_tax_tarif" -> Seq("mta_tax" -> 0.8),
    "improvement_surcharge_tarif" -> Seq("improvement_surcharge" -> 0.5),
    "congestion_surcharge_tarif" -> Seq("congestion_surcharge" -> 1.0),
    "airport_fee_tarif" -> Seq("Airport_fee" -> 5.0),
    "cbd_congestion_fee_tarif" -> Seq("cbd_congestion_fee" -> 0.5)
  )

  test("les tarifs officiels anciens et actuels des suppléments sont acceptés, au centime près") {
    val tariffs = Seq(
      trip("mta_tax" -> 0.0, "improvement_surcharge" -> 0.3, "congestion_surcharge" -> 0.75, "Airport_fee" -> 1.25, "cbd_congestion_fee" -> 0.0),
      trip("improvement_surcharge" -> 0.0, "congestion_surcharge" -> 0.0, "Airport_fee" -> 1.75),
      trip("Airport_fee" -> 2.0),
      trip("improvement_surcharge" -> (0.1 + 0.2))
    )
    val result = Validation.validate(rawDf(tariffs), contract, jan2025)
    assert(reasons(result.rejected).isEmpty)
    assert(result.valid.count() == 4)
  }

  test("un supplément négatif n'est compté que par montants_positifs") {
    Seq("mta_tax" -> -0.5, "improvement_surcharge" -> -1.0, "congestion_surcharge" -> -2.5,
      "Airport_fee" -> -1.75, "cbd_congestion_fee" -> -0.75).foreach { negative =>
      assert(reasons(validateOne(trip(negative)).rejected) == List(List("montants_positifs")), negative._1)
    }
  }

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

  test("une course Flex Fare est gardée avec ratecode_id = 99 et ses valeurs inconnues à null") {
    val flex = trip("payment_type" -> 0L, "RatecodeID" -> null, "passenger_count" -> null, "store_and_fwd_flag" -> null,
      "congestion_surcharge" -> null, "Airport_fee" -> null)
    val result = validateOne(flex)
    val row = result.valid.collect().head
    assert(row.getAs[Int]("ratecode_id") == 99)
    Seq("passenger_count", "store_and_fwd_flag", "congestion_surcharge", "airport_fee").foreach { c =>
      assert(row.isNullAt(row.fieldIndex(c)), c)
    }
    assert(result.rejected.isEmpty)
  }

  test("un supplément inconnu (null) est gardé à null, sans rejet") {
    Seq("extra", "mta_tax", "tolls_amount", "improvement_surcharge", "congestion_surcharge", "Airport_fee").foreach { c =>
      val result = validateOne(trip(c -> null))
      assert(result.rejected.isEmpty, c)
      val row = result.valid.collect().head
      assert(row.isNullAt(row.fieldIndex(c.toLowerCase)), c)
    }
  }

  test("un montant obligatoire null est rejeté par montants_positifs") {
    Seq("fare_amount", "tip_amount", "total_amount", "cbd_congestion_fee").foreach { c =>
      assert(reasons(validateOne(trip(c -> null)).rejected) == List(List("montants_positifs")), c)
    }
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

  test("une conversion numérique qui perd de l'information est rejetée avec type_invalide:<colonne>") {
    val doubleCounts = rawSchema.map { case (n, t) => if (n == "passenger_count" || n == "RatecodeID") n -> DoubleType else n -> t }
    val rows = Seq(
      trip("passenger_count" -> 2.0, "RatecodeID" -> 1.0),
      trip("passenger_count" -> 1.5, "RatecodeID" -> 1.0),
      trip("passenger_count" -> 1.0, "RatecodeID" -> 1.7)
    )
    val result = Validation.validate(rawDf(rows, doubleCounts), contract, jan2025)
    val kept = result.valid.collect().toList
    assert(kept.map(r => (r.getAs[Int]("passenger_count"), r.getAs[Int]("ratecode_id"))) == List((2, 1)))
    assert(reasons(result.rejected).toSet == Set(List("type_invalide:passenger_count"), List("type_invalide:ratecode_id")))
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
