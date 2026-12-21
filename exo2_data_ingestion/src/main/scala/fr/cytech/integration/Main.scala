package fr.cytech.integration

import org.apache.hadoop.fs.Path
import org.apache.spark.sql.functions._
import org.apache.spark.sql.types.{DecimalType, DoubleType, IntegerType, TimestampType}
import org.apache.spark.sql.{Column, DataFrame, SaveMode, SparkSession}
import org.apache.spark.storage.StorageLevel

import java.time.Year
import java.util.{Properties, TimeZone}

object Main {

  // Règles du contrat de données NYC TLC Yellow Taxi
  val ValidVendorIds: Seq[Int]     = Seq(1, 2, 6, 7)
  val ValidRateCodeIds: Seq[Int]   = Seq(1, 2, 3, 4, 5, 6, 99)
  val ValidPaymentTypes: Seq[Int]  = Seq(0, 1, 2, 3, 4, 5, 6)
  val ValidStoreFlags: Seq[String] = Seq("Y", "N")

  // Bornes anti-aberrations et plage couverte par dim_date (insertion.sql)
  val MinLocationId: Int           = 1
  val MaxLocationId: Int           = 265
  val MinPassengers: Int           = 1
  val MaxPassengers: Int           = 6
  val MaxTripDistanceMiles: Double = 200.0
  val MaxDurationMinutes: Double   = 1440.0
  val MinDimDateKey: Int           = 20090101
  val MaxDimDateKey: Int           = 20271231

  private val FileYearMonthRegex = """^.*(\d{4})-(\d{2})\.parquet$""".r

  private def extractYearMonth(fileName: String): Option[(Int, Int)] =
    fileName match {
      case FileYearMonthRegex(y, m) =>
        val month = m.toInt
        if (month >= 1 && month <= 12) Some((y.toInt, month)) else None
      case _ => None
    }

