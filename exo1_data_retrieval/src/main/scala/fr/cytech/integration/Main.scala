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

sealed abstract class Mode(val name: String)

object Mode {
  case object Local extends Mode("local")
  case object Upload extends Mode("upload")
  case object Direct extends Mode("direct")

  val All: Seq[Mode] = Seq(Local, Upload, Direct)

  def parse(text: String): Either[String, Mode] =
    All.find(_.name == text).toRight(s"Mode inconnu « $text » : attendu ${All.map(_.name).mkString(", ")}")
}

/** Ce que demande la ligne de commande : un mode et les mois à traiter, dans l'ordre. */
final case class Request(mode: Mode, months: Seq[YearMonth])

/** Bilan d'une exécution : un mois en échec n'empêche pas de traiter les suivants. */
final case class Report(succeeded: Seq[YearMonth], failed: Seq[(YearMonth, String)]) {

  def exitCode: Int = if (failed.isEmpty) Main.ExitOk else Main.ExitMonthFailed

  def summary: String = {
    val lines = Seq(s"Bilan : ${succeeded.size} mois réussi(s), ${failed.size} échoué(s)") ++
      Option.when(succeeded.nonEmpty)(s"  réussis : ${succeeded.mkString(", ")}") ++
      failed.map { case (month, reason) => s"  échec $month : $reason" }
    lines.mkString("\n")
  }
}

/**
 * Exo 1 : collecte des fichiers mensuels des taxis jaunes vers le Data Lake RustFS.
 *
 * Usage : run <local|upload|direct> AAAA-MM, ou run <local|upload|direct> --from AAAA-MM --to AAAA-MM
 *   - local  : télécharge le mois dans data/raw (question 1)
 *   - upload : envoie le fichier de data/raw vers s3a://<bucket>/nyc_raw/ (question 2)
 *   - direct : télécharge directement vers RustFS, sans passer par le disque (question 3)
 *
 * Codes de sortie : 0 si tous les mois ont réussi, 1 si au moins un mois a échoué,
 * 2 pour une erreur d'usage ou de configuration (arguments, .env, démarrage de Spark).
 */
object Main {

  val ExitOk = 0
  val ExitMonthFailed = 1
  val ExitUsage = 2

  val Usage: String =
    """Usage : run <local|upload|direct> AAAA-MM
      |        run <local|upload|direct> --from AAAA-MM --to AAAA-MM   (bornes incluses)
      |Exemples : run direct 2025-01 ; run direct --from 2024-10 --to 2025-03""".stripMargin

  def main(args: Array[String]): Unit = {
    val code = execute(args)
    if (code != ExitOk) sys.exit(code)
  }

  /** Lance la demande et renvoie le code de sortie ; les erreurs d'usage et de configuration arrêtent tout avant le premier mois. */
  def execute(args: Array[String], env: Map[String, String] = sys.env): Int = {
    val setup = for {
      request <- parseArgs(args)
      config <- Config.fromEnv(env)
    } yield (request, config)

    setup match {
      case Left(error) =>
        System.err.println(error)
        ExitUsage
      case Right((request, config)) =>
        Try(run(request, config)).fold(
          e => {
            System.err.println(s"Échec au démarrage : ${Option(e.getMessage).getOrElse(e.getClass.getName)}")
            ExitUsage
          },
          report => {
            println(report.summary)
            report.exitCode
          }
        )
    }
  }

  def parseArgs(args: Array[String]): Either[String, Request] = {
    val request = args.toList match {
      case mode :: rest => Mode.parse(mode).flatMap(m => parseMonths(rest).map(Request(m, _)))
      case Nil => Left("Aucun argument")
    }
    request.left.map(error => s"$error\n$Usage")
  }

  private def parseMonths(args: List[String]): Either[String, Seq[YearMonth]] = args match {
    case month :: Nil if !month.startsWith("--") =>
      Sources.parseMonth(month).map(Seq(_))
    case flag1 :: value1 :: flag2 :: value2 :: Nil if Set(flag1, flag2) == Set("--from", "--to") =>
      val values = Map(flag1 -> value1, flag2 -> value2)
      for {
        from <- Sources.parseMonth(values("--from"))
        to <- Sources.parseMonth(values("--to"))
        months <- Sources.monthRange(from, to)
      } yield months
    case _ =>
      Left("Arguments invalides : attendu un mois AAAA-MM, ou --from AAAA-MM --to AAAA-MM")
  }

  /** Traite chaque mois l'un après l'autre ; une erreur sur un mois est signalée tout de suite, puis on passe au suivant. */
  def processAll(months: Seq[YearMonth])(one: YearMonth => Unit): Report = {
    val outcomes = months.map { month =>
      try {
        one(month)
        Right(month)
      } catch {
        case NonFatal(e) =>
          val reason = Option(e.getMessage).getOrElse(e.getClass.getName)
          System.err.println(s"Échec pour $month : $reason")
          Left(month -> reason)
      }
    }
    Report(outcomes.collect { case Right(month) => month }, outcomes.collect { case Left(failure) => failure })
  }

  /** Une seule session Spark pour toute la plage ; le mode local n'en a pas besoin. */
  private def run(request: Request, config: Config): Report = request.mode match {
    case Mode.Local => processAll(request.months)(month => downloadToLocal(month, config))
    case Mode.Upload => withSpark(config)(spark => processAll(request.months)(month => uploadLocal(spark, month, config)))
    case Mode.Direct => withSpark(config)(spark => processAll(request.months)(month => downloadToLake(spark, month, config)))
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
