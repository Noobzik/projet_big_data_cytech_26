import java.nio.file.Files
import java.sql.{Connection, SQLException}
import java.util.UUID

import org.apache.spark.sql.functions._
import org.apache.spark.storage.StorageLevel
import org.scalatest.funsuite.AnyFunSuite

import scala.io.Source
import scala.util.Using

class EntrepotPostgresIntegrationSpec extends AnyFunSuite with SparkPourTests {
  private def executer(c: Connection, sql: String): Unit =
    Using.resource(c.createStatement())(_.execute(sql))

  private def lire(c: Connection, sql: String): String =
    Using.resource(c.createStatement()) { s =>
      Using.resource(s.executeQuery(sql)) { r => r.next(); r.getString(1) }
    }

  test("Parquet -> Spark -> PostgreSQL : références, relances, historique, retries et rollback") {
    assume(sys.env.contains("TAXI_TEST_JDBC_URL"),
      "Définir TAXI_TEST_JDBC_URL vers une base dédiée dont le nom se termine par _test")
    val config = ConfigurationPostgres(sys.env("TAXI_TEST_JDBC_URL"),
      sys.env.getOrElse("TAXI_TEST_USER", "taxi"), sys.env.getOrElse("TAXI_TEST_PASSWORD", "taxi_local"))

    Using.resource(config.ouvrir()) { c =>
      require(lire(c, "SELECT current_database()").endsWith("_test"), "Utiliser exclusivement une base dédiée suffixée _test")
      for (_ <- 1 to 2; fichier <- Seq("creation.sql", "insertion.sql")) {
        val sql = Using.resource(Source.fromFile(s"../exo3_sql_olap/$fichier", "UTF-8"))(_.mkString)
        executer(c, sql)
      }
      assert(lire(c, "SELECT COUNT(*) FROM taxi.dim_zone") == "266")
      assert(lire(c, "SELECT COUNT(*) FROM taxi.dim_fournisseur") == "4")
      assert(lire(c, "SELECT COUNT(*) FROM taxi.dim_tarif") == "8")
      assert(lire(c, "SELECT COUNT(*) FROM taxi.dim_paiement") == "7")
      // Ne nettoyer que les mois de la fixture, dans la base de test explicitement choisie.
      executer(c, "DELETE FROM taxi.fait_course WHERE mois_source IN ('2026-09-01', '2026-10-01')")
      executer(c, "DELETE FROM taxi.chargement_mensuel WHERE mois_source IN ('2026-09-01', '2026-10-01')")

      val anormale = course.withColumn("RatecodeID", lit(null).cast("double"))
        .withColumn("passenger_count", lit(null).cast("double"))
        .withColumn("PULocationID", lit(null).cast("int"))
        .withColumn("total_amount", lit(-19.95))
        .withColumn("indicateurs_qualite", array(lit("total_negatif"), lit("tarif_absent")))
      val dossier = Files.createTempDirectory("taxi-ingestion-test-")
      val chemin = dossier.resolve("courses.parquet").toString
      try {
        course.unionByName(course).unionByName(anormale).write.parquet(chemin)
        val relu = spark.read.parquet(chemin)
        EntrepotPostgres.charger(relu, "2026-09", 3, config)
        assert(lire(c, "SELECT COUNT(*) FROM taxi.fait_course WHERE mois_source = '2026-09-01'") == "3")
        assert(lire(c, "SELECT COUNT(*) FROM taxi.fait_course WHERE tarif_id = 1 AND mois_source = '2026-09-01'") == "2")
        assert(lire(c, "SELECT COUNT(*) FROM taxi.fait_course WHERE tarif_id = 0 AND zone_depart_id = 0 AND nombre_passagers IS NULL AND montant_total = -19.95 AND indicateurs_qualite @> ARRAY['total_negatif']") == "1")
        assert(lire(c, "SELECT COUNT(*) FROM taxi.dim_jour WHERE jour IN ('2026-09-30', '2026-10-01')") == "2")
        assert(lire(c, "SELECT COUNT(*) FROM taxi.fait_course WHERE depart = TIMESTAMP '2026-09-30 23:59:59.25' AND duree_secondes = 2.5") == "3")

        EntrepotPostgres.charger(relu, "2026-09", 3, config)
        EntrepotPostgres.charger(course, "2026-10", 1, config)
        assert(lire(c, "SELECT COUNT(*) FROM taxi.fait_course WHERE mois_source IN ('2026-09-01', '2026-10-01')") == "4")
        val lotAvantErreur = lire(c, "SELECT lot_id FROM taxi.chargement_mensuel WHERE mois_source = '2026-09-01'")
        val donneesInvalides = course.withColumn("VendorID", lit(99))
          .withColumn("tpep_pickup_datetime", lit("2099-12-01 10:00:00").cast("timestamp_ntz"))
          .withColumn("tpep_dropoff_datetime", lit("2099-12-01 10:10:00").cast("timestamp_ntz"))
        intercept[SQLException] { EntrepotPostgres.charger(donneesInvalides, "2026-09", 1, config) }
        assert(lire(c, "SELECT lot_id FROM taxi.chargement_mensuel WHERE mois_source = '2026-09-01'") == lotAvantErreur)
        assert(lire(c, "SELECT COUNT(*) FROM taxi.fait_course WHERE mois_source = '2026-09-01'") == "3")
        assert(lire(c, "SELECT COUNT(*) FROM taxi.dim_annee WHERE annee = 2099") == "0")
        assert(lire(c, "SELECT COUNT(*) FROM taxi.staging_course") == "0")

        // Simulation du retry d'une partition JDBC déjà validée : mêmes identifiants de lignes.
        val lot = UUID.randomUUID().toString
        val staging = EntrepotPostgres.transformer(relu, "2026-09", lot).persist(StorageLevel.MEMORY_AND_DISK)
        try {
          assert(staging.count() == 3)
          staging.unionByName(staging).write.mode("append").jdbc(config.url, "taxi.staging_course", config.proprietes)
          intercept[IllegalArgumentException] {
            EntrepotPostgres.publierLot(c, lot, "2026-09", 4, chemin)
          }
          assert(lire(c, "SELECT lot_id FROM taxi.chargement_mensuel WHERE mois_source = '2026-09-01'") == lotAvantErreur)
          EntrepotPostgres.publierLot(c, lot, "2026-09", 3, chemin)
          assert(lire(c, "SELECT COUNT(*) FROM taxi.fait_course WHERE mois_source = '2026-09-01'") == "3")
          assert(lire(c, "SELECT COUNT(*) FROM taxi.fait_course WHERE mois_source = '2026-10-01'") == "1")
          assert(lire(c, "SELECT nombre_courses FROM taxi.chargement_mensuel WHERE mois_source = '2026-09-01'") == "3")
        } finally {
          staging.unpersist()
          Using.resource(c.prepareStatement("DELETE FROM taxi.staging_course WHERE lot_id = ?")) { s =>
            s.setString(1, lot)
            s.executeUpdate()
          }
        }
      } finally {
        val fs = new org.apache.hadoop.fs.Path(dossier.toUri).getFileSystem(spark.sparkContext.hadoopConfiguration)
        fs.delete(new org.apache.hadoop.fs.Path(dossier.toUri), true)
      }
    }
  }
}
