import org.scalatest.funsuite.AnyFunSuite

class MainSpec extends AnyFunSuite {

  test("validerMois accepte un mois au format AAAA-MM") {
    assert(Main.validerMois("2026-09") == "2026-09")
    assert(Main.validerMois("2025-12") == "2025-12")
  }

  test("validerMois refuse les formats invalides") {
    for (m <- Seq("2026-13", "2026-00", "2026-9", "26-09", "septembre", "")) {
      assertThrows[IllegalArgumentException](Main.validerMois(m))
    }
  }

  test("nomFichier suit la convention NYC TLC") {
    assert(Main.nomFichier("2026-09") == "yellow_tripdata_2026-09.parquet")
  }

  test("urlSource pointe vers le site NYC") {
    assert(Main.urlSource("2026-09") ==
      "https://d37ci6vzurychx.cloudfront.net/trip-data/yellow_tripdata_2026-09.parquet")
  }

  test("cheminLac range le fichier dans taxi-datalake/nyc_raw") {
    assert(Main.cheminLac("2026-09") == "s3a://taxi-datalake/nyc_raw/yellow_tripdata_2026-09.parquet")
  }
}
