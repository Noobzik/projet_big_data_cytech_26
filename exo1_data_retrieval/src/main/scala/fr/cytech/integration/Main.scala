package fr.cytech.integration

import com.amazonaws.ClientConfiguration
import com.amazonaws.auth.{AWSStaticCredentialsProvider, BasicAWSCredentials}
import com.amazonaws.client.builder.AwsClientBuilder.EndpointConfiguration
import com.amazonaws.services.s3.model.AmazonS3Exception
import com.amazonaws.services.s3.{AmazonS3, AmazonS3ClientBuilder}
import org.apache.hadoop.fs.{FSDataOutputStream, FileSystem, Path}
import org.apache.spark.sql.SparkSession

import java.net.URI
import java.net.http.{HttpClient, HttpRequest, HttpResponse}
import java.time.Duration
import scala.collection.mutable.ListBuffer
import scala.util.control.NonFatal

object Main {

  private def createHttpClient(): HttpClient =
    HttpClient.newBuilder()
      .followRedirects(HttpClient.Redirect.NORMAL)
      .connectTimeout(Duration.ofSeconds(15))
      .build()

  private def nonEmptyEnv(name: String): Option[String] =
    sys.env.get(name).map(_.trim).filter(_.nonEmpty)

  /**
   * Vérifie l'existence du bucket dans RustFS et le crée s'il est absent.
   * À appeler avant FileSystem.get("s3a://bucket/"), car S3A ne crée pas les buckets.
   */
  def ensureBucketExists(
                          endpoint: String,
                          accessKey: String,
                          secretKey: String,
                          region: String,
                          bucketName: String
                        ): Unit = {
    val clientConfig = new ClientConfiguration()
      .withConnectionTimeout(5000)
      .withSocketTimeout(10000)
      .withMaxErrorRetry(2)

    val s3Client: AmazonS3 = AmazonS3ClientBuilder.standard()
      .withEndpointConfiguration(new EndpointConfiguration(endpoint, region))
      .withCredentials(
        new AWSStaticCredentialsProvider(new BasicAWSCredentials(accessKey, secretKey))
      )
      .withPathStyleAccessEnabled(true)
      .withClientConfiguration(clientConfig)
      .build()

    try {
      if (!s3Client.doesBucketExistV2(bucketName)) {
        try {
          s3Client.createBucket(bucketName)
          println(s"Bucket créé dans RustFS : $bucketName")
        } catch {
          case e: AmazonS3Exception if e.getErrorCode == "BucketAlreadyOwnedByYou" =>
            println(s"Bucket déjà présent dans RustFS : $bucketName")
        }
      } else {
        println(s"Bucket déjà présent dans RustFS : $bucketName")
      }
    } finally {
      s3Client.shutdown()
    }
  }

