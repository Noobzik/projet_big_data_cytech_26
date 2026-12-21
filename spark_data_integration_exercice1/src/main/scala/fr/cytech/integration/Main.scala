package fr.cytech.integration

import java.net.URI
import java.net.http.{HttpClient, HttpRequest, HttpResponse}

import org.apache.hadoop.fs.{FileSystem, Path}
import org.apache.spark.sql.SparkSession

/** Exercice 1 : collecte des données NYC Yellow Taxi.
  * Télécharge un ou plusieurs mois de données directement depuis le site
  * NYC TLC vers le Data Lake RustFS (s3a://datalake/nyc_raw/).
  *
  * Usage : sbt "run 2025-01 2025-02"   (par défaut : 2025-01)
  */
object Main {

  val Endpoint: String  = sys.env.getOrElse("RUSTFS_ENDPOINT", "http://localhost:9000")
  val AccessKey: String = sys.env.getOrElse("RUSTFS_ACCESS_KEY", "rustfsadmin")
  val SecretKey: String = sys.env.getOrElse("RUSTFS_SECRET_KEY", "rustfsadmin123")
  val Bucket: String    = "datalake"
  val RawFolder: String = "nyc_raw"
  val BaseUrl: String   = "https://d37ci6vzurychx.cloudfront.net/trip-data"

  /** Nom du fichier parquet pour un mois au format AAAA-MM. */
  def fileName(month: String): String = {
    require(month.matches("""\d{4}-\d{2}"""), s"Mois invalide : $month (format attendu AAAA-MM)")
    s"yellow_tripdata_$month.parquet"
  }

  def sourceUrl(month: String): String = s"$BaseUrl/${fileName(month)}"

  def targetPath(month: String): String = s"s3a://$Bucket/$RawFolder/${fileName(month)}"

  def main(args: Array[String]): Unit = {
    val months = if (args.nonEmpty) args.toSeq else Seq("2025-01")

    val spark = SparkSession.builder()
      .appName("NYC Taxi - Exercice 1 - Collecte")
      .master("local[*]")
      .config("spark.hadoop.fs.s3a.endpoint", Endpoint)
      .config("spark.hadoop.fs.s3a.access.key", AccessKey)
      .config("spark.hadoop.fs.s3a.secret.key", SecretKey)
      .config("spark.hadoop.fs.s3a.path.style.access", "true")
      .config("spark.hadoop.fs.s3a.connection.ssl.enabled", "false")
      .config("spark.hadoop.fs.s3a.impl", "org.apache.hadoop.fs.s3a.S3AFileSystem")
      .config("spark.hadoop.fs.s3a.aws.credentials.provider",
        "org.apache.hadoop.fs.s3a.SimpleAWSCredentialsProvider")
      .config("spark.sql.session.timeZone", "UTC")
      .getOrCreate()
    spark.sparkContext.setLogLevel("WARN")

    val fs = FileSystem.get(new URI(s"s3a://$Bucket/"), spark.sparkContext.hadoopConfiguration)
    val http = HttpClient.newBuilder().followRedirects(HttpClient.Redirect.NORMAL).build()

    try {
      months.foreach { month =>
        val url    = sourceUrl(month)
        val target = new Path(targetPath(month))
        println(s"Téléchargement : $url -> $target")

        val request = HttpRequest.newBuilder(URI.create(url))
          .header("User-Agent", "Mozilla/5.0")
          .GET()
          .build()
        val response = http.send(request, HttpResponse.BodyHandlers.ofInputStream())
        if (response.statusCode() != 200) {
          response.body().close()
          throw new RuntimeException(s"Erreur HTTP ${response.statusCode()} pour $url")
        }

        // Copie vers RustFS sans enregistrer le fichier dans data/raw
        val in  = response.body()
        val out = fs.create(target, true)
        try in.transferTo(out) finally { in.close(); out.close() }

        // Vérification : Spark relit le fichier depuis RustFS
        val rows = spark.read.parquet(target.toString).count()
        println(s"OK : $target ($rows lignes)")
      }
    } finally {
      spark.stop()
    }
  }
}
