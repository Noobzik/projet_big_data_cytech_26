package fr.cytech.retrieval

import java.io.InputStream
import java.net.URI
import java.nio.file.{Files, Path, StandardCopyOption}

/** Downloads NYC yellow taxi trip parquet files from the TLC website. */
object Downloader {

  val BaseUrl = "https://d37ci6vzurychx.cloudfront.net/trip-data"

  /** Builds the file name for a given month, e.g. yellow_tripdata_2024-01.parquet */
  def fileName(year: Int, month: Int): String = {
    require(month >= 1 && month <= 12, s"month must be between 1 and 12, got $month")
    f"yellow_tripdata_$year%04d-$month%02d.parquet"
  }

  /** Full download URL of the parquet file for a given month (baseUrl is only changed by the tests). */
  def url(year: Int, month: Int, baseUrl: String = BaseUrl): String =
    s"$baseUrl/${fileName(year, month)}"

  /** Opens an HTTP stream on the parquet file of the given month. The caller must close it. */
  def openStream(year: Int, month: Int, baseUrl: String = BaseUrl): InputStream =
    URI.create(url(year, month, baseUrl)).toURL.openStream()

  /** Downloads the parquet file of the given month into outputDir and returns its path. */
  def download(year: Int, month: Int, outputDir: Path, baseUrl: String = BaseUrl): Path = {
    Files.createDirectories(outputDir)
    val target = outputDir.resolve(fileName(year, month))
    val in = openStream(year, month, baseUrl)
    try Files.copy(in, target, StandardCopyOption.REPLACE_EXISTING)
    finally in.close()
    target
  }
}
