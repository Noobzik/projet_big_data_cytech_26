package fr.cytech.integration

import org.scalatest.funsuite.AnyFunSuite

class MainSpec extends AnyFunSuite {

  test("fileName construit le nom du parquet TLC") {
    assert(Main.fileName("2025-01") == "yellow_tripdata_2025-01.parquet")
    assert(Main.fileName("2026-10") == "yellow_tripdata_2026-10.parquet")
  }

  test("fileName refuse un mois mal formé") {
    intercept[IllegalArgumentException](Main.fileName("2025-1"))
    intercept[IllegalArgumentException](Main.fileName("janvier"))
    intercept[IllegalArgumentException](Main.fileName("2025/01"))
  }

  test("sourceUrl pointe vers le site TLC") {
    assert(Main.sourceUrl("2025-02") ==
      "https://d37ci6vzurychx.cloudfront.net/trip-data/yellow_tripdata_2025-02.parquet")
  }

  test("targetPath écrit dans nyc_raw du bucket datalake") {
    assert(Main.targetPath("2025-01") ==
      "s3a://datalake/nyc_raw/yellow_tripdata_2025-01.parquet")
  }
}
