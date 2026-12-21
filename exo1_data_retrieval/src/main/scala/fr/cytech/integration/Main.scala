package fr.cytech.integration

import java.net.URI

import org.apache.hadoop.fs.{FileSystem, Path}
import org.apache.hadoop.io.IOUtils
import org.apache.spark.sql.SparkSession

object Main extends App {

  // Paramètres : année et mois (par défaut janvier 2025)
  val year  = if (args.length > 0) args(0).toInt else 2025
  val month = if (args.length > 1) args(1).toInt else 1
  val fileName = f"yellow_tripdata_$year-$month%02d.parquet"

  val sourceUrl = s"https://d37ci6vzurychx.cloudfront.net/trip-data/$fileName"
  val target    = s"s3a://nyc-raw/$fileName"

  // Configuration S3 : surchargeable par variables d'environnement
  val accessKey = sys.env.getOrElse("S3_ACCESS_KEY", "rustfsadmin")
  val secretKey = sys.env.getOrElse("S3_SECRET_KEY", "rustfsadmin")
  val endpoint  = sys.env.getOrElse("S3_ENDPOINT", "http://localhost:9000/")

  val spark = SparkSession.builder()
    .appName("Exo1-DataRetrieval")
    .master("local[*]")
    .config("spark.hadoop.fs.s3a.access.key", accessKey)
    .config("spark.hadoop.fs.s3a.secret.key", secretKey)
    .config("spark.hadoop.fs.s3a.endpoint", endpoint)
    .config("spark.hadoop.fs.s3a.path.style.access", "true")
    .config("spark.hadoop.fs.s3a.connection.ssl.enable", "false")
    .getOrCreate()

  // Moins de bruit dans la console
  spark.sparkContext.setLogLevel("WARN")

  println(s"Téléchargement de $sourceUrl")
  val fs  = FileSystem.get(new URI(target), spark.sparkContext.hadoopConfiguration)
  val in  = URI.create(sourceUrl).toURL.openStream()
  val out = fs.create(new Path(target))
  IOUtils.copyBytes(in, out, 4096, true) // true : ferme les deux flux
  println(s"Fichier écrit dans $target")

  // Vérification : relecture depuis le Data Lake
  val df = spark.read.parquet(target)
  println(s"Lignes lues : ${df.count()}")
  df.show(5)

  spark.stop()
}
