package fr.cytech.retrieval

import java.nio.file.Paths

/**
 * Entry point of exercise 1.
 *
 * Usage: sbt "run <year> <month> [outputDir]"
 * Example: sbt "run 2024 1" downloads yellow_tripdata_2024-01.parquet into ../data/raw
 */
object Main {
  def main(args: Array[String]): Unit = {
    val year      = if (args.length > 0) args(0).toInt else 2024
    val month     = if (args.length > 1) args(1).toInt else 1
    val outputDir = Paths.get(if (args.length > 2) args(2) else "../data/raw")

    println(s"Downloading ${Downloader.url(year, month)} ...")
    val path = Downloader.download(year, month, outputDir)
    println(s"Downloaded: ${path.toAbsolutePath.normalize()} (${java.nio.file.Files.size(path) / (1024 * 1024)} MB)")
  }
}
