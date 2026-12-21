package fr.cytech.integration

import java.nio.file.{Files, Path, Paths}

import scala.util.Using

/** Exercise 1: NYC TLC yellow taxi files -> data/raw -> RustFS data lake. */
object Main {

  private val rawDir: Path = Paths.get(sys.env.getOrElse("RAW_DIR", "../data/raw")).toAbsolutePath.normalize

  def main(args: Array[String]): Unit = {
    Args.parse(args.toSeq) match {
      case Left(error) =>
        System.err.println(s"Error: $error\n\n${Args.Usage}")
        sys.exit(1)

      case Right(Args(mode, months, overwrite)) =>
        val failed = run(mode, months, overwrite)

        if (failed.nonEmpty) {
          System.err.println(s"Failed: ${failed.mkString(", ")}")
          sys.exit(1)
        }
    }
  }

  private def run(mode: Mode, months: Seq[String], overwrite: Boolean): Seq[String] = mode match {
    case Mode.Local =>
      forEachMonth(months)(month => downloadToRaw(month, overwrite))

    case Mode.Upload | Mode.Direct =>
      Using.resource(DataLake.connect()) { lake =>
        forEachMonth(months)(month => sendToLake(lake, month, mode, overwrite))
      }
  }

  /** Step 1: NYC TLC -> data/raw */
  private def downloadToRaw(month: String, overwrite: Boolean): Unit = {
    val target = rawFile(month)

    if (Files.exists(target) && !overwrite) {
      println(s"[skip]   $target already exists, use --overwrite to replace it")
    } else {
      println(s"[copy]   ${TlcSource.url(month)} -> $target")
      val bytes = Transfer.download(TlcSource.url(month), target)
      println(s"[done]   ${megabytes(bytes)} MB")
    }
  }

  /** Step 2 (upload: data/raw -> RustFS) and step 3 (direct: NYC TLC -> RustFS) */
  private def sendToLake(lake: DataLake, month: String, mode: Mode, overwrite: Boolean): Unit = {
    val target = lake.pathOf(month)

    if (lake.contains(month) && !overwrite) {
      println(s"[skip]   $target already exists, use --overwrite to replace it")
    } else {
      val source = mode match {
        case Mode.Upload => localSource(month)
        case _           => TlcSource.url(month)
      }

      println(s"[copy]   $source -> $target")
      val bytes = Using.resource(Transfer.open(source))(lake.write(month, _))
      println(s"[done]   ${megabytes(bytes)} MB")
      println(s"[verify] ${lake.countRows(month)} rows read back by Spark")
    }
  }

  private def localSource(month: String): String = {
    val file = rawFile(month)

    if (!Files.exists(file))
      throw new IllegalStateException(s"$file not found, run step 1 first: sbt \"run local $month\"")

    file.toUri.toString
  }

  /** Runs `step` for every month, keeps going after a failure, returns the failed months. */
  private def forEachMonth(months: Seq[String])(step: String => Unit): Seq[String] =
    months.filter { month =>
      try {
        step(month)
        false
      } catch {
        case error: Exception =>
          System.err.println(s"[fail]   $month: ${error.getMessage}")
          true
      }
    }

  private def rawFile(month: String): Path = rawDir.resolve(TlcSource.fileName(month))

  private def megabytes(bytes: Long): String = f"${bytes / 1e6}%.1f"
}
