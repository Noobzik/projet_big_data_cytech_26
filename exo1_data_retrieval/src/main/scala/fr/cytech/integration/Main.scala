package fr.cytech.integration

import java.net.URI
import java.nio.file.{Files, Path, Paths, StandardCopyOption}
import scala.util.Using

import org.apache.spark.sql.SparkSession
import org.apache.hadoop.fs.{Path => HPath}

import org.apache.hadoop.io.IOUtils

object Main {



  def buildUrl(year : Int, month : Int):String = {
     f"https://d37ci6vzurychx.cloudfront.net/trip-data/yellow_tripdata_$year-$month%02d.parquet"
  }

  def buildFileName(year : Int, month : Int) : String = {
    f"yellow_tripdata_$year-$month%02d.parquet"
  }

  def downloadToLocal(url : String, destination : Path) : Unit = {
    if (!Files.exists(destination)) Files.createDirectories(destination.getParent)
    Using(new URI(url).toURL.openStream()) { in =>
      Files.copy(in, destination, StandardCopyOption.REPLACE_EXISTING)
    }.get
  }

  def createSparkSession(): SparkSession = {
    SparkSession.builder()
      .appName("Exo1-DataRetrieval")
      .master("local[*]")
      .config("spark.hadoop.fs.s3a.access.key", "rustfsadmin")
      .config("spark.hadoop.fs.s3a.secret.key", "rustfsadmin")
      .config("spark.hadoop.fs.s3a.endpoint", "http://localhost:9000")
      .config("spark.hadoop.fs.s3a.path.style.access", "true")
      .config("spark.hadoop.fs.s3a.connection.ssl.enabled", "false")
      .getOrCreate()
  }

  def uploadToDatalake(spark: SparkSession, local: Path, s3Dest: String): Unit = {
    val dest = new HPath(s3Dest)
    val fs = dest.getFileSystem(spark.sparkContext.hadoopConfiguration)
    fs.copyFromLocalFile(new HPath(local.toAbsolutePath.toUri), dest)
  }

  def downloadToDatalake(spark: SparkSession, url: String, s3Dest: String): Unit = {
    val dest = new HPath(s3Dest)
    val fs   = dest.getFileSystem(spark.sparkContext.hadoopConfiguration)
    val in   = new URI(url).toURL.openStream()
    val out  = fs.create(dest, true)
    IOUtils.copyBytes(in, out, 4096, true)
  }

  def main(args: Array[String]): Unit = {
    val year  = if (args.length >= 1) args(0).toInt else 2025
    val month = if (args.length >= 2) args(1).toInt else 1
    val mode  = if (args.length >= 3) args(2) else "direct"

    val fileName = buildFileName(year, month)
    val url      = buildUrl(year, month)
    val s3Dest   = s"s3a://nyc-taxi/nyc_raw/$fileName"

    val spark = createSparkSession()
    spark.sparkContext.setLogLevel("WARN")

    try {
      mode match {
        case "local" =>
          val destination = Paths.get("data", "raw", fileName)
          downloadToLocal(url, destination)
          uploadToDatalake(spark, destination, s3Dest)
        case "direct" =>
          downloadToDatalake(spark, url, s3Dest)
        case other =>
          throw new IllegalArgumentException(s"Mode inconnu : $other (attendu : local ou direct)")
      }
      println(s"Fichier disponible dans le datalake : $s3Dest")
    } finally {
      spark.stop()
    }
  }

}
