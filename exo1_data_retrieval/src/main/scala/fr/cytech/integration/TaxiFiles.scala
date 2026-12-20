package fr.cytech.integration

import java.time.YearMonth

/** Noms et adresses d'un fichier mensuel des taxis jaunes, sur le site de la TLC et dans le Data Lake. */
object TaxiFiles {

  /** Nom du fichier publié par la TLC, par exemple `yellow_tripdata_2026-10.parquet`. */
  def fileName(month: YearMonth): String = s"yellow_tripdata_$month.parquet"

  /** Adresse de téléchargement sur le site de la TLC. */
  def sourceUrl(baseUrl: String, month: YearMonth): String = s"${baseUrl.stripSuffix("/")}/${fileName(month)}"

  /** Clé de l'objet dans le bucket. S3 n'a pas de vrais dossiers, « nyc_raw/ » n'est qu'un préfixe de la clé. */
  def objectKey(prefix: String, month: YearMonth): String = {
    val cleanPrefix = prefix.stripPrefix("/").stripSuffix("/")
    if (cleanPrefix.isEmpty) fileName(month) else s"$cleanPrefix/${fileName(month)}"
  }

  /** Adresse lue par Spark et par Hadoop (connecteur S3A). */
  def s3aUri(bucket: String, key: String): String = s"s3a://$bucket/$key"
}
