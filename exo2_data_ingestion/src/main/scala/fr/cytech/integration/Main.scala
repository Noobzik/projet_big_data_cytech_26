package fr.cytech.integration

import java.io.FileNotFoundException
import java.time.{Instant, YearMonth}

import scala.util.Try

import org.apache.hadoop.fs.Path
import org.apache.logging.log4j.{Level, LogManager}
import org.apache.logging.log4j.core.config.Configurator
import org.apache.spark.SparkConf
import org.apache.spark.sql.SparkSession
import org.apache.spark.storage.StorageLevel

/** Comptages d'une ingestion ; rejectsByReason contient une entrée par règle du contrat, même à 0. */
final case class IngestionReport(month: YearMonth, read: Long, valid: Long, rejected: Long, rejectsByReason: Seq[(String, Long)])

/**
 * Exo 2 : un seul job Spark, une seule lecture du mois brut.
 *   - Branche 1 : validation selon le contrat -> nyc_clean/ (lignes valides) et quarantine/ (lignes rejetées)
 *   - Branche 2 : destinations supplémentaires des lignes valides (ValidatedSink), à brancher dans sinks
 *
 * Usage : run <AAAA-MM>, par exemple : run 2025-01
 */
object Main {

  private val Usage = "Usage : run <AAAA-MM>, par exemple : run 2025-01"

  private val log = LogManager.getLogger(getClass)

  def main(args: Array[String]): Unit = {
    val result = for {
      month <- parseArgs(args)
      config <- Config.fromEnv()
      contract <- Contract.load()
      _ <- Try(withSpark(config)(spark => runMonth(spark, month, config, contract))).toEither.left.map { e =>
        log.error("Échec du job", e)
        s"Échec : ${Option(e.getMessage).getOrElse(e.getClass.getName)}"
      }
    } yield ()

    result.left.foreach { error =>
      System.err.println(error)
      sys.exit(1)
    }
  }

  def parseArgs(args: Array[String]): Either[String, YearMonth] = args.toList match {
    case month :: Nil => Lake.parseMonth(month)
    case _ => Left(Usage)
  }

  /** Destinations des lignes valides en plus de nyc_clean. Branche 2 (P1) : ajouter ici le WarehouseWriter. */
  private def sinks(config: Config): Seq[ValidatedSink] = Seq.empty

  private def runMonth(spark: SparkSession, month: YearMonth, config: Config, contract: Contract): Unit = {
    val report = ingest(
      spark, contract, month,
      source = Lake.rawPath(config.bucket, month),
      cleanRoot = Lake.cleanPath(config.bucket),
      quarantineRoot = Lake.quarantinePath(config.bucket),
      sinks = sinks(config)
    )
    logReport(report)
  }

  /**
   * Lit le mois une seule fois, valide, puis écrit chaque sortie depuis le DataFrame annoté persisté
   * (MEMORY_AND_DISK : un mois ne tient pas toujours dans la mémoire locale).
   */
  def ingest(
      spark: SparkSession,
      contract: Contract,
      month: YearMonth,
      source: String,
      cleanRoot: String,
      quarantineRoot: String,
      sinks: Seq[ValidatedSink]
  ): IngestionReport = {
    requireSource(spark, source, month)
    val annotated = Validation
      .withTechnicalColumns(Validation.annotate(spark.read.parquet(source), contract, month), source, Instant.now(), month)
      .persist(StorageLevel.MEMORY_AND_DISK)
    try {
      val result = Validation.split(annotated)
      val read = annotated.count()
      val valid = result.valid.count()
      val byReason = Validation.rejectsByRule(result.rejected)
      val ruleNames = contract.rules.map(_.name)
      val report = IngestionReport(
        month, read, valid, read - valid,
        ruleNames.map(name => name -> byReason.getOrElse(name, 0L)) ++
          byReason.toSeq.filterNot { case (name, _) => ruleNames.contains(name) }.sortBy(_._1)
      )
      LakeWriter.write(result.valid, cleanRoot, month)
      LakeWriter.write(result.rejected, quarantineRoot, month)
      sinks.foreach(_.write(result.valid, month))
      report
    } finally annotated.unpersist()
  }

  private def requireSource(spark: SparkSession, source: String, month: YearMonth): Unit = {
    val path = new Path(source)
    if (!path.getFileSystem(spark.sparkContext.hadoopConfiguration).exists(path))
      throw new FileNotFoundException(
        s"Fichier introuvable : $source. Lancer d'abord l'exo 1 pour ce mois : " +
          s"""cd exo1_data_retrieval && sbt "run direct $month"""")
  }

  private def logReport(r: IngestionReport): Unit = {
    def pct(n: Long): String = if (r.read == 0) "-" else f"${100.0 * n / r.read}%.2f %%"
    log.info(s"Mois ${r.month} : ${r.read} lignes lues, ${r.valid} valides (${pct(r.valid)}), ${r.rejected} rejetées (${pct(r.rejected)})")
    r.rejectsByReason.foreach { case (reason, n) => log.info(s"  rejets $reason : $n (${pct(n)})") }
  }

  /** Session Spark configurée pour RustFS. Le master n'est fixé qu'en l'absence de spark-submit. */
  private def withSpark[A](config: Config)(body: SparkSession => A): A = {
    val conf = new SparkConf()
      .setAppName("exo2_data_ingestion")
      .setIfMissing("spark.master", "local[*]")
      .setAll(SparkSettings.SessionConf)
      .set("spark.hadoop.fs.s3a.endpoint", config.s3Endpoint)
      .set("spark.hadoop.fs.s3a.access.key", config.s3AccessKey)
      .set("spark.hadoop.fs.s3a.secret.key", config.s3SecretKey)
      .set("spark.hadoop.fs.s3a.path.style.access", "true")
      .set("spark.hadoop.fs.s3a.connection.ssl.enabled", "false")
      .set("spark.hadoop.fs.s3a.impl", "org.apache.hadoop.fs.s3a.S3AFileSystem")
      .set("spark.hadoop.fs.s3a.aws.credentials.provider", "org.apache.hadoop.fs.s3a.SimpleAWSCredentialsProvider")
      // Avec spark-hadoop-cloud, Spark active sinon le committer S3A « magic », incompatible avec l'overwrite dynamique.
      .set("spark.hadoop.fs.s3a.committer.name", "file")
      .set("spark.sql.sources.commitProtocolClass", "org.apache.spark.sql.execution.datasources.SQLHadoopMapReduceCommitProtocol")
      .set("spark.sql.parquet.output.committer.class", "org.apache.parquet.hadoop.ParquetOutputCommitter")
    val spark = SparkSession.builder().config(conf).getOrCreate()
    spark.sparkContext.setLogLevel("WARN")
    Configurator.setLevel("fr.cytech.integration", Level.INFO)
    try body(spark)
    finally spark.stop()
  }
}
