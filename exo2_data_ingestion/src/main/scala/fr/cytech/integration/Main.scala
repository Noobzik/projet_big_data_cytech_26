package fr.cytech.integration

import org.apache.spark.sql.{DataFrame, SaveMode, SparkSession}
import org.apache.spark.storage.StorageLevel

import java.sql.DriverManager
import java.time.YearMonth
import java.util.Properties

/**
 * Exercice 2 : nettoyage et ingestion multi-branche (un seul job Spark).
 *
 * {{{
 * s3a://datalake/nyc_raw/yellow_tripdata_<mois>.parquet
 *   -> normalisation + validation du contrat NYC TLC
 *      |-> Branche 1 : parquet nettoyé  -> s3a://datalake/nyc_clean/  (ML / Data Science)
 *      |-> Branche 2 : transformations en mémoire -> PostgreSQL fact_trip (Data Warehouse)
 * }}}
 *
 * Usage : sbt "run <yyyy-MM> [<yyyy-MM> ...]"
 * Le job est idempotent : relancer un mois écrase sa sortie parquet et remplace ses lignes en base.
 */
object Main {

  def main(args: Array[String]): Unit = {
    if (args.isEmpty) {
      System.err.println("Usage: run <yyyy-MM> [<yyyy-MM> ...]")
      sys.exit(1)
    }
    val months = args.toSeq.map(YearMonth.parse)
    val conf = JobConfig.fromEnv()
    val spark = buildSpark(conf)
    try months.foreach(m => processMonth(spark, conf, m))
    finally spark.stop()
  }

  def buildSpark(conf: JobConfig): SparkSession = {
    val spark = SparkSession.builder()
      .appName("exo2_data_ingestion")
      .master(conf.sparkMaster)
      .config("spark.sql.session.timeZone", "UTC")
      .config("spark.hadoop.fs.s3a.access.key", conf.s3AccessKey)
      .config("spark.hadoop.fs.s3a.secret.key", conf.s3SecretKey)
      .config("spark.hadoop.fs.s3a.endpoint", conf.s3Endpoint)
      .config("spark.hadoop.fs.s3a.path.style.access", "true")
      .config("spark.hadoop.fs.s3a.connection.ssl.enabled", "false")
      .config("spark.hadoop.fs.s3a.connection.establish.timeout", "15000")
      .config("spark.hadoop.fs.s3a.connection.timeout", "60000")
      .config("spark.hadoop.fs.s3a.fast.upload.buffer", "bytebuffer")
      .getOrCreate()
    spark.sparkContext.setLogLevel("WARN")
    spark
  }

  def processMonth(spark: SparkSession, conf: JobConfig, month: YearMonth): Unit = {
    val fileName = s"yellow_tripdata_$month.parquet"
    val rawPath = s"s3a://${conf.bucket}/${conf.rawPrefix}/$fileName"
    val cleanPath = s"s3a://${conf.bucket}/${conf.cleanPrefix}/$fileName"

    val raw = spark.read.parquet(rawPath)
    val valid = Transformations.validate(Transformations.normalize(raw), month)
      .persist(StorageLevel.MEMORY_AND_DISK) // réutilisé par les deux branches

    val rawCount = raw.count()
    val validCount = valid.count()
    println(f"[$month] lues : $rawCount%,d | valides : $validCount%,d | rejetées : ${rawCount - validCount}%,d " +
      f"(${100.0 * (rawCount - validCount) / rawCount}%.2f %%)")

    // Branche 1 : parquet nettoyé
    valid.write.mode(SaveMode.Overwrite).parquet(cleanPath)
    println(s"[$month] branche 1 OK -> $cleanPath")

    // Branche 2 : PostgreSQL
    val fact = Transformations.toFactTrip(valid, fileName)
    deleteExistingRows(conf, fileName)
    writeFact(fact, conf)
    println(s"[$month] branche 2 OK -> ${conf.jdbcUrl} (fact_trip)")

    valid.unpersist()
  }

  /** Idempotence : supprime les lignes déjà chargées pour ce fichier source. */
  private def deleteExistingRows(conf: JobConfig, sourceFile: String): Unit = {
    val cnx = DriverManager.getConnection(conf.jdbcUrl, conf.jdbcUser, conf.jdbcPassword)
    try {
      val st = cnx.prepareStatement("DELETE FROM fact_trip WHERE source_file = ?")
      st.setString(1, sourceFile)
      val n = st.executeUpdate()
      if (n > 0) println(s"[INFO] $n lignes existantes supprimées pour $sourceFile")
    } finally cnx.close()
  }

  private def writeFact(fact: DataFrame, conf: JobConfig): Unit = {
    val props = new Properties()
    props.setProperty("user", conf.jdbcUser)
    props.setProperty("password", conf.jdbcPassword)
    props.setProperty("driver", "org.postgresql.Driver")
    fact.repartition(conf.jdbcPartitions)
      .write
      .mode(SaveMode.Append) // la table et ses contraintes sont créées par creation.sql
      .option("batchsize", "10000")
      .jdbc(conf.jdbcUrl, "fact_trip", props)
  }
}

/** Paramètres du job, surchargeables par variables d'environnement pour le déploiement. */
case class JobConfig(
  sparkMaster: String,
  s3Endpoint: String, s3AccessKey: String, s3SecretKey: String,
  bucket: String, rawPrefix: String, cleanPrefix: String,
  jdbcUrl: String, jdbcUser: String, jdbcPassword: String, jdbcPartitions: Int
)

object JobConfig {
  def fromEnv(env: Map[String, String] = sys.env): JobConfig = JobConfig(
    sparkMaster = env.getOrElse("SPARK_MASTER", "local[*]"),
    s3Endpoint = env.getOrElse("S3_ENDPOINT", "http://localhost:9000"),
    s3AccessKey = env.getOrElse("S3_ACCESS_KEY", "rustfsadmin"),
    s3SecretKey = env.getOrElse("S3_SECRET_KEY", "rustfsadmin"),
    bucket = env.getOrElse("S3_BUCKET", "datalake"),
    rawPrefix = env.getOrElse("S3_RAW_PREFIX", "nyc_raw"),
    cleanPrefix = env.getOrElse("S3_CLEAN_PREFIX", "nyc_clean"),
    jdbcUrl = env.getOrElse("JDBC_URL", "jdbc:postgresql://localhost:5433/nyc_dwh?reWriteBatchedInserts=true"),
    jdbcUser = env.getOrElse("JDBC_USER", "dwh"),
    jdbcPassword = env.getOrElse("JDBC_PASSWORD", "dwh"),
    jdbcPartitions = env.getOrElse("JDBC_PARTITIONS", "8").toInt
  )
}