  def main(args: Array[String]): Unit = {

    // 1. Paramètres RustFS alignés sur votre docker-compose.yml
    val rustfsEndpoint  = sys.env.getOrElse("RUSTFS_ENDPOINT", "http://localhost:9000")
    val rustfsAccessKey = sys.env.getOrElse("RUSTFS_ACCESS_KEY", "rustfsadmin")
    val rustfsSecretKey = sys.env.getOrElse("RUSTFS_SECRET_KEY", "rustfsadmin")
    val rustfsRegion    = sys.env.getOrElse("RUSTFS_REGION", "us-east-1")
    val bucketName      = sys.env.getOrElse("RUSTFS_BUCKET", "nyc-taxi")
    val skipExisting    = sys.env.getOrElse("SKIP_EXISTING", "false").toBooleanOption.getOrElse(false)

    // 2. Sources NYC TLC (plusieurs mois ou URLs séparés par espaces ou virgules)
    val defaultMonths = Seq("2026-05", "2026-06", "2026-07", "2026-08")
    val baseUrl       = "https://d37ci6vzurychx.cloudfront.net/trip-data"

    val rawInputs: Seq[String] =
      if (args.nonEmpty) {
        args.toSeq.flatMap(_.split(",")).map(_.trim).filter(_.nonEmpty)
      } else {
        nonEmptyEnv("NYC_TLC_URLS")
          .orElse(nonEmptyEnv("NYC_YEAR_MONTHS"))
          .orElse(nonEmptyEnv("NYC_TLC_URL"))
          .orElse(nonEmptyEnv("NYC_YEAR_MONTH"))
          .map(_.split(",").toSeq.map(_.trim).filter(_.nonEmpty))
          .filter(_.nonEmpty)
          .getOrElse(defaultMonths)
      }

    val targets: Seq[(String, String, String)] =
      rawInputs
        .map { entry =>
          val sourceUrl =
            if (entry.startsWith("http")) entry
            else if (entry.endsWith(".parquet")) s"$baseUrl/$entry"
            else s"$baseUrl/yellow_tripdata_$entry.parquet"

          val urlPath  = URI.create(sourceUrl).getPath
          val fileName = urlPath.substring(urlPath.lastIndexOf('/') + 1)
          require(
            fileName.nonEmpty && fileName.endsWith(".parquet"),
            s"URL invalide (un fichier .parquet est attendu) : $sourceUrl"
          )

          (sourceUrl, fileName, s"s3a://$bucketName/nyc_raw/$fileName")
        }
        // Dédoublonne par chemin cible en conservant l'ordre d'entrée
        .foldLeft(Vector.empty[(String, String, String)]) { (acc, item) =>
          if (acc.exists(_._3 == item._3)) acc else acc :+ item
        }

    require(targets.nonEmpty, "Aucune source à télécharger.")

    // 3. Création automatique du bucket RustFS s'il n'existe pas encore
    ensureBucketExists(rustfsEndpoint, rustfsAccessKey, rustfsSecretKey, rustfsRegion, bucketName)

    // 4. Initialisation de la SparkSession (config Windows sans winutils + mémoire bornée)
    val spark = SparkSession.builder()
      .appName("NYC Taxi - Exercice 1 Direct Upload")
      .master("local[2]")
      .config("spark.hadoop.fs.s3a.endpoint", rustfsEndpoint)
      .config("spark.hadoop.fs.s3a.access.key", rustfsAccessKey)
      .config("spark.hadoop.fs.s3a.secret.key", rustfsSecretKey)
      .config("spark.hadoop.fs.s3a.path.style.access", "true")
      .config("spark.hadoop.fs.s3a.connection.ssl.enabled", "false")
      .config("spark.hadoop.fs.s3a.impl", "org.apache.hadoop.fs.s3a.S3AFileSystem")
      .config(
        "spark.hadoop.fs.s3a.aws.credentials.provider",
        "org.apache.hadoop.fs.s3a.SimpleAWSCredentialsProvider"
      )
      .config("spark.hadoop.fs.s3a.connection.timeout", "10000")
      .config("spark.hadoop.fs.s3a.connection.establish.timeout", "5000")
      .config("spark.hadoop.fs.s3a.attempts.maximum", "2")
      .config("spark.hadoop.fs.s3a.retry.limit", "2")
      .config("spark.hadoop.fs.s3a.fast.upload", "true")
      .config("spark.hadoop.fs.s3a.fast.upload.buffer", "array")
      .config("spark.hadoop.fs.s3a.multipart.size", "8388608")
      .config("spark.hadoop.fs.s3a.fast.upload.active.blocks", "1")
      .getOrCreate()

    spark.sparkContext.setLogLevel("WARN")

    val httpClient = createHttpClient()
    // Instance FileSystem partagée avec Spark : ne pas la fermer
    val fs         = FileSystem.get(new URI(s"s3a://$bucketName/"), spark.sparkContext.hadoopConfiguration)

    val succeeded = ListBuffer.empty[String]
    val skipped   = ListBuffer.empty[String]
    val failed    = ListBuffer.empty[String]

    try {
      // 5. Téléchargement direct HTTP -> RustFS (nyc_raw) pour chaque fichier
      targets.foreach { case (sourceUrl, fileName, s3aTargetPath) =>
        val targetPath = new Path(s3aTargetPath)
        try {
          if (skipExisting && fs.exists(targetPath)) {
            println(s"[IGNORÉ] Déjà présent dans RustFS : $s3aTargetPath")
            skipped += fileName
          } else {
            downloadToS3A(sourceUrl, s3aTargetPath, spark, httpClient)
            succeeded += fileName
          }
        } catch {
          case NonFatal(e) =>
            println(s"[ERREUR] $fileName : ${e.getMessage}")
            failed += s"$fileName (${e.getMessage})"
        }
      }

      // 6. Contrôle rapide : lecture individuelle de chaque Parquet présent dans RustFS
      val toVerify = targets.filter { case (_, fileName, _) =>
        succeeded.contains(fileName) || skipped.contains(fileName)
      }

      toVerify.zipWithIndex.foreach { case ((_, fileName, s3aTargetPath), idx) =>
        try {
          val rawDf = spark.read.parquet(s3aTargetPath)
          println(s"Vérification Spark réussie [$fileName] — lignes lues : ${rawDf.count()}")
          // N'affiche le schéma et l'aperçu que sur le premier fichier pour garder la console lisible
          if (idx == 0) {
            rawDf.printSchema()
            rawDf.show(5, truncate = false)
          }
        } catch {
          case NonFatal(e) =>
            println(s"[ERREUR VÉRIFICATION] $fileName : ${e.getMessage}")
            failed += s"$fileName (vérification Spark : ${e.getMessage})"
        }
      }

      println("\n=== Résumé de l'exercice 1 ===")
      println(s"Téléchargés : ${succeeded.size} ${if (succeeded.nonEmpty) succeeded.mkString("(", ", ", ")") else ""}")
      println(s"Ignorés     : ${skipped.size} ${if (skipped.nonEmpty) skipped.mkString("(", ", ", ")") else ""}")
      println(s"Échecs      : ${failed.size} ${if (failed.nonEmpty) failed.mkString("(", ", ", ")") else ""}")

      if (succeeded.isEmpty && skipped.isEmpty && failed.nonEmpty) {
        throw new RuntimeException("Aucun fichier n'a pu être téléchargé.")
      }
    } finally {
      spark.stop()
    }
  }

