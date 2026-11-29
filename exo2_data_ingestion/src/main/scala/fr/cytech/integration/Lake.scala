package fr.cytech.integration

import java.time.YearMonth
import java.time.format.DateTimeFormatter

import scala.util.Try

/** Chemins du Data Lake et lecture du mois en argument (mêmes conventions que l'exo 1). */
object Lake {

  val RawPrefix = "nyc_raw"
  val CleanPrefix = "nyc_clean"
  val QuarantinePrefix = "quarantine"

  private val MonthFormat = DateTimeFormatter.ofPattern("yyyy-MM")

  /** Lit un mois au format AAAA-MM (ex. 2025-01). */
  def parseMonth(text: String): Either[String, YearMonth] =
    Try(YearMonth.parse(text.trim, MonthFormat)).toEither.left
      .map(_ => s"Mois invalide « $text » : format attendu AAAA-MM, par exemple 2025-01")

  def fileName(month: YearMonth): String =
    s"yellow_tripdata_${month.format(MonthFormat)}.parquet"

  /** s3a://<bucket>/nyc_raw/yellow_tripdata_AAAA-MM.parquet, déposé par l'exo 1. */
  def rawPath(bucket: String, month: YearMonth): String =
    s"s3a://$bucket/$RawPrefix/${fileName(month)}"

  /** Racine de nyc_clean, partitionnée en year=AAAA/month=M. */
  def cleanPath(bucket: String): String = s"s3a://$bucket/$CleanPrefix"

  def quarantinePath(bucket: String): String = s"s3a://$bucket/$QuarantinePrefix"

  /** Dossier d'une partition sous une racine : <racine>/year=2025/month=1 (le mois est un int, sans zéro). */
  def partitionPath(root: String, month: YearMonth): String =
    s"$root/year=${month.getYear}/month=${month.getMonthValue}"
}
