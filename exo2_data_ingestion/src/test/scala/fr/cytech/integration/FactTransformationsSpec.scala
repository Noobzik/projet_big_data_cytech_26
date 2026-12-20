package fr.cytech.integration

import java.math.BigDecimal
import java.nio.file.{Files, Paths}

import org.apache.spark.sql.Row
import org.scalatest.flatspec.AnyFlatSpec
import org.scalatest.matchers.should.Matchers

import scala.jdk.CollectionConverters._

/** Tests de la branche 2, transformations vers la table de faits et contrôle des clés en mémoire. */
class FactTransformationsSpec extends AnyFlatSpec with Matchers with SparkTestSession {

  import spark.implicits._

  private def factOf(trip: Trip): Row = FactTransformations.toFactRows(Seq(trip).toDF()).head()

  private def amount(text: String): BigDecimal = new BigDecimal(text)

  /** Colonnes de fact_trip dans creation.sql (Ex 3), sauf trip_id que PostgreSQL génère. */
  private def factColumnsInCreationSql: Seq[String] = {
    val lines = Files.readAllLines(Paths.get("../exo3_sql_olap/creation.sql")).asScala.toSeq
    val body = lines.dropWhile(!_.startsWith("CREATE TABLE fact_trip")).drop(1).takeWhile(!_.startsWith(")"))
    val column = """\s+([a-z_]+)\s+(bigint|integer|smallint|boolean|varchar|numeric).*""".r
    body.collect { case column(name, _) => name }.filterNot(_ == "trip_id")
  }

  "toFactRows" should "produire exactement les colonnes de fact_trip de creation.sql (contrat entre Ex 2 et Ex 3)" in {
    val columns = FactTransformations.toFactRows(Seq(Trip()).toDF()).columns.toSeq
    columns should contain theSameElementsAs factColumnsInCreationSql
    columns should contain theSameElementsAs FactTransformations.FactColumns
  }

  it should "calculer les clés de date et de minute, la durée, et arrondir au centime" in {
    val fact = factOf(Trip())
    fact.getAs[Int]("pickup_date_id") shouldBe 20261015
    fact.getAs[Short]("pickup_time_id") shouldBe 480 // 8 h 00
    fact.getAs[Short]("pickup_location_id") shouldBe 161
    fact.getAs[Short]("dropoff_location_id") shouldBe 237
    fact.getAs[Short]("rate_code_id") shouldBe 1
    fact.getAs[Boolean]("store_and_forward") shouldBe false
    fact.getAs[Int]("trip_duration_s") shouldBe 1200 // 20 minutes
    fact.getAs[BigDecimal]("trip_distance") shouldBe amount("3.20")
    fact.getAs[BigDecimal]("fare_amount") shouldBe amount("18.40")
    fact.getAs[BigDecimal]("total_amount") shouldBe amount("27.15")
  }

  it should "charger une course Flex Fare : tarif inconnu en 99, valeurs absentes laissées à null" in {
    val fact = factOf(Trip.flexFare)
    fact.getAs[Short]("rate_code_id") shouldBe FactTransformations.UnknownRateCode
    fact.getAs[Short]("payment_type_id") shouldBe 0
    fact.isNullAt(fact.fieldIndex("store_and_forward")) shouldBe true
    fact.isNullAt(fact.fieldIndex("passenger_count")) shouldBe true
    fact.isNullAt(fact.fieldIndex("congestion_surcharge")) shouldBe true
    fact.getAs[String]("request_source") shouldBe "HV0003"
  }

  it should "transformer store_and_fwd_flag Y en vrai" in {
    factOf(Trip(store_and_fwd_flag = Some("Y"))).getAs[Boolean]("store_and_forward") shouldBe true
  }

  "missingKeys" should "trouver les clés absentes des dimensions (anti-jointure), et rien quand tout existe" in {
    val dimensions = Map(
      "dim_date" -> Seq(20261015).toDF("date_id"),
      "dim_time" -> (0 until 1440).toDF("time_id"),
      "dim_location" -> (1 to 265).toDF("location_id"),
      "dim_vendor" -> Seq(1, 2, 6, 7).toDF("vendor_id"),
      "dim_rate_code" -> Seq(1, 2, 3, 4, 5, 6, 99).toDF("rate_code_id"),
      "dim_payment_type" -> (0 to 6).toDF("payment_type_id")
    )
    val facts = FactTransformations.toFactRows(Seq(Trip(), Trip.flexFare).toDF())
    FactTransformations.missingKeys(facts, dimensions) shouldBe empty

    val withUnknownZone = FactTransformations.toFactRows(Seq(Trip(), Trip(PULocationID = Some(300))).toDF())
    FactTransformations.missingKeys(withUnknownZone, dimensions).map { case (key, values) => key.factColumn -> values } shouldBe
      Seq("pickup_location_id" -> Seq(300L))
  }
}
