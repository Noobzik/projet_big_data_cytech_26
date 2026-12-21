package fr.cytech.integration

import org.scalatest.funsuite.AnyFunSuite

class MainSpec extends AnyFunSuite {

  private val conf = AppConfig.fromEnv(Map.empty)

  test("validateMonth accepte un mois valide") {
    DataRetrieval.validateMonth("2025-01")
  }

  test("validateMonth rejette les formats invalides") {
    Seq("2025-13", "2025-1", "25-01", "2008-12", "abc").foreach { m =>
      assertThrows[IllegalArgumentException](DataRetrieval.validateMonth(m))
    }
  }

  test("sourceUrl pointe vers le CDN NYC TLC") {
    assert(DataRetrieval.sourceUrl("2025-01") ==
      "https://d37ci6vzurychx.cloudfront.net/trip-data/yellow_tripdata_2025-01.parquet")
  }

  test("s3Path range le fichier dans nyc_raw du bucket datalake") {
    assert(DataRetrieval.s3Path(conf, "2025-02").toString ==
      "s3a://datalake/nyc_raw/yellow_tripdata_2025-02.parquet")
  }

  test("AppConfig lit les variables d'environnement") {
    val c = AppConfig.fromEnv(Map("S3_ENDPOINT" -> "http://rustfs:9000", "S3_BUCKET" -> "b"))
    assert(c.endpoint == "http://rustfs:9000")
    assert(c.bucket == "b")
    assert(c.accessKey == "rustfsadmin")
  }
}