  def main(args: Array[String]): Unit = {
    // Aligne la JVM sur UTC pour éviter un décalage horaire entre pickup_date_key/time_key et les colonnes TIMESTAMP écrites par JDBC dans PostgreSQL
    TimeZone.setDefault(TimeZone.getTimeZone("UTC"))

    // 1. Paramètres RustFS
    val rustfsEndpoint  = sys.env.getOrElse("RUSTFS_ENDPOINT", "http://localhost:9000")
    val rustfsAccessKey = sys.env.getOrElse("RUSTFS_ACCESS_KEY", "rustfsadmin")
    val rustfsSecretKey = sys.env.getOrElse("RUSTFS_SECRET_KEY", "rustfsadmin")
    val bucketName      = sys.env.getOrElse("RUSTFS_BUCKET", "nyc-taxi")

    // 2. Paramètres PostgreSQL Data Warehouse
    val pgUrl       = sys.env.getOrElse("POSTGRES_URL", "jdbc:postgresql://localhost:5432/nyc_dw")
    val pgUser      = sys.env.getOrElse("POSTGRES_USER", "postgres")
    val pgPassword  = sys.env.getOrElse("POSTGRES_PASSWORD", "postgres")
    val pgTable     = sys.env.getOrElse("POSTGRES_TABLE", "public.fact_trip")
    val pgBatchSize = sys.env.getOrElse("PG_BATCH_SIZE", "10000")

    // Fichiers sources
    val defaultFiles = Seq(
      "yellow_tripdata_2026-05.parquet",
      "yellow_tripdata_2026-06.parquet",
      "yellow_tripdata_2026-07.parquet",
      "yellow_tripdata_2026-08.parquet"
    )

    val inputFiles: Seq[String] = (
      if (args.nonEmpty) {
        args.toSeq.flatMap(_.split(",")).map(_.trim).filter(_.nonEmpty)
      } else {
        sys.env.get("NYC_INPUT_FILES")
          .orElse(sys.env.get("NYC_INPUT_FILE"))
          .map(_.split(",").toSeq.map(_.trim).filter(_.nonEmpty))
          .filter(_.nonEmpty)
          .getOrElse(defaultFiles)
      }
      ).distinct

    require(inputFiles.nonEmpty, "Aucun fichier source sélectionné.")

    val inputPaths: Seq[String] = inputFiles.map(file => s"s3a://$bucketName/nyc_raw/$file")
    val outputPath              = s"s3a://$bucketName/nyc_clean/"

    // 3. Initialisation de la SparkSession
    val spark = SparkSession.builder()
      .appName("NYC Taxi - Exercice 2 Multi-branch Integration")
      .master("local[2]")
      .config("spark.sql.session.timeZone", "UTC")
      .config("spark.sql.shuffle.partitions", "32")
      .config("spark.sql.adaptive.coalescePartitions.enabled", "false")
      .config("spark.sql.sources.partitionOverwriteMode", "dynamic")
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

    try {
      val pgProperties = new Properties()
      pgProperties.put("user", pgUser)
      pgProperties.put("password", pgPassword)
      pgProperties.put("driver", "org.postgresql.Driver")
      pgProperties.put("batchsize", pgBatchSize)
      pgProperties.put("reWriteBatchedInserts", "true")

      println(s"Sources sélectionnées :\n${inputPaths.mkString("  - ", "\n  - ", "")}")

      inputPaths.foreach { inputPath =>
        val fileName = new Path(inputPath).getName
        println(s"\n=== Traitement de $fileName ===")

        // Lecture du Parquet brut depuis RustFS
        val rawDf    = spark.read.parquet(inputPath)
        val rawCount = rawDf.count()

        val baseCleaned = cleanYellowTaxiData(rawDf)

        // Si le nom du fichier contient YYYY-MM, ne conserve que son mois propre afin d'éviter qu'une ligne hors mois n'écrase une autre partition en mode dynamic
        val scopedCleaned = extractYearMonth(fileName) match {
          case Some((y, m)) =>
            baseCleaned.filter(col("pickup_year") === y && col("pickup_month") === m)
          case None =>
            baseCleaned
        }

        // DISK_ONLY libère la heap Java pendant dropDuplicates() tout en gardant un job multi-branche
        val cleanedDf = scopedCleaned.persist(StorageLevel.DISK_ONLY)

        try {
          val cleanedCount  = cleanedDf.count()
          val rejectedCount = rawCount - cleanedCount
          val rejectionRate = if (rawCount > 0) (rejectedCount.toDouble / rawCount) * 100.0 else 0.0

          println(f"[$fileName] Lignes brutes   : $rawCount%,d")
          println(f"[$fileName] Lignes valides  : $cleanedCount%,d")
          println(f"[$fileName] Lignes rejetées : $rejectedCount%,d ($rejectionRate%.2f%%)")

          // BRANCHE 1 : Parquet nettoyé et partitionné dans RustFS
          // coalesce(2) est appliqué APRÈS persist() pour ne pas alourdir les tâches de dédoublonnage
          cleanedDf
            .coalesce(2)
            .write
            .mode(SaveMode.Overwrite)
            .partitionBy("pickup_year", "pickup_month")
            .parquet(outputPath)

          println(s"[$fileName] Branche 1 terminée : écriture dans $outputPath")

          // BRANCHE 2 : Ingestion JDBC vers PostgreSQL
          val dwDf = prepareForDataWarehouse(cleanedDf).coalesce(2)

          println(s"[$fileName] Branche 2 en cours : insertion par lots de $pgBatchSize dans $pgTable ...")
          dwDf.write
            .mode(SaveMode.Append) // Préserve les clés primaires/étrangères
            .jdbc(pgUrl, pgTable, pgProperties)

          println(s"[$fileName] Branche 2 terminée : ingestion réussie dans $pgTable")
        } finally {
          cleanedDf.unpersist(blocking = true)
        }
      }
    } finally {
      spark.stop()
    }
  }

