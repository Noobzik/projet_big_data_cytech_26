package fr.cytech.integration

import java.time.YearMonth

/** Options de la ligne de commande du job. Sans mois, le job traite le mois le plus récent de nyc_raw/. */
final case class CliOptions(
    months: Seq[YearMonth] = Nil,
    all: Boolean = false,
    skipWarehouse: Boolean = false,
    help: Boolean = false
)

object CliOptions {

  val Usage: String =
    """Usage : sbt "run [options] [mois...]"
      |  mois              AAAA-MM ou plage AAAA-MM:AAAA-MM (défaut : le mois le plus récent présent dans nyc_raw/)
      |  --all             tous les mois présents dans nyc_raw/
      |  --skip-warehouse  branche 1 seulement (rien n'est écrit dans PostgreSQL)
      |  --help            affiche cette aide""".stripMargin

  def parse(args: Seq[String], current: YearMonth): Either[String, CliOptions] = {
    def loop(rest: List[String], acc: CliOptions): Either[String, CliOptions] = rest match {
      case Nil if acc.all && acc.months.nonEmpty => Left("--all et une liste de mois s'excluent")
      case Nil => Right(acc.copy(months = acc.months.distinct.sortWith(_.isBefore(_))))
      case ("--help" | "-h") :: tail => loop(tail, acc.copy(help = true))
      case "--all" :: tail => loop(tail, acc.copy(all = true))
      case "--skip-warehouse" :: tail => loop(tail, acc.copy(skipWarehouse = true))
      case option :: _ if option.startsWith("-") => Left(s"Option inconnue : « $option »")
      case month :: tail => Months.parse(month, current).flatMap(ms => loop(tail, acc.copy(months = acc.months ++ ms)))
    }
    loop(args.toList, CliOptions())
  }
}