  /**
   * Télécharge un fichier HTTP en streaming directement vers un chemin s3a://.
   */
  def downloadToS3A(
                     sourceUrl: String,
                     s3aTargetPath: String,
                     spark: SparkSession,
                     httpClient: HttpClient = createHttpClient()
                   ): Unit = {
    println(s"\nTéléchargement depuis : $sourceUrl")
    println(s"Destination RustFS    : $s3aTargetPath")

    val request = HttpRequest.newBuilder()
      .uri(URI.create(sourceUrl))
      .timeout(Duration.ofMinutes(5))
      .header("User-Agent", "Mozilla/5.0")
      .GET()
      .build()

    val response = httpClient.send(request, HttpResponse.BodyHandlers.ofInputStream())

    if (response.statusCode() != 200) {
      response.body().close()
      throw new RuntimeException(
        s"Échec du téléchargement (HTTP ${response.statusCode()}) depuis $sourceUrl"
      )
    }

    val contentLength = response.headers().firstValueAsLong("Content-Length").orElse(-1L)
    val targetPath    = new Path(s3aTargetPath)
    // Récupère toute la config spark.hadoop.fs.s3a.* déjà définie sur la SparkSession
    val fs            = FileSystem.get(targetPath.toUri, spark.sparkContext.hadoopConfiguration)

    val in                      = response.body()
    var out: FSDataOutputStream = null
    var completed               = false

    try {
      // true = écrase le fichier s'il existe déjà dans nyc_raw
      out = fs.create(targetPath, true)
      val buffer     = new Array[Byte](1024 * 1024) // Tampon de 1 Mo
      var bytesRead  = in.read(buffer)
      var totalBytes = 0L
      var lastLogMb  = 0L

      while (bytesRead != -1) {
        out.write(buffer, 0, bytesRead)
        totalBytes += bytesRead

        val currentMb = totalBytes / (1024 * 1024)
        if (currentMb - lastLogMb >= 10) {
          if (contentLength > 0) {
            val totalMb = contentLength / (1024 * 1024)
            println(s"Progression : $currentMb Mo / $totalMb Mo")
          } else {
            println(s"Progression : $currentMb Mo transférés")
          }
          lastLogMb = currentMb
        }

        bytesRead = in.read(buffer)
      }

      completed = true
      println(s"Upload terminé : ${totalBytes / (1024 * 1024)} Mo écrits dans $s3aTargetPath")
    } finally {
      // On ne ferme pas `fs` ici, sinon Spark perdrait l'instance FileSystem partagée
      try {
        in.close()
      } finally {
        if (out != null) {
          if (completed) {
            out.close() // L'envoi S3 final s'effectue lors du close()
          } else {
            try {
              out.close()
            } catch {
              case _: Throwable => ()
            }
            try {
              fs.delete(targetPath, false) // Supprime le fichier incomplet en cas d'erreur
            } catch {
              case _: Throwable => ()
            }
          }
        }
      }
    }
  }
}