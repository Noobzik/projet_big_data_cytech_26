package fr.cytech.retrieval

import java.nio.file.Paths

import org.scalatest.funsuite.AnyFunSuite

class UploaderSpec extends AnyFunSuite {

  test("uploadFile fails on a missing local file before using Spark or RustFS") {
    val missing = Paths.get("does-not-exist.parquet")
    // no Spark session is given: the file must be checked first
    val error = intercept[IllegalArgumentException](
      Uploader.uploadFile(null, missing, S3Config.RawBucket, "unused"))
    assert(error.getMessage.contains("local file not found"))
  }
}
