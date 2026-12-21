package fr.cytech.integration

import org.apache.hadoop.fs.{FileSystem, Path}
import org.apache.hadoop.io.IOUtils
import org.apache.spark.sql.SparkSession
import software.amazon.awssdk.auth.credentials.{AwsBasicCredentials, StaticCredentialsProvider}
import software.amazon.awssdk.regions.Region
import software.amazon.awssdk.services.s3.S3Client
import software.amazon.awssdk.services.s3.model.{CreateBucketRequest, HeadBucketRequest, NoSuchBucketException}

import java.io.{BufferedInputStream, FileInputStream, InputStream}
import java.net.{HttpURLConnection, URI}
import java.nio.file.{Files, Paths, StandardCopyOption}

/**
 * Exercice 1 : collecte des données NYC Yellow Taxi et dépôt dans le Data Lake (RustFS).
 *
 * Trois modes, qui correspondent aux trois questions du sujet :
 *  - `download` : site NYC TLC -> data/raw (disque local)
 *  - `upload`   : data/raw     -> s3a://<bucket>/nyc_raw/
 *  - `direct`   : site NYC TLC -> s3a://<bucket>/nyc_raw/ en streaming, sans passer par le disque
 *
 * Usage : sbt "run <mode> <yyyy-MM> [<yyyy-MM> ...]"
 * Exemple : sbt "run direct 2025-01 2025-02"
 */
object Main {

  def main(args: Array[String]): Unit = {
    if (args.length < 2) {
      System.err.println("Usage: run <download|upload|direct> <yyyy-MM> [<yyyy-MM> ...]")
      sys.exit(1)
    }
    val mode = args(0).toLowerCase
    val months = args.drop(1).toSeq
    months.foreach(DataRetrieval.validateMonth)

    val conf = AppConfig.fromEnv()

    mode match {
      case "download" =>
        months.foreach(m => DataRetrieval.downloadToLocal(m, conf.rawDir))

      case "upload" | "direct" =>
        val spark = DataRetrieval.buildSpark(conf)
        try {
          DataRetrieval.ensureBucket(conf)
          val fs = FileSystem.get(new URI(s"s3a://${conf.bucket}/"), spark.sparkContext.hadoopConfiguration)
          months.foreach { m =>
            val target = DataRetrieval.s3Path(conf, m)
            if (mode == "upload") DataRetrieval.uploadLocalFile(fs, Paths.get(conf.rawDir, DataRetrieval.fileName(m)).toString, target)
            else DataRetrieval.streamUrlToS3(fs, DataRetrieval.sourceUrl(m), target)
            // Vérification : on relit le fichier depuis le Data Lake avec Spark
            val n = spark.read.parquet(target.toString).count()
            println(s"[OK] $target contient $n courses")
          }
        } finally spark.stop()

      case other =>
        System.err.println(s"Mode inconnu : $other")
        sys.exit(1)
    }
  }
}

/** Paramètres de l'application, surchargeables par variables d'environnement (utile en déploiement). */
case class AppConfig(endpoint: String, accessKey: String, secretKey: String, bucket: String, prefix: String, rawDir: String)

object AppConfig {
  def fromEnv(env: Map[String, String] = sys.env): AppConfig = AppConfig(
    endpoint = env.getOrElse("S3_ENDPOINT", "http://localhost:9000"),
    accessKey = env.getOrElse("S3_ACCESS_KEY", "rustfsadmin"),
    secretKey = env.getOrElse("S3_SECRET_KEY", "rustfsadmin"),
    bucket = env.getOrElse("S3_BUCKET", "datalake"),
    prefix = env.getOrElse("S3_RAW_PREFIX", "nyc_raw"),
    rawDir = env.getOrElse("RAW_DIR", "../data/raw")
  )
}

object DataRetrieval {

  val BaseUrl = "https://d37ci6vzurychx.cloudfront.net/trip-data"
  private val MonthPattern = """^(\d{4})-(0[1-9]|1[0-2])$""".r

  /** Vérifie le format yyyy-MM (les données Yellow Taxi commencent en 2009). */
  def validateMonth(month: String): Unit = month match {
    case MonthPattern(y, _) if y.toInt >= 2009 => ()
    case _ => throw new IllegalArgumentException(s"Mois invalide : '$month' (format attendu yyyy-MM, >= 2009)")
  }

  def fileName(month: String): String = s"yellow_tripdata_$month.parquet"