  /**
   * Retourne la colonne castée en Double (null -> 0.0), ou 0.0 si absente du fichier mensuel.
   */
  private def optionalDoubleColumn(df: DataFrame, colName: String): Column =
    if (df.columns.contains(colName)) coalesce(col(colName).cast(DoubleType), lit(0.0))
    else lit(0.0)

  /**
   * Normalise, enrichit et filtre les courses Yellow Taxi selon le contrat NYC TLC.
   */
  def cleanYellowTaxiData(rawDf: DataFrame, maxValidYear: Int = Year.now().getValue): DataFrame = {
    val lowered = rawDf.select(
      rawDf.columns.map(c => col(s"`$c`").as(c.toLowerCase.trim)): _*
    )

    val standardized = lowered.select(
      col("vendorid").cast(IntegerType).as("vendor_id"),
      col("tpep_pickup_datetime").cast(TimestampType).as("tpep_pickup_datetime"),
      col("tpep_dropoff_datetime").cast(TimestampType).as("tpep_dropoff_datetime"),
      col("passenger_count").cast(IntegerType).as("passenger_count"),
      col("trip_distance").cast(DoubleType).as("trip_distance"),
      col("ratecodeid").cast(IntegerType).as("ratecode_id"),
      upper(trim(col("store_and_fwd_flag"))).as("store_and_fwd_flag"),
      col("pulocationid").cast(IntegerType).as("pu_location_id"),
      col("dolocationid").cast(IntegerType).as("do_location_id"),
      col("payment_type").cast(IntegerType).as("payment_type"),
      col("fare_amount").cast(DoubleType).as("fare_amount"),
      col("extra").cast(DoubleType).as("extra"),
      col("mta_tax").cast(DoubleType).as("mta_tax"),
      col("tip_amount").cast(DoubleType).as("tip_amount"),
      col("tolls_amount").cast(DoubleType).as("tolls_amount"),
      col("improvement_surcharge").cast(DoubleType).as("improvement_surcharge"),
      optionalDoubleColumn(lowered, "congestion_surcharge").as("congestion_surcharge"),
      optionalDoubleColumn(lowered, "airport_fee").as("airport_fee"),
      optionalDoubleColumn(lowered, "cbd_congestion_fee").as("cbd_congestion_fee"),
      col("total_amount").cast(DoubleType).as("total_amount")
    )

    val enriched = standardized
      .withColumn(
        "trip_duration_minutes",
        round(
          (unix_timestamp(col("tpep_dropoff_datetime")) - unix_timestamp(col("tpep_pickup_datetime"))) / 60.0,
          2
        )
      )
      .withColumn("pickup_year", year(col("tpep_pickup_datetime")))
      .withColumn("pickup_month", month(col("tpep_pickup_datetime")))

    enriched
      .filter(
        col("vendor_id").isin(ValidVendorIds: _*) &&
          col("tpep_pickup_datetime").isNotNull &&
          col("tpep_dropoff_datetime").isNotNull &&
          col("tpep_dropoff_datetime") > col("tpep_pickup_datetime") &&
          col("pickup_year").between(2009, maxValidYear) &&
          col("trip_duration_minutes") > 0.0 &&
          col("trip_duration_minutes") <= MaxDurationMinutes &&
          col("passenger_count").between(MinPassengers, MaxPassengers) &&
          col("trip_distance") > 0.0 &&
          col("trip_distance") <= MaxTripDistanceMiles &&
          col("ratecode_id").isin(ValidRateCodeIds: _*) &&
          col("store_and_fwd_flag").isin(ValidStoreFlags: _*) &&
          col("pu_location_id").between(MinLocationId, MaxLocationId) &&
          col("do_location_id").between(MinLocationId, MaxLocationId) &&
          col("payment_type").isin(ValidPaymentTypes: _*) &&
          col("fare_amount") > 0.0 &&
          col("extra") >= 0.0 &&
          col("mta_tax") >= 0.0 &&
          col("tip_amount") >= 0.0 &&
          col("tolls_amount") >= 0.0 &&
          col("improvement_surcharge") >= 0.0 &&
          col("congestion_surcharge") >= 0.0 &&
          col("airport_fee") >= 0.0 &&
          col("cbd_congestion_fee") >= 0.0 &&
          col("total_amount") > 0.0
      )
      .dropDuplicates()
  }

