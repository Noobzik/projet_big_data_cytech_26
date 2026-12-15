package fr.cytech.integration

import java.io.{FileNotFoundException, IOException, InputStream}
import java.net.{HttpURLConnection, URI}
import java.nio.file.{Files, Path => JPath, Paths, StandardCopyOption}
import java.time.{Duration, YearMonth}

import scala.util.Try
import scala.util.control.NonFatal

import org.apache.hadoop.fs.{FileSystem, Path}
import org.apache.hadoop.io.IOUtils
import org.apache.spark.SparkConf
import org.apache.spark.sql.SparkSession

/** Timeouts HTTP : connexion, puis chaque lecture du flux. */
final case class HttpTimeouts(connect: Duration, read: Duration)

object HttpTimeouts {
  val Default: HttpTimeouts = HttpTimeouts(Duration.ofSeconds(30), Duration.ofSeconds(60))
}

/**
 * Exo 1 : collecte des fichiers mensuels des taxis jaunes vers le Data Lake RustFS.
 *
 * Usage : run <local|upload|direct> <AAAA-MM>
 *   - local  : télécharge le mois dans data/raw (question 1)
 *   - upload : envoie le fichier de data/raw vers s3a://<bucket>/nyc_raw/ (question 2)
 *   - direct : télécharge directement vers RustFS, sans passer par le disque (question 3)
 */
object Main {

  private val Usage = "Usage : run <local|upload|direct> <AAAA-MM>, par exemple : run direct 2025-01"

  def main(args: Array[String]): Unit = {
    val result = for {
      parsed <- parseArgs(args)
      config <- Config.fromEnv()
      _ <- Try(run(parsed._1, parsed._2, config)).toEither.left.map(e => s"Échec : ${e.getMessage}")
    } yield ()

    result.left.foreach { error =>
      System.err.println(error)
      sys.exit(1)
    }
  }

  def parseArgs(args: Array[String]): Either[String, (String, YearMonth)] = args.toList match {
    case mode :: month :: Nil if Set("local", "upload", "direct").contains(mode) =>
      Sources.parseMonth(month).map(m => (mode, m))
    case _ => Left(Usage)
  }

  private def run(mode: String, month: YearMonth, config: Config): Unit = mode match {
    case "local" => downloadToLocal(month, config)
    case "upload" => withSpark(config)(spark => uploadLocal(spark, month, config))
    case "direct" => withSpark(config)(spark => downloadToLake(spark, month, config))
  }

  /** Suffixe du fichier temporaire : le fichier du mois n'apparaît sous son vrai nom qu'une fois complet. */
  val PartSuffix = ".part"

  /** Question 1 : téléchargement du parquet du mois dans data/raw, via un fichier .part supprimé en cas d'échec. */
  def downloadToLocal(month: YearMonth, config: Config): JPath = {
    val target = Paths.get(config.rawDir, Sources.fileName(month)).toAbsolutePath.normalize()
    Files.createDirectories(target.getParent)
    val tmp = target.resolveSibling(target.getFileName.toString + PartSuffix)
    try {
      val in = openRemote(Sources.url(month))
      try Files.copy(in, tmp, StandardCopyOption.REPLACE_EXISTING)
      finally in.close()
      Files.move(tmp, target, StandardCopyOption.REPLACE_EXISTING)
    } catch {
      case NonFatal(e) =>
        Try(Files.deleteIfExists(tmp)).failed.foreach(e.addSuppressed)
        throw e
    }
    println(s"Téléchargé : $target (${Files.size(target) / 1024 / 1024} Mo)")
    target
  }

  /** Question 2 : envoi du fichier local vers RustFS. */
  def uploadLocal(spark: SparkSession, month: YearMonth, config: Config): Unit = {
    val local = Paths.get(config.rawDir, Sources.fileName(month)).toAbsolutePath.normalize()
    if (!Files.exists(local))
      throw new FileNotFoundException(s"$local introuvable : lancer d'abord « run local ${month} »")
    val target = new Path(Sources.rawPath(config.bucket, month))
    val fs = target.getFileSystem(spark.sparkContext.hadoopConfiguration)
    fs.copyFromLocalFile(false, true, new Path(local.toUri), target)
    println(s"Envoyé : $local -> $target")
  }

