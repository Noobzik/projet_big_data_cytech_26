package fr.cytech.integration

import java.time.YearMonth
import java.time.format.DateTimeParseException

/** Lecture des mois passés en argument, « 2026-10 » ou une plage « 2025-11:2026-10 » (bornes incluses).
  *
  * La TLC publie un fichier par mois avec environ deux mois de retard, le mois en cours n'est donc jamais disponible.
  */
object Months {

  /** Premier mois publié par la TLC pour les taxis jaunes. */
  val FirstPublished: YearMonth = YearMonth.of(2009, 1)

  def parse(text: String, current: YearMonth): Either[String, Seq[YearMonth]] =
    text.split(":", -1).toList match {
      case single :: Nil => parseOne(single, current).map(Seq(_))
      case from :: to :: Nil =>
        for {
          start <- parseOne(from, current)
          end <- parseOne(to, current)
          months <- range(start, end)
        } yield months
      case _ => Left(s"Mois invalide : « $text » (attendu AAAA-MM ou AAAA-MM:AAAA-MM)")
    }

  def parseOne(text: String, current: YearMonth): Either[String, YearMonth] =
    try {
      val month = YearMonth.parse(text.trim)
      if (month.isBefore(FirstPublished)) Left(s"Mois $month trop ancien : la TLC publie depuis $FirstPublished")
      else if (!month.isBefore(current)) Left(s"Mois $month pas encore publié (nous sommes en $current)")
      else Right(month)
    } catch {
      case _: DateTimeParseException => Left(s"Mois invalide : « $text » (format attendu AAAA-MM, par exemple 2026-10)")
    }

  def range(start: YearMonth, end: YearMonth): Either[String, Seq[YearMonth]] =
    if (end.isBefore(start)) Left(s"Plage vide : $start est après $end")
    else Right(Iterator.iterate(start)(_.plusMonths(1)).takeWhile(!_.isAfter(end)).toList)

  /** Mois à essayer pour trouver « le dernier mois publié », du plus récent au plus ancien. */
  def latestCandidates(current: YearMonth, depth: Int = 6): Seq[YearMonth] =
    (1 to depth).map(n => current.minusMonths(n.toLong))
}
