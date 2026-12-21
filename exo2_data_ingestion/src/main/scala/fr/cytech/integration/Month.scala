package fr.cytech.integration

import java.time.YearMonth

import scala.util.Try

/** One monthly file of the NYC TLC dataset, e.g. `2026-01`. */
final case class Month(value: YearMonth) {

  def year: Int  = value.getYear
  def month: Int = value.getMonthValue

  /** First instant of the month, and first instant of the next one. */
  def start: String = s"$value-01 00:00:00"
  def end: String   = s"${value.plusMonths(1)}-01 00:00:00"

  def fileName: String = s"yellow_tripdata_$value.parquet"

  override def toString: String = value.toString
}

object Month {

  def parse(text: String): Option[Month] =
    if (text.matches("""\d{4}-\d{2}""")) Try(Month(YearMonth.parse(text))).toOption
    else None
}
