package fr.cytech.integration

/** The three steps of exercise 1. */
sealed trait Mode
object Mode {
  /** Step 1: NYC TLC -> data/raw */
  case object Local extends Mode
  /** Step 2: data/raw -> RustFS */
  case object Upload extends Mode
  /** Step 3: NYC TLC -> RustFS, streamed, no local copy */
  case object Direct extends Mode

  def parse(s: String): Either[String, Mode] = s.toLowerCase match {
    case "local"  => Right(Local)
    case "upload" => Right(Upload)
    case "direct" => Right(Direct)
    case other    => Left(s"Unknown mode '$other': expected local, upload or direct")
  }
}

/** Command line: `<mode> <yyyy-MM> [<yyyy-MM> ...] [--overwrite]` */
final case class Args(mode: Mode, months: Seq[String], overwrite: Boolean)

object Args {

  val Usage: String =
    """Usage: sbt "run <mode> <yyyy-MM> [<yyyy-MM> ...] [--overwrite]"
      |  local   download the monthly parquet into data/raw            (step 1)
      |  upload  upload data/raw files to s3a://nyc-raw/nyc_raw/        (step 2)
      |  direct  stream the file from NYC TLC straight into RustFS     (step 3)
      |  --overwrite  replace files that already exist
      |Example: sbt "run direct 2026-01 2026-02"""".stripMargin

  def parse(args: Seq[String]): Either[String, Args] = {
    val (flags, positional) = args.partition(_.startsWith("--"))
    for {
      _ <- flags.find(_ != "--overwrite").map(f => Left(s"Unknown option '$f'")).getOrElse(Right(()))
      modeArg <- positional.headOption.toRight("Missing mode")
      mode <- Mode.parse(modeArg)
      monthArgs = positional.drop(1)
      _ <- if (monthArgs.isEmpty) Left("Missing month") else Right(())
      months <- monthArgs.foldLeft[Either[String, Vector[String]]](Right(Vector.empty)) { (acc, m) =>
        acc.flatMap(ms => TlcSource.validateMonth(m).map(ms :+ _))
      }
    } yield Args(mode, months.distinct, flags.contains("--overwrite"))
  }
}
