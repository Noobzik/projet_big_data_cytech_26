package fr.cytech.integration

import java.nio.file.{Files, Path, StandardCopyOption}
import java.time.YearMonth

import org.apache.spark.sql.SparkSession
import org.slf4j.LoggerFactory

import scala.util.Using
import scala.util.control.NonFatal

/** Ex 1, collecte des Parquet mensuels des taxis jaunes de New York vers le Data Lake (RustFS).
  *
  * Exemples, depuis exo1_data_retrieval/
  * {{{
  * sbt run                                # dernier mois publié, directement dans RustFS (étape 3)
  * sbt "run --mode local 2026-10"         # data/raw puis RustFS (étapes 1 et 2)
  * sbt "run 2025-11:2026-10"              # une année complète
  * }}}
  */
object Main {

  private val log = LoggerFactory.getLogger("fr.cytech.integration.Main")

  def main(args: Array[String]): Unit = sys.exit(run(args.toIndexedSeq))

  /** Lance la collecte et renvoie le code de sortie (0 succès, 1 échec d'un transfert, 2 erreur d'usage). */
  def run(args: Seq[String]): Int = {
    val current = YearMonth.now()
    val parsed = for {
      options <- CliOptions.parse(args, current)
      config <- AppConfig.fromEnv()
    } yield (options, config)

    parsed match {
      case Left(error) =>
        log.error(error)
        println(CliOptions.Usage)
        2
      case Right((options, _)) if options.help =>
        println(CliOptions.Usage)
        0
      case Right((options, config)) =>
        try collect(options, config, current)
        catch {
          case NonFatal(e) =>
            log.error(s"Échec de la collecte : ${e.getMessage}", e)
            1
        }
    }
  }

  private def collect(options: CliOptions, config: AppConfig, current: YearMonth): Int = {
    log.info(s"Configuration : ${config.describe}")
    val http = HttpSource.default()
    val months =
      if (options.months.nonEmpty) Right(options.months)
      else latestPublished(http, config, current).map(Seq(_))

    months match {
      case Left(error) =>
        log.error(error)
        1
      case Right(selected) =>
        log.info(s"Mode ${options.mode.name}, ${selected.size} mois : ${selected.mkString(", ")}")
        val lake =
          if (options.mode == Mode.Download) None
          else Some(new DataLake(config, streamingUpload = options.mode == Mode.Direct))
        try {
          lake.foreach(l => if (l.ensureBucket()) log.info(s"Bucket « ${config.bucket} » créé"))
          val results = selected.map(month => month -> transfer(month, options, config, http, lake))
          results.foreach {
            case (month, Right(message)) => log.info(s"$month : $message")
            case (month, Left(error)) => log.error(s"$month : $error")
          }
          val succeeded = results.collect { case (month, Right(_)) => month }
          val failed = results.size - succeeded.size
          lake.filter(_ => options.verify && succeeded.nonEmpty).foreach { l =>
            verifyWithSpark(config, succeeded.map(month => l.uri(TaxiFiles.objectKey(config.rawPrefix, month))))
          }
          log.info(s"Bilan : ${succeeded.size} mois réussi(s), $failed en échec")
          if (failed == 0) 0 else 1
        } finally lake.foreach(_.close())
    }
  }

  /** Cherche le dernier mois publié en remontant les mois (requêtes HEAD) jusqu'à trouver un fichier. */
  private def latestPublished(http: HttpSource, config: AppConfig, current: YearMonth): Either[String, YearMonth] =
    Months
      .latestCandidates(current)
      .find(month => http.size(TaxiFiles.sourceUrl(config.sourceBaseUrl, month)).isRight)
      .toRight(s"Aucun fichier publié sur les 6 derniers mois (${config.sourceBaseUrl})")

