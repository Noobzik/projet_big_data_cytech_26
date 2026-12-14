package fr.cytech.integration

sealed trait Mode

object Mode {
  case object Local  extends Mode
  case object Upload extends Mode
  case object Direct extends Mode
}

final case class Args(mode: Mode, months: Seq[String], overwrite: Boolean)

object Args {

  val Usage: String =
    """Usage: sbt "run <mode> <yyyy-MM>... [--overwrite]"
      |
      |  local    NYC TLC -> data/raw
      |  upload   data/raw -> RustFS (s3a://nyc-raw/nyc_raw/)
      |  direct   NYC TLC -> RustFS, without a local copy
      |
      |Example: sbt "run direct 2026-01 2026-02"""".stripMargin

  def parse(args: Seq[String]): Either[String, Args] = {
    val overwrite = args.contains("--overwrite")
    val words     = args.filterNot(_ == "--overwrite").toList

    words match {
      case Nil      => Left("Missing mode")
      case _ :: Nil => Left("Missing month")

      case mode :: months =>
        val invalidMonth = months.find(month => !TlcSource.isValidMonth(month))

        (parseMode(mode), invalidMonth) match {
          case (None, _)           => Left(s"Unknown mode '$mode'")
          case (_, Some(month))    => Left(s"Invalid month '$month', expected yyyy-MM")
          case (Some(valid), None) => Right(Args(valid, months.distinct, overwrite))
        }
    }
  }

  private def parseMode(word: String): Option[Mode] = word.toLowerCase match {
    case "local"  => Some(Mode.Local)
    case "upload" => Some(Mode.Upload)
    case "direct" => Some(Mode.Direct)
    case _        => None
  }
}
