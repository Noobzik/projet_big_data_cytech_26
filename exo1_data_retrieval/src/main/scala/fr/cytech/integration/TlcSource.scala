package fr.cytech.integration

/** Where the NYC TLC yellow taxi files live and how they are named. */
object TlcSource {

  /** Public CDN behind https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page */
  val BaseUrl = "https://d37ci6vzurychx.cloudfront.net/trip-data"

  private val MonthPattern = """\d{4}-(0[1-9]|1[0-2])""".r

  /** Checks that a month is written `yyyy-MM`, e.g. `2026-01`. */
  def validateMonth(month: String): Either[String, String] =
    if (MonthPattern.matches(month)) Right(month)
    else Left(s"Invalid month '$month': expected yyyy-MM, e.g. 2026-01")

  /** `yellow_tripdata_2026-01.parquet` */
  def fileName(month: String): String = s"yellow_tripdata_$month.parquet"

  /** Download URL of one monthly file. */
  def url(month: String, baseUrl: String = BaseUrl): String = s"$baseUrl/${fileName(month)}"
}