  /** Transfère un mois selon le mode choisi. Renvoie un message de bilan, ou l'erreur. */
  private def transfer(
      month: YearMonth,
      options: CliOptions,
      config: AppConfig,
      http: HttpSource,
      lake: Option[DataLake]
  ): Either[String, String] =
    try {
      val url = TaxiFiles.sourceUrl(config.sourceBaseUrl, month)
      val key = TaxiFiles.objectKey(config.rawPrefix, month)
      val localFile = config.localRawDir.resolve(TaxiFiles.fileName(month))
      http.size(url).map { expected =>
        (options.mode, lake) match {
          case (Mode.Download, _) =>
            downloadToLocal(http, url, expected, localFile, options.force)
          case (Mode.Local, Some(dataLake)) =>
            val downloaded = downloadToLocal(http, url, expected, localFile, options.force)
            val uploaded = uploadLocalFile(dataLake, localFile, key, expected, options.force)
            s"$downloaded ; $uploaded"
          case (Mode.Direct, Some(dataLake)) =>
            streamToLake(http, dataLake, url, key, expected, options.force)
          case (mode, None) =>
            throw new IllegalStateException(s"Pas de Data Lake pour le mode ${mode.name}")
        }
      }
    } catch {
      case NonFatal(e) => Left(s"${e.getClass.getSimpleName} : ${e.getMessage}")
    }

  /** Étape 1, télécharge le fichier dans data/raw. On écrit un « .part », renommé une fois complet. */
  private def downloadToLocal(http: HttpSource, url: String, expected: Long, target: Path, force: Boolean): String =
    if (!force && Files.exists(target) && Files.size(target) == expected) s"déjà dans $target (${mb(expected)})"
    else {
      Files.createDirectories(target.getParent)
      val partial = target.resolveSibling(s"${target.getFileName}.part")
      val started = System.nanoTime()
      try {
        val copied = Using.resources(http.open(url), Files.newOutputStream(partial)) { (in, out) =>
          Streams.copy(in, out, expected, pct => log.info(s"  ${target.getFileName} : $pct %"))
        }
        if (copied != expected) throw new DataLake.TruncatedTransfer(s"$copied octets reçus sur $expected attendus")
        Files.move(partial, target, StandardCopyOption.REPLACE_EXISTING, StandardCopyOption.ATOMIC_MOVE)
      } finally Files.deleteIfExists(partial)
      s"téléchargé dans $target (${mb(expected)} en ${seconds(started)})"
    }

  /** Étape 2, envoie le fichier de data/raw dans le bucket, sous le préfixe nyc_raw/. */
  private def uploadLocalFile(lake: DataLake, local: Path, key: String, expected: Long, force: Boolean): String =
    if (!force && lake.size(key).contains(expected)) s"déjà dans ${lake.uri(key)}"
    else {
      val started = System.nanoTime()
      lake.upload(local, key)
      val stored = lake.size(key)
      if (!stored.contains(expected))
        throw new DataLake.TruncatedTransfer(s"objet de ${stored.getOrElse(0L)} octets au lieu de $expected")
      s"envoyé dans ${lake.uri(key)} (${seconds(started)})"
    }

  /** Étape 3, le flux HTTP part directement dans le bucket, sans fichier sur le disque. */
  private def streamToLake(
      http: HttpSource,
      lake: DataLake,
      url: String,
      key: String,
      expected: Long,
      force: Boolean
  ): String =
    if (!force && lake.size(key).contains(expected)) s"déjà dans ${lake.uri(key)} (${mb(expected)})"
    else {
      val started = System.nanoTime()
      lake.write(key) { out =>
        Using.resource(http.open(url)) { in =>
          val copied = Streams.copy(in, out, expected, pct => log.info(s"  $key : $pct %"))
          if (copied != expected) throw new DataLake.TruncatedTransfer(s"$copied octets reçus sur $expected attendus")
        }
      }
      s"envoyé directement dans ${lake.uri(key)} (${mb(expected)} en ${seconds(started)}, sans passer par le disque)"
    }

  /** Relit les fichiers du Data Lake avec Spark, comme le fera l'Ex 2, et affiche le nombre de lignes et le schéma. */
  private def verifyWithSpark(config: AppConfig, uris: Seq[String]): Unit = {
    val builder = SparkSession.builder().appName("exo1-verification").master("local[*]")
    val spark = DataLake
      .s3aOptions(config)
      .foldLeft(builder) { case (b, (key, value)) => b.config(s"spark.hadoop.$key", value) }
      .getOrCreate()
    try uris.foreach { uri =>
      val df = spark.read.parquet(uri)
      log.info(s"Vérification Spark : $uri contient ${df.count()} lignes")
      log.info(s"  schéma : ${df.schema.fields.map(f => s"${f.name} ${f.dataType.simpleString}").mkString(", ")}")
    } finally spark.stop()
  }

  private def mb(bytes: Long): String = f"${bytes / 1e6}%.1f Mo"

  private def seconds(startNanos: Long): String = f"${(System.nanoTime() - startNanos) / 1e9}%.1f s"
}