  def sourceUrl(month: String): String = s"$BaseUrl/${fileName(month)}"

  def s3Path(conf: AppConfig, month: String): Path =
    new Path(s"s3a://${conf.bucket}/${conf.prefix}/${fileName(month)}")

  def buildSpark(conf: AppConfig): SparkSession = {
    val spark = SparkSession.builder()
      .appName("exo1_data_retrieval")
      .master("local[*]")
      .config("spark.hadoop.fs.s3a.access.key", conf.accessKey)
      .config("spark.hadoop.fs.s3a.secret.key", conf.secretKey)
      .config("spark.hadoop.fs.s3a.endpoint", conf.endpoint)
      .config("spark.hadoop.fs.s3a.path.style.access", "true")
      .config("spark.hadoop.fs.s3a.connection.ssl.enabled", "false")
      .config("spark.hadoop.fs.s3a.attempts.maximum", "1")
      .config("spark.hadoop.fs.s3a.connection.establish.timeout", "15000")
      .config("spark.hadoop.fs.s3a.connection.timeout", "60000")
      // Tampon d'upload en mémoire : évite l'écriture sur disque local (et winutils sous Windows)
      .config("spark.hadoop.fs.s3a.fast.upload.buffer", "bytebuffer")
      .getOrCreate()
    spark.sparkContext.setLogLevel("WARN")
    spark
  }

  /** Crée le bucket du Data Lake s'il n'existe pas (Spark/S3A ne sait pas créer de bucket). */
  def ensureBucket(conf: AppConfig): Unit = {
    val s3 = S3Client.builder()
      .endpointOverride(URI.create(conf.endpoint))
      .region(Region.US_EAST_1)
      .forcePathStyle(true)
      .credentialsProvider(StaticCredentialsProvider.create(AwsBasicCredentials.create(conf.accessKey, conf.secretKey)))
      .build()
    try {
      s3.headBucket(HeadBucketRequest.builder().bucket(conf.bucket).build())
    } catch {
      case _: NoSuchBucketException =>
        s3.createBucket(CreateBucketRequest.builder().bucket(conf.bucket).build())
        println(s"[INFO] Bucket '${conf.bucket}' créé")
    } finally s3.close()
  }

  private def openUrl(url: String): InputStream = {
    val cnx = URI.create(url).toURL.openConnection().asInstanceOf[HttpURLConnection]
    cnx.setRequestProperty("User-Agent", "Mozilla/5.0 (cytech-student-project)")
    cnx.setConnectTimeout(15000)
    cnx.setReadTimeout(60000)
    val code = cnx.getResponseCode
    if (code != 200) throw new IllegalStateException(s"Téléchargement impossible ($code) : $url")
    new BufferedInputStream(cnx.getInputStream)
  }

  /** Question 1 : télécharge le parquet du mois dans data/raw. */
  def downloadToLocal(month: String, rawDir: String): java.nio.file.Path = {
    val target = Paths.get(rawDir, fileName(month))
    Files.createDirectories(target.getParent)
    val in = openUrl(sourceUrl(month))
    try Files.copy(in, target, StandardCopyOption.REPLACE_EXISTING) finally in.close()
    println(s"[OK] ${sourceUrl(month)} -> ${target.toAbsolutePath} (${Files.size(target)} octets)")
    target
  }

  /** Question 2 : envoie un fichier local vers RustFS. */
  def uploadLocalFile(fs: FileSystem, localFile: String, target: Path): Unit = {
    if (!Files.exists(Paths.get(localFile)))
      throw new IllegalArgumentException(s"Fichier absent : $localFile (lancer d'abord le mode download)")
    copyStream(new BufferedInputStream(new FileInputStream(localFile)), fs, target)
    println(s"[OK] $localFile -> $target")
  }

  /** Question 3 : télécharge directement dans RustFS (flux HTTP -> flux S3A, rien sur le disque). */
  def streamUrlToS3(fs: FileSystem, url: String, target: Path): Unit = {
    copyStream(openUrl(url), fs, target)
    println(s"[OK] $url -> $target")
  }

  private def copyStream(in: InputStream, fs: FileSystem, target: Path): Unit = {
    val out = fs.create(target, true)
    // copyBytes ferme les deux flux à la fin (close = true)
    IOUtils.copyBytes(in, out, 4 * 1024 * 1024, true)
  }
}
