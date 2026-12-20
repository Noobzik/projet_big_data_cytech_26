package fr.cytech.integration

import java.time.YearMonth

/** Configuration du job de l'Ex 2, lue dans les variables d'environnement.
  *
  * Sans variable, on prend les valeurs de la stack locale du `docker-compose.yml`.
  */
final case class JobConfig(
    sparkMaster: String,
    s3Endpoint: String,
    s3AccessKey: String,
    s3SecretKey: String,
    bucket: String,
    rawPrefix: String,
    cleanPrefix: String,
    rejectedPrefix: String,
    postgresHost: String,
    postgresPort: Int,
    postgresDb: String,
    postgresUser: String,
    postgresPassword: String,
    jdbcWritePartitions: Int
) {

  /** Fichier brut d'un mois, déposé par l'Ex 1. */
  def rawUri(month: YearMonth): String = s"s3a://$bucket/$rawPrefix/yellow_tripdata_$month.parquet"

  def rawDirUri: String = s"s3a://$bucket/$rawPrefix/"

  /** Branche 1, partition du mois dans la zone propre (même découpage que `partitionBy("year", "month")`). */
  def cleanUri(month: YearMonth): String = s"s3a://$bucket/$cleanPrefix/${JobConfig.partition(month)}"

  /** Lignes rejetées du mois, avec le motif du rejet. */
  def rejectedUri(month: YearMonth): String = s"s3a://$bucket/$rejectedPrefix/${JobConfig.partition(month)}"

  /** Branche 2, adresse JDBC du Data Warehouse. reWriteBatchedInserts regroupe les INSERT d'un lot en un seul. */
  def jdbcUrl: String = s"jdbc:postgresql://$postgresHost:$postgresPort/$postgresDb?reWriteBatchedInserts=true"

  /** Réglages S3A pour RustFS (préfixés par « spark.hadoop. » dans la configuration de Spark). */
  def s3aOptions: Map[String, String] = Map(
    "fs.s3a.endpoint" -> s3Endpoint,
    "fs.s3a.endpoint.region" -> "us-east-1", // RustFS ignore la région, mais le SDK AWS en exige une
    "fs.s3a.access.key" -> s3AccessKey,
    "fs.s3a.secret.key" -> s3SecretKey,
    "fs.s3a.aws.credentials.provider" -> "org.apache.hadoop.fs.s3a.SimpleAWSCredentialsProvider",
    "fs.s3a.path.style.access" -> "true",
    "fs.s3a.connection.ssl.enabled" -> s3Endpoint.startsWith("https://").toString
  )

  /** Description pour les logs, sans secret. */
  def describe: String =
    s"master=$sparkMaster, endpoint=$s3Endpoint, bucket=$bucket, brut=$rawPrefix, propre=$cleanPrefix, " +
      s"rejets=$rejectedPrefix, entrepôt=$postgresUser@$postgresHost:$postgresPort/$postgresDb"
}

object JobConfig {

  val Defaults: Map[String, String] = Map(
    "SPARK_MASTER" -> "local[*]",
    "S3_ENDPOINT" -> "http://localhost:9000",
    "S3_ACCESS_KEY" -> "rustfsadmin",
    "S3_SECRET_KEY" -> "rustfsadmin",
    "S3_BUCKET" -> "nyc-datalake",
    "S3_RAW_PREFIX" -> "nyc_raw",
    "S3_CLEAN_PREFIX" -> "nyc_clean",
    "S3_REJECTED_PREFIX" -> "nyc_rejected",
    "POSTGRES_HOST" -> "localhost",
    "POSTGRES_PORT" -> "5432",
    "POSTGRES_DB" -> "nyc_dw",
    "POSTGRES_USER" -> "nyc",
    "POSTGRES_PASSWORD" -> "nyc",
    "JDBC_WRITE_PARTITIONS" -> "8"
  )

  def fromEnv(env: Map[String, String] = sys.env): Either[String, JobConfig] = {
    def value(name: String): String = env.get(name).map(_.trim).filter(_.nonEmpty).getOrElse(Defaults(name))
    def prefix(name: String): String = value(name).stripPrefix("/").stripSuffix("/")
    def positiveInt(name: String): Either[String, Int] =
      value(name).toIntOption.filter(_ > 0).toRight(s"$name doit être un entier positif (reçu « ${value(name)} »)")

    for {
      port <- positiveInt("POSTGRES_PORT")
      writePartitions <- positiveInt("JDBC_WRITE_PARTITIONS")
    } yield JobConfig(
      sparkMaster = value("SPARK_MASTER"),
      s3Endpoint = value("S3_ENDPOINT"),
      s3AccessKey = value("S3_ACCESS_KEY"),
      s3SecretKey = value("S3_SECRET_KEY"),
      bucket = value("S3_BUCKET"),
      rawPrefix = prefix("S3_RAW_PREFIX"),
      cleanPrefix = prefix("S3_CLEAN_PREFIX"),
      rejectedPrefix = prefix("S3_REJECTED_PREFIX"),
      postgresHost = value("POSTGRES_HOST"),
      postgresPort = port,
      postgresDb = value("POSTGRES_DB"),
      postgresUser = value("POSTGRES_USER"),
      postgresPassword = value("POSTGRES_PASSWORD"),
      jdbcWritePartitions = writePartitions
    )
  }

  /** Dossier de partition « à la Hive », par exemple year=2026/month=10. */
  def partition(month: YearMonth): String = s"year=${month.getYear}/month=${month.getMonthValue}"

  /** Mois d'un fichier brut d'après son nom (`yellow_tripdata_2026-10.parquet`). */
  def monthOfRawFile(fileName: String): Option[YearMonth] = {
    val pattern = """yellow_tripdata_(\d{4}-\d{2})\.parquet""".r
    fileName match {
      case pattern(month) => Some(YearMonth.parse(month))
      case _ => None
    }
  }
}
