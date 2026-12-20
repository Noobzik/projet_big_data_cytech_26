import java.time.LocalDateTime
import java.util.UUID

import org.apache.spark.sql.functions._
import org.scalatest.funsuite.AnyFunSuite

class EntrepotPostgresSpec extends AnyFunSuite with SparkPourTests {
  private def lot: String = UUID.randomUUID().toString

  test("le mois source et les dates locales restent distincts, avec une durée précise") {
    val r = EntrepotPostgres.transformer(course, "2026-09", lot).first()
    assert(r.getAs[java.sql.Date]("mois_source").toString == "2026-09-01")
    assert(r.getAs[java.sql.Date]("date_arrivee").toString == "2026-10-01")
    assert(r.getAs[LocalDateTime]("depart") == LocalDateTime.parse("2026-09-30T23:59:59.250"))
    assert(r.getAs[Short]("heure_depart") == 23)
    assert(r.getAs[java.math.BigDecimal]("duree_secondes").toPlainString == "2.500000")
    assert(r.getAs[java.math.BigDecimal]("distance_miles").toPlainString == "1.250000")
  }

  test("NULL, code TLC 99 et zéro passager ne sont pas confondus") {
    val absent = course.withColumn("RatecodeID", lit(null).cast("double"))
      .withColumn("passenger_count", lit(null).cast("double"))
      .withColumn("store_and_fwd_flag", lit(null).cast("string"))
    val r = EntrepotPostgres.transformer(absent, "2026-09", lot).first()
    assert(r.getAs[Short]("tarif_id") == 0)
    assert(r.isNullAt(r.fieldIndex("nombre_passagers")))
    assert(r.isNullAt(r.fieldIndex("transmission")))
    val inconnu = course.withColumn("RatecodeID", lit(99.0)).withColumn("passenger_count", lit(0.0))
    val autre = EntrepotPostgres.transformer(inconnu, "2026-09", lot).first()
    assert(autre.getAs[Short]("tarif_id") == 99)
    assert(autre.getAs[Int]("nombre_passagers") == 0)
  }

  test("les zones absentes ou invalides vont sur le membre 0 ; les codes 264/265 sont conservés") {
    for (code <- Seq(null, -1.0, 266.0, 1.5, Double.NaN, Double.PositiveInfinity)) {
      val entree = course.withColumn("PULocationID", lit(code).cast("double"))
      assert(EntrepotPostgres.transformer(entree, "2026-09", lot).first().getAs[Short]("zone_depart_id") == 0)
    }
    val entree = course.withColumn("PULocationID", lit(264)).withColumn("DOLocationID", lit(265))
    val r = EntrepotPostgres.transformer(entree, "2026-09", lot).first()
    assert(r.getAs[Short]("zone_depart_id") == 264 && r.getAs[Short]("zone_arrivee_id") == 265)
  }

  test("les montants sont arrondis au centime avec leur signe et les indicateurs sont conservés") {
    val entree = course.withColumn("fare_amount", lit(-12.125))
      .withColumn("total_amount", lit(-13.125))
      .withColumn("indicateurs_qualite", array(lit("total_negatif"), lit("tarif_compteur_negatif")))
    val r = EntrepotPostgres.transformer(entree, "2026-09", lot).first()
    assert(r.getAs[java.math.BigDecimal]("montant_compteur").toPlainString == "-12.13")
    assert(r.getAs[java.math.BigDecimal]("montant_total").toPlainString == "-13.13")
    assert(r.getSeq[String](r.fieldIndex("indicateurs_qualite")) == Seq("total_negatif", "tarif_compteur_negatif"))
  }

  test("les colonnes facultatives absentes restent NULL et deux courses identiques restent deux lignes") {
    val entree = course.drop("congestion_surcharge", "Airport_fee", "cbd_congestion_fee", "request_source")
    val transforme = EntrepotPostgres.transformer(entree.unionByName(entree), "2026-09", lot)
    val lignes = transforme.collect()
    assert(lignes.length == 2)
    assert(lignes.map(_.getAs[Long]("ligne_source")).distinct.length == 2)
    for (r <- lignes; nom <- Seq("supplement_congestion", "frais_aeroport", "frais_congestion_cbd", "source_demande")) {
      assert(r.isNullAt(r.fieldIndex(nom)))
    }
  }

  test("la branche 2 exige la validation amont et une configuration JDBC valide") {
    intercept[IllegalArgumentException] {
      EntrepotPostgres.transformer(course.drop("indicateurs_qualite"), "2026-09", lot)
    }
    intercept[IllegalArgumentException] {
      ConfigurationPostgres("jdbc:postgresql://localhost/test", "taxi", "secret", partitions = 0)
    }
    val config = ConfigurationPostgres.depuisEnvironnement(Map("POSTGRES_HOST" -> "postgres", "POSTGRES_PORT" -> "55432"))
    assert(config.url == "jdbc:postgresql://postgres:55432/taxi_dw")
    assert(!config.toString.contains("taxi_local"))
  }
}
