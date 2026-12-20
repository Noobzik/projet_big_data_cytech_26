package fr.cytech.integration

import java.time.YearMonth

/** Les trois façons de faire l'Ex 1, une par étape du sujet (Projet p. 2). */
sealed abstract class Mode(val name: String)

object Mode {

  /** Étape 1, télécharger le Parquet dans data/raw. */
  case object Download extends Mode("download")

  /** Étapes 1 et 2, télécharger dans data/raw puis envoyer le fichier dans nyc_raw (RustFS). */
  case object Local extends Mode("local")

  /** Étape 3, envoyer le flux HTTP directement dans RustFS, sans rien écrire sur le disque. */
  case object Direct extends Mode("direct")

  val All: Seq[Mode] = Seq(Download, Local, Direct)

  def parse(text: String): Either[String, Mode] =
    All.find(_.name == text.trim.toLowerCase).toRight(s"Mode inconnu : « $text » (attendu : ${All.map(_.name).mkString(", ")})")
}

/** Options de la ligne de commande. Sans mois, le programme prend le dernier mois publié par la TLC. */
final case class CliOptions(
    months: Seq[YearMonth] = Nil,
    mode: Mode = Mode.Direct,
    force: Boolean = false,
    verify: Boolean = true,
    help: Boolean = false
)

object CliOptions {

  val Usage: String =
    """Usage : sbt "run [options] [mois...]"
      |  mois            AAAA-MM ou plage AAAA-MM:AAAA-MM (défaut : le dernier mois publié par la TLC)
      |  --mode direct   (défaut, étape 3) du site de la TLC directement vers RustFS, sans écrire sur le disque
      |  --mode local    (étapes 1 et 2) téléchargement dans data/raw, puis envoi du fichier dans RustFS
      |  --mode download (étape 1) téléchargement dans data/raw seulement
      |  --force         retélécharge et renvoie même si le fichier est déjà présent
      |  --no-verify     ne relit pas les fichiers avec Spark après l'envoi
      |  --help          affiche cette aide""".stripMargin

  def parse(args: Seq[String], current: YearMonth): Either[String, CliOptions] = {
    def loop(rest: List[String], acc: CliOptions): Either[String, CliOptions] = rest match {
      case Nil => Right(acc.copy(months = acc.months.distinct.sortWith(_.isBefore(_))))
      case ("--help" | "-h") :: tail => loop(tail, acc.copy(help = true))
      case "--force" :: tail => loop(tail, acc.copy(force = true))
      case "--no-verify" :: tail => loop(tail, acc.copy(verify = false))
      case "--mode" :: value :: tail => Mode.parse(value).flatMap(mode => loop(tail, acc.copy(mode = mode)))
      case "--mode" :: Nil => Left("Option --mode sans valeur")
      case option :: _ if option.startsWith("-") => Left(s"Option inconnue : « $option »")
      case month :: tail => Months.parse(month, current).flatMap(ms => loop(tail, acc.copy(months = acc.months ++ ms)))
    }
    loop(args.toList, CliOptions())
  }
}
