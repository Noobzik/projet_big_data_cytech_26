package fr.cytech.integration

/** Connexion au data warehouse PostgreSQL (exo 3), lue dans le fichier .env. Aucun identifiant en dur. */
final case class WarehouseConfig(host: String, port: Int, database: String, user: String, password: String) {

  /** reWriteBatchedInserts : le driver regroupe les INSERT d'un lot en un seul, nettement plus rapide. */
  def jdbcUrl: String = s"jdbc:postgresql://$host:$port/$database?reWriteBatchedInserts=true"

  /** Sans le mot de passe, pour les messages et les logs. */
  override def toString: String = s"WarehouseConfig($user@$host:$port/$database)"
}

object WarehouseConfig {

  def fromEnv(env: Map[String, String] = sys.env): Either[String, WarehouseConfig] = {
    def required(name: String): Either[String, String] =
      env.get(name).filter(_.trim.nonEmpty).toRight(s"Variable d'environnement manquante : $name (voir .env.example)")

    val portText = env.getOrElse("POSTGRES_PORT", "5432")
    for {
      user <- required("POSTGRES_USER")
      password <- required("POSTGRES_PASSWORD")
      port <- portText.toIntOption.toRight(s"POSTGRES_PORT invalide : « $portText »")
    } yield WarehouseConfig(
      host = env.getOrElse("POSTGRES_HOST", "localhost"),
      port = port,
      database = env.getOrElse("POSTGRES_DB", "nyc_dw"),
      user = user,
      password = password
    )
  }
}
