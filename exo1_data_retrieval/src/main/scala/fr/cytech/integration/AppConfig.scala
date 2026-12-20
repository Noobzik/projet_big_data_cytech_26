package fr.cytech.integration

import java.nio.file.{Path, Paths}

/** Configuration de l'Ex 1, lue dans les variables d'environnement.
  *
  * Sans variable, on prend les valeurs de la stack locale du `docker-compose.yml`, avec RustFS joint depuis la machine
  * hôte. En production, il suffit de changer l'environnement.
  */
final case class AppConfig(
    sourceBaseUrl: String,
    s3Endpoint: String,
    s3AccessKey: String,
    s3SecretKey: String,
    bucket: String,
    rawPrefix: String,
    localRawDir: Path
) {

  /** Description pour les logs, sans la clé secrète. */
  def describe: String =
    s"source=$sourceBaseUrl, endpoint=$s3Endpoint, bucket=$bucket, préfixe=$rawPrefix, dossier local=$localRawDir"
}

object AppConfig {

  /** Valeurs par défaut, celles de la stack locale (README du template et `docker-compose.yml`). */
  val Defaults: Map[String, String] = Map(
    "NYC_TLC_BASE_URL" -> "https://d37ci6vzurychx.cloudfront.net/trip-data",
    "S3_ENDPOINT" -> "http://localhost:9000",
    "S3_ACCESS_KEY" -> "rustfsadmin",
    "S3_SECRET_KEY" -> "rustfsadmin",
    "S3_BUCKET" -> "nyc-datalake",
    "S3_RAW_PREFIX" -> "nyc_raw",
    // sbt lance le programme depuis exo1_data_retrieval/, donc « ../data/raw » est le data/raw de la racine
    "DATA_RAW_DIR" -> "../data/raw"
  )

  def fromEnv(env: Map[String, String] = sys.env): Either[String, AppConfig] = {
    def value(name: String): String = env.get(name).map(_.trim).filter(_.nonEmpty).getOrElse(Defaults(name))

    val bucket = value("S3_BUCKET")
    if (!isValidBucketName(bucket))
      Left(
        s"Nom de bucket invalide : « $bucket ». Un bucket S3 a de 3 à 63 caractères : minuscules, chiffres, " +
          "points ou tirets, sans « _ » (nyc_raw est donc un préfixe dans le bucket, pas un bucket)."
      )
    else
      Right(
        AppConfig(
          sourceBaseUrl = value("NYC_TLC_BASE_URL").stripSuffix("/"),
          s3Endpoint = value("S3_ENDPOINT"),
          s3AccessKey = value("S3_ACCESS_KEY"),
          s3SecretKey = value("S3_SECRET_KEY"),
          bucket = bucket,
          rawPrefix = value("S3_RAW_PREFIX").stripPrefix("/").stripSuffix("/"),
          localRawDir = Paths.get(value("DATA_RAW_DIR")).toAbsolutePath.normalize()
        )
      )
  }

  /** Règles de nommage des buckets S3, de 3 à 63 caractères parmi minuscules, chiffres, « . » et « - ». */
  def isValidBucketName(name: String): Boolean =
    name.matches("[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]") && !name.contains("..")
}
