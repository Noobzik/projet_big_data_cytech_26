package fr.cytech.integration

/** Réglages de session communs au job et aux tests. */
object SparkSettings {

  /**
   * UTC : les dates TLC sont des heures locales de New York sans fuseau. Si Spark les lit en timestamp
   * (avec fuseau), le cast vers timestamp_ntz passe par le fuseau de session : en UTC, l'heure ne bouge pas.
   */
  val SessionConf: Map[String, String] = Map(
    "spark.sql.session.timeZone" -> "UTC"
  )
}