  /** Question 3 : le flux HTTP est écrit directement dans le bucket, sans fichier local. */
  def downloadToLake(spark: SparkSession, month: YearMonth, config: Config): Unit = {
    val target = new Path(Sources.rawPath(config.bucket, month))
    val fs: FileSystem = target.getFileSystem(spark.sparkContext.hadoopConfiguration)
    val size = writeAtomically(fs, target, openRemote(Sources.url(month)))
    println(s"Écrit directement : ${Sources.url(month)} -> $target (${size / 1024 / 1024} Mo)")
  }

  /**
   * Écrit le flux dans <target>.part, puis le renomme en target. Le rename de Hadoop n'écrase pas une
   * destination existante : l'ancien fichier est supprimé juste avant, une fois le .part complet.
   * En cas d'erreur, le .part est supprimé et un fichier existant reste intact. Le flux est toujours fermé.
   */
  def writeAtomically(fs: FileSystem, target: Path, in: InputStream): Long = {
    val tmp = new Path(target.getParent, target.getName + PartSuffix)
    try {
      try IOUtils.copyBytes(in, fs.create(tmp, true), 4 * 1024 * 1024, true)
      finally in.close()
      if (fs.exists(target) && !fs.delete(target, false))
        throw new IOException(s"Impossible de remplacer $target")
      if (!fs.rename(tmp, target))
        throw new IOException(s"Impossible de renommer $tmp en $target")
      fs.getFileStatus(target).getLen
    } catch {
      case NonFatal(e) =>
        Try(fs.delete(tmp, false)).failed.foreach(e.addSuppressed)
        throw e
    }
  }

  /**
   * Ouvre le flux du fichier distant. Le timeout de lecture vaut pour chaque lecture, y compris en plein
   * téléchargement : une connexion bloquée finit en erreur. Un mois non publié renvoie 403 chez la TLC.
   */
  private[integration] def openRemote(url: String, timeouts: HttpTimeouts = HttpTimeouts.Default): InputStream = {
    val connection = URI.create(url).toURL.openConnection().asInstanceOf[HttpURLConnection]
    connection.setConnectTimeout(timeouts.connect.toMillis.toInt)
    connection.setReadTimeout(timeouts.read.toMillis.toInt)
    connection.setInstanceFollowRedirects(true)
    connection.setRequestProperty("User-Agent", "cytech-bigdata-student/1.0")
    val code =
      try connection.getResponseCode
      catch {
        case NonFatal(e) =>
          connection.disconnect()
          throw e
      }
    if (code == HttpURLConnection.HTTP_OK) connection.getInputStream
    else {
      Option(connection.getErrorStream).foreach(_.close())
      connection.disconnect()
      throw new FileNotFoundException(s"$url : ${describeStatus(code)}")
    }
  }

  def describeStatus(code: Int): String = code match {
    case HttpURLConnection.HTTP_FORBIDDEN => "HTTP 403 (mois probablement pas encore publié par la TLC)"
    case other => s"HTTP $other"
  }

  /** Session Spark configurée pour RustFS. Le master n'est fixé qu'en l'absence de spark-submit. */
  private def withSpark[A](config: Config)(body: SparkSession => A): A = {
    val conf = new SparkConf()
      .setAppName("exo1_data_retrieval")
      .setIfMissing("spark.master", "local[*]")
      // préfixe spark.hadoop. : la config est copiée dans hadoopConfiguration, utilisée par FileSystem
      .set("spark.hadoop.fs.s3a.endpoint", config.s3Endpoint)
      .set("spark.hadoop.fs.s3a.access.key", config.s3AccessKey)
      .set("spark.hadoop.fs.s3a.secret.key", config.s3SecretKey)
      .set("spark.hadoop.fs.s3a.path.style.access", "true")
      .set("spark.hadoop.fs.s3a.connection.ssl.enabled", "false")
      .set("spark.hadoop.fs.s3a.impl", "org.apache.hadoop.fs.s3a.S3AFileSystem")
      .set("spark.hadoop.fs.s3a.aws.credentials.provider", "org.apache.hadoop.fs.s3a.SimpleAWSCredentialsProvider")
    val spark = SparkSession.builder().config(conf).getOrCreate()
    spark.sparkContext.setLogLevel("WARN")
    try body(spark)
    finally spark.stop()
  }
}
