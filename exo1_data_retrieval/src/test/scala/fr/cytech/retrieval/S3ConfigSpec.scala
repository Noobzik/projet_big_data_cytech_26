package fr.cytech.retrieval

import org.scalatest.funsuite.AnyFunSuite

class S3ConfigSpec extends AnyFunSuite {

  // Exercise 2 reads this exact layout: changing it breaks the ingestion
  test("rawObjectKey stores each file by year and month") {
    assert(S3Config.rawObjectKey(2024, 1) ==
      "yellow/year=2024/month=01/yellow_tripdata_2024-01.parquet")
  }

  test("rawObjectKey refuses an invalid month") {
    intercept[IllegalArgumentException](S3Config.rawObjectKey(2024, 13))
  }
}
