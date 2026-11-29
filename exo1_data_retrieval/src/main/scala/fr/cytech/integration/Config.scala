package fr.cytech.integration

/** Configuration lue dans les variables d'environnement (fichier .env). Aucun identifiant en dur. */
final case class Config(
    s3Endpoint: String,
    s3AccessKey: String,
    s3SecretKey: String,
    bucket: String,
    rawDir: String
)

object Config {

  def fromEnv(env: Map[String, String] = sys.env): Either[String, Config] = {
    def required(name: String): Either[String, String] =
      env.get(name).filter(_.trim.nonEmpty).toRight(s"Variable d'environnement manquante : $name (voir .env.example)")

    for {
      endpoint <- required("S3_ENDPOINT")
      access <- required("S3_ACCESS_KEY")
      secret <- required("S3_SECRET_KEY")
    } yield Config(
      s3Endpoint = endpoint,
      s3AccessKey = access,
      s3SecretKey = secret,
      bucket = env.getOrElse("S3_BUCKET", "datalake"),
      rawDir = env.getOrElse("DATA_RAW_DIR", "../data/raw")
    )
  }
}
