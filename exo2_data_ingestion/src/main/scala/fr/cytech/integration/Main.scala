package fr.cytech.integration

import java.net.URI
import java.time.{Instant, YearMonth}

import org.apache.hadoop.fs.{FileSystem, Path}
import org.apache.spark.sql.SparkSession
import org.apache.spark.storage.StorageLevel
import org.slf4j.LoggerFactory

import scala.util.control.NonFatal

/** Ex 2, un seul job Spark à deux branches pour chaque fichier mensuel de nyc_raw/.
  *
  *   - Branche 1, validation selon le contrat de la TLC. Les courses valides vont en Parquet dans RustFS
  *     (nyc_clean/) pour le ML, les rejets avec leur motif dans nyc_rejected/.
  *   - Branche 2, transformations en mémoire vers le modèle en flocon de l'Ex 3, puis chargement dans la table de
  *     faits du Data Warehouse PostgreSQL. Les agrégats du tableau de bord sont recalculés à la fin.
  *
  * Exemples, depuis exo2_data_ingestion/
  * {{{
  * sbt run                          # le mois le plus récent de nyc_raw/
  * sbt "run 2026-10"
  * sbt "run --all"                  # tous les mois de nyc_raw/
  * sbt "run --skip-warehouse 2026-10"   # branche 1 seulement
  * }}}
  */
object Main {

  private val log = LoggerFactory.getLogger("fr.cytech.integration.Main")

  def main(args: Array[String]): Unit = sys.exit(run(args.toIndexedSeq))

  /** Lance le job et renvoie le code de sortie (0 succès, 1 échec d'un mois, 2 erreur d'usage). */
  def run(args: Seq[String]): Int = {
    val parsed = for {
      options <- CliOptions.parse(args, YearMonth.now())
      config <- JobConfig.fromEnv()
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
        log.info(s"Configuration : ${config.describe}")
        val warehouse = if (options.skipWarehouse) None else Some(new WarehouseBranch(config))
        val spark = createSession(config)
        try {
          warehouse.foreach(_.checkConnection())
          val available = monthsInRawZone(spark, config)
          val selected =
            if (options.all) available
            else if (options.months.nonEmpty) options.months
            else available.lastOption.toSeq
          if (selected.isEmpty) {
            log.error(s"Aucun fichier à traiter dans ${config.rawDirUri} : lancer d'abord l'Ex 1")
            1
          } else {
            log.info(s"${selected.size} mois à traiter : ${selected.mkString(", ")}" +
              (if (warehouse.isEmpty) " (branche 1 seulement)" else ""))
            val failures = selected.filterNot(month => processMonth(spark, config, warehouse, month))
            if (failures.size < selected.size) warehouse.foreach(refreshViews)
            val failedList = if (failures.isEmpty) "" else failures.mkString(" (", ", ", ")")
            log.info(s"Bilan : ${selected.size - failures.size} mois traité(s), ${failures.size} en échec$failedList")
            if (failures.isEmpty) 0 else 1
          }
        } catch {
          case NonFatal(e) =>
            log.error(s"Échec du job : ${e.getMessage}", e)
            1
        } finally spark.stop()
    }
  }

  /** Traite un mois. Renvoie faux en cas d'échec (le job passe alors au mois suivant). */
  private def processMonth(
      spark: SparkSession,
      config: JobConfig,
      warehouse: Option[WarehouseBranch],
      month: YearMonth
  ): Boolean =
    try {
      val started = System.nanoTime()
      val startedAt = Instant.now()
      val raw = spark.read.parquet(config.rawUri(month))
      val missing = TripSchema.missingColumns(raw)
      if (missing.nonEmpty) log.info(s"$month : colonnes absentes du fichier, mises à null : ${missing.mkString(", ")}")

      // Le résultat de la validation sert trois fois (bilan et deux branches), on le garde en cache
      val validated = Validation.withRejectionReasons(TripSchema.normalize(raw), month)
        .persist(StorageLevel.MEMORY_AND_DISK)
      try {
        val report = QualityReport.compute(validated, month)
        report.lines.foreach(line => log.info(line))

        // Branche 1, Data Lake
        val written = LakeBranch.write(spark, validated, config, month)
        if (written != report.rowsValid)
          throw new IllegalStateException(s"branche 1 : $written lignes relues au lieu de ${report.rowsValid}")
        log.info(f"$month : branche 1 : $written%,d lignes dans ${config.cleanUri(month)}, " +
          f"${report.rowsRejected}%,d dans ${config.rejectedUri(month)}")

        // Branche 2, Data Warehouse
        warehouse.foreach { branch =>
          val branchStarted = System.nanoTime()
          val loaded = branch.load(spark, validated.filter(Validation.isValid), report, startedAt)
          if (loaded != report.rowsValid)
            throw new IllegalStateException(s"branche 2 : $loaded lignes chargées au lieu de ${report.rowsValid}")
          log.info(f"$month : branche 2 : $loaded%,d lignes chargées dans fact_trip " +
            f"(${(System.nanoTime() - branchStarted) / 1e9}%.1f s)")
        }
        log.info(f"$month : terminé en ${(System.nanoTime() - started) / 1e9}%.1f s")
        true
      } finally validated.unpersist()
    } catch {
      case NonFatal(e) =>
        log.error(s"$month : échec : ${e.getMessage}", e)
        false
    }

  private def refreshViews(warehouse: WarehouseBranch): Unit = {
    val started = System.nanoTime()
    warehouse.refreshDashboardViews()
    log.info(f"Agrégats du tableau de bord recalculés en ${(System.nanoTime() - started) / 1e9}%.1f s")
  }

  /** Mois disponibles dans la zone brute, d'après les noms des fichiers déposés par l'Ex 1. */
  private def monthsInRawZone(spark: SparkSession, config: JobConfig): Seq[YearMonth] = {
    val fs = FileSystem.get(new URI(config.rawDirUri), spark.sparkContext.hadoopConfiguration)
    val dir = new Path(config.rawDirUri)
    if (!fs.exists(dir)) Nil
    else fs.listStatus(dir).toSeq.flatMap(status => JobConfig.monthOfRawFile(status.getPath.getName))
      .sortWith(_.isBefore(_))
  }

  private def createSession(config: JobConfig): SparkSession = {
    val builder = SparkSession
      .builder()
      .appName("exo2-nettoyage-ingestion")
      .master(config.sparkMaster)
      // Heures « murales » de New York, stockées sans fuseau (TIMESTAMP_NTZ). UTC évite tout décalage d'heure d'été.
      .config("spark.sql.session.timeZone", "UTC")
      .config("spark.sql.parquet.compression.codec", "zstd")
    config.s3aOptions
      .foldLeft(builder) { case (b, (key, value)) => b.config(s"spark.hadoop.$key", value) }
      .getOrCreate()
  }
}
