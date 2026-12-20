package fr.cytech.integration

import java.time.YearMonth

import org.scalatest.flatspec.AnyFlatSpec
import org.scalatest.matchers.should.Matchers

/** Tests de la configuration et de la ligne de commande du job (sans Spark). */
class MainSpec extends AnyFlatSpec with Matchers {

  private val current = YearMonth.of(2026, 12)

  private def ym(text: String): YearMonth = YearMonth.parse(text)

  private def config(env: (String, String)*): JobConfig = JobConfig.fromEnv(env.toMap).toOption.get

  "JobConfig" should "prendre les valeurs de la stack locale quand rien n'est défini" in {
    val defaults = config()
    defaults.sparkMaster shouldBe "local[*]"
    defaults.s3Endpoint shouldBe "http://localhost:9000"
    defaults.bucket shouldBe "nyc-datalake"
    defaults.jdbcUrl shouldBe "jdbc:postgresql://localhost:5432/nyc_dw?reWriteBatchedInserts=true"
    defaults.jdbcWritePartitions shouldBe 8
  }

  it should "construire les adresses des trois zones du Data Lake" in {
    val custom = config("S3_CLEAN_PREFIX" -> "/propre/")
    custom.rawUri(ym("2026-10")) shouldBe "s3a://nyc-datalake/nyc_raw/yellow_tripdata_2026-10.parquet"
    custom.cleanUri(ym("2026-01")) shouldBe "s3a://nyc-datalake/propre/year=2026/month=1"
    custom.rejectedUri(ym("2025-11")) shouldBe "s3a://nyc-datalake/nyc_rejected/year=2025/month=11"
  }

  it should "lire l'adresse du Data Warehouse dans l'environnement" in {
    config("POSTGRES_HOST" -> "postgres", "POSTGRES_PORT" -> "5433", "POSTGRES_DB" -> "dw").jdbcUrl shouldBe
      "jdbc:postgresql://postgres:5433/dw?reWriteBatchedInserts=true"
  }

  it should "refuser un port ou un parallélisme qui n'est pas un entier positif" in {
    JobConfig.fromEnv(Map("POSTGRES_PORT" -> "cinq")).isLeft shouldBe true
    JobConfig.fromEnv(Map("JDBC_WRITE_PARTITIONS" -> "0")).isLeft shouldBe true
  }

  it should "ne jamais afficher de secret dans les logs" in {
    val described = config("S3_SECRET_KEY" -> "tres-secret", "POSTGRES_PASSWORD" -> "mot-de-passe").describe
    described should not include "tres-secret"
    described should not include "mot-de-passe"
  }

  it should "retrouver le mois d'un fichier brut d'après son nom" in {
    JobConfig.monthOfRawFile("yellow_tripdata_2026-10.parquet") shouldBe Some(ym("2026-10"))
    JobConfig.monthOfRawFile("green_tripdata_2026-10.parquet") shouldBe None
    JobConfig.monthOfRawFile("yellow_tripdata_2026-10.parquet.part") shouldBe None
  }

  "CliOptions.parse" should "traiter par défaut le mois le plus récent, avec les deux branches" in {
    CliOptions.parse(Nil, current) shouldBe Right(CliOptions())
    CliOptions().skipWarehouse shouldBe false
  }

  it should "lire des mois et des plages, triés et sans doublon" in {
    CliOptions.parse(Seq("2026-10", "2026-08:2026-10"), current) shouldBe
      Right(CliOptions(months = Seq(ym("2026-08"), ym("2026-09"), ym("2026-10"))))
  }

  it should "lire --all et --skip-warehouse, mais refuser --all avec une liste de mois" in {
    CliOptions.parse(Seq("--all", "--skip-warehouse"), current) shouldBe
      Right(CliOptions(all = true, skipWarehouse = true))
    CliOptions.parse(Seq("--all", "2026-10"), current).isLeft shouldBe true
  }

  it should "refuser une option inconnue ou un mois invalide" in {
    CliOptions.parse(Seq("--vite"), current).isLeft shouldBe true
    CliOptions.parse(Seq("2026-13"), current).isLeft shouldBe true
  }
}
