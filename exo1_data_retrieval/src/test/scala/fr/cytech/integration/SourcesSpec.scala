package fr.cytech.integration

import java.time.YearMonth

import org.scalatest.funsuite.AnyFunSuite

class SourcesSpec extends AnyFunSuite {

  private val jan2025 = YearMonth.of(2025, 1)

  test("le nom de fichier suit la convention TLC") {
    assert(Sources.fileName(jan2025) == "yellow_tripdata_2025-01.parquet")
  }

  test("l'URL pointe vers le CDN de la TLC") {
    assert(Sources.url(jan2025) == "https://d37ci6vzurychx.cloudfront.net/trip-data/yellow_tripdata_2025-01.parquet")
  }

  test("le chemin de destination est sous le préfixe nyc_raw du bucket") {
    assert(Sources.rawPath("datalake", jan2025) == "s3a://datalake/nyc_raw/yellow_tripdata_2025-01.parquet")
  }

  test("un mois valide est accepté") {
    assert(Sources.parseMonth("2024-10") == Right(YearMonth.of(2024, 10)))
  }

  test("un mois mal formé est refusé avec un message clair") {
    Seq("2025-13", "2025-1", "janvier", "") foreach { bad =>
      assert(Sources.parseMonth(bad).isLeft, s"« $bad » aurait dû être refusé")
    }
  }

  test("les arguments de la ligne de commande sont validés") {
    assert(Main.parseArgs(Array("direct", "2025-01")) == Right(("direct", jan2025)))
    assert(Main.parseArgs(Array("telecharger", "2025-01")).isLeft)
    assert(Main.parseArgs(Array("local")).isLeft)
  }

  test("la configuration exige les identifiants S3") {
    assert(Config.fromEnv(Map.empty).isLeft)
    val ok = Config.fromEnv(Map("S3_ENDPOINT" -> "http://localhost:9000", "S3_ACCESS_KEY" -> "a", "S3_SECRET_KEY" -> "b"))
    assert(ok.map(_.bucket) == Right("datalake"))
  }
}
