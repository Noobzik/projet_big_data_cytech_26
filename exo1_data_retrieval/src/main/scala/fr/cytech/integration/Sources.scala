package fr.cytech.integration

import java.time.YearMonth
import java.time.format.DateTimeFormatter
import scala.util.Try

/** Noms, URL et chemins des fichiers mensuels des taxis jaunes. Fonctions pures, testées sans réseau. */
object Sources {

  val BaseUrl = "https://d37ci6vzurychx.cloudfront.net/trip-data"
  val RawPrefix = "nyc_raw"

  private val MonthFormat = DateTimeFormatter.ofPattern("yyyy-MM")

  /** Lit un mois au format AAAA-MM (ex. 2025-01). */
  def parseMonth(text: String): Either[String, YearMonth] =
    Try(YearMonth.parse(text.trim, MonthFormat)).toEither.left
      .map(_ => s"Mois invalide « $text » : format attendu AAAA-MM, par exemple 2025-01")

  /** Mois de from à to, bornes incluses ; from après to est refusé. */
  def monthRange(from: YearMonth, to: YearMonth): Either[String, Seq[YearMonth]] =
    if (from.isAfter(to)) Left(s"Plage vide : --from $from est après --to $to")
    else Right(Iterator.iterate(from)(_.plusMonths(1)).takeWhile(!_.isAfter(to)).toSeq)

  def fileName(month: YearMonth): String =
    s"yellow_tripdata_${month.format(MonthFormat)}.parquet"

  def url(month: YearMonth, baseUrl: String = BaseUrl): String = s"$baseUrl/${fileName(month)}"

  /** Chemin S3A de destination dans le Data Lake : s3a://<bucket>/nyc_raw/yellow_tripdata_AAAA-MM.parquet */
  def rawPath(bucket: String, month: YearMonth): String =
    s"s3a://$bucket/$RawPrefix/${fileName(month)}"
}