  /**
   * Aligne le DataFrame nettoyé sur le schéma exact de public.fact_trip.
   * Calcule les clés étrangères de date/heure, arrondit les mesures en Decimal(10, 2) et exclut
   * tout enregistrement qui violerait une contrainte CHECK ou de plage dim_date côté PostgreSQL.
   */
  def prepareForDataWarehouse(
                               cleanedDf: DataFrame,
                               minDimDateKey: Int = MinDimDateKey,
                               maxDimDateKey: Int = MaxDimDateKey
                             ): DataFrame = {
    val decimalType = DecimalType(10, 2)

    val formatted = cleanedDf.select(
      col("vendor_id"),
      col("ratecode_id"),
      col("payment_type").as("payment_type_id"),
      col("store_and_fwd_flag"),
      col("pu_location_id"),
      col("do_location_id"),
      date_format(col("tpep_pickup_datetime"), "yyyyMMdd").cast(IntegerType).as("pickup_date_key"),
      date_format(col("tpep_dropoff_datetime"), "yyyyMMdd").cast(IntegerType).as("dropoff_date_key"),
      (hour(col("tpep_pickup_datetime")) * 100 + minute(col("tpep_pickup_datetime")))
        .cast(IntegerType).as("pickup_time_key"),
      (hour(col("tpep_dropoff_datetime")) * 100 + minute(col("tpep_dropoff_datetime")))
        .cast(IntegerType).as("dropoff_time_key"),
      col("tpep_pickup_datetime"),
      col("tpep_dropoff_datetime"),
      col("passenger_count"),
      round(col("trip_distance"), 2).cast(decimalType).as("trip_distance"),
      round(col("trip_duration_minutes"), 2).cast(decimalType).as("trip_duration_minutes"),
      round(col("fare_amount"), 2).cast(decimalType).as("fare_amount"),
      round(col("extra"), 2).cast(decimalType).as("extra"),
      round(col("mta_tax"), 2).cast(decimalType).as("mta_tax"),
      round(col("tip_amount"), 2).cast(decimalType).as("tip_amount"),
      round(col("tolls_amount"), 2).cast(decimalType).as("tolls_amount"),
      round(col("improvement_surcharge"), 2).cast(decimalType).as("improvement_surcharge"),
      round(col("congestion_surcharge"), 2).cast(decimalType).as("congestion_surcharge"),
      round(col("airport_fee"), 2).cast(decimalType).as("airport_fee"),
      round(col("cbd_congestion_fee"), 2).cast(decimalType).as("cbd_congestion_fee"),
      round(col("total_amount"), 2).cast(decimalType).as("total_amount")
    )

    formatted.filter(
      col("pickup_date_key").between(minDimDateKey, maxDimDateKey) &&
        col("dropoff_date_key").between(minDimDateKey, maxDimDateKey) &&
        col("trip_distance").isNotNull && col("trip_distance") > 0 &&
        col("trip_duration_minutes").isNotNull && col("trip_duration_minutes") > 0 &&
        col("fare_amount").isNotNull && col("fare_amount") > 0 &&
        col("total_amount").isNotNull && col("total_amount") > 0 &&
        col("extra").isNotNull && col("extra") >= 0 &&
        col("mta_tax").isNotNull && col("mta_tax") >= 0 &&
        col("tip_amount").isNotNull && col("tip_amount") >= 0 &&
        col("tolls_amount").isNotNull && col("tolls_amount") >= 0 &&
        col("improvement_surcharge").isNotNull && col("improvement_surcharge") >= 0 &&
        col("congestion_surcharge").isNotNull && col("congestion_surcharge") >= 0 &&
        col("airport_fee").isNotNull && col("airport_fee") >= 0 &&
        col("cbd_congestion_fee").isNotNull && col("cbd_congestion_fee") >= 0
    )
  }
}