package fr.cytech.integration

import org.scalatest.funsuite.AnyFunSuite

class Branch2Spec extends AnyFunSuite {

  test("monthBounds couvre tout le mois, y compris février") {
    assert(Branch2.monthBounds("2025-01") == (20250101, 20250131))
    assert(Branch2.monthBounds("2025-02") == (20250201, 20250231))
  }

  test("les chemins raw et clean suivent le nom de fichier TLC") {
    assert(Branch1.rawPath("2025-01") ==
      "s3a://datalake/nyc_raw/yellow_tripdata_2025-01.parquet")
    assert(Branch1.cleanPath("2025-02") ==
      "s3a://datalake/nyc_clean/yellow_tripdata_2025-02.parquet")
  }
}
