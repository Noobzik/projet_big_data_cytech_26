package fr.cytech.integration

/** NYC TLC yellow taxi files: https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page */
object TlcSource {

  private val BaseUrl = "https://d37ci6vzurychx.cloudfront.net/trip-data"

  def isValidMonth(month: String): Boolean = month.matches("""\d{4}-(0[1-9]|1[0-2])""")

  def fileName(month: String): String = s"yellow_tripdata_$month.parquet"

  def url(month: String): String = s"$BaseUrl/${fileName(month)}"
}
