package fr.cytech.integration

import java.nio.file.{Files, Path => LocalPath}

import org.apache.hadoop.fs.{FileSystem, Path => FsPath}
import org.apache.spark.sql.SparkSession

/** Exercise 1 - Data collection: NYC TLC yellow taxi parquet -> data/raw -> RustFS.
  *
  * {{{
  * sbt "run local  2026-01"           step 1: NYC TLC -> data/raw
  * sbt "run upload 2026-01"           step 2: data/raw -> s3a://nyc-raw/nyc_raw/
  * sbt "run direct 2026-01 2026-02"   step 3: NYC TLC -> RustFS, no local copy
  * }}}
  * Settings come from environment variables; the defaults match docker-compose.yml.
  */
object Main {

  private def env(name: String, default: String): String = sys.env.getOrElse(name, default)

  // sbt runs the forked JVM from exo1_data_retrieval/, so data/raw is one level up
  private val RawDir: LocalPath = LocalPath.of(env("RAW_DIR", "../data/raw")).toAbsolutePath.normalize
  private val Bucket = env("S3_BUCKET_RAW", "nyc-raw")
  private val Prefix = "nyc_raw"

  def main(args: Array[String]): Unit =
    Args.parse(args.toSeq) match {
      case Left(error) =>
        System.err.println(s"Error: $error\n\n${Args.Usage}")
        sys.exit(1)
      case Right(parsed) =>
        val failed = run(parsed)
        if (failed.nonEmpty) {
          System.err.println(s"[failed] ${failed.mkString(", ")}")
          sys.exit(1)
        }
    }

  /** Runs one month; a failure is reported and the next months still run. */
  private def attempt(month: String)(body: => Unit): Option[String] =
    try { body; None }
    catch {
      case e: Exception =>
        System.err.println(s"[error] $month: ${e.getMessage}")
        Some(month)
    }

  /** Returns the months that failed. */
  private def run(args: Args): Seq[String] = args.mode match {
    case Mode.Local =>
      args.months.flatMap(m => attempt(m)(downloadLocal(m, args.overwrite)))
    case Mode.Upload | Mode.Direct =>
      val spark = createSparkSession()
      try {
        val fs = FileSystem.get(new java.net.URI(s"s3a://$Bucket/"), spark.sparkContext.hadoopConfiguration)
        args.months.flatMap { month =>
          attempt(month) {
            val target = new FsPath(s"s3a://$Bucket/$Prefix/${TlcSource.fileName(month)}")
            if (fs.exists(target) && !args.overwrite)
              println(s"[skip] $target already exists (use --overwrite to replace it)")
            else {
              if (args.mode == Mode.Upload) upload(month, fs, target)
              else {
                println(s"[direct] ${TlcSource.url(month)} -> $target")
                report(Transfer.streamToFs(TlcSource.url(month), fs, target, overwrite = true))
              }
              verify(spark, target)
            }
          }
        }
      } finally spark.stop()
  }

  /** Step 1 */
  private def downloadLocal(month: String, overwrite: Boolean): Unit = {
    val target = RawDir.resolve(TlcSource.fileName(month))
    if (Files.exists(target) && !overwrite)
      println(s"[skip] $target already exists (use --overwrite to replace it)")
    else {
      println(s"[local] ${TlcSource.url(month)} -> $target")
      report(Transfer.downloadToLocal(TlcSource.url(month), target))
    }
  }

  /** Step 2 */
  private def upload(month: String, fs: FileSystem, target: FsPath): Unit = {
    val local = RawDir.resolve(TlcSource.fileName(month))
    if (!Files.exists(local))
      throw new IllegalStateException(s"$local not found: run step 1 first (sbt \"run local $month\")")
    println(s"[upload] $local -> $target")
    report(Transfer.uploadFile(local, fs, target, overwrite = true))
  }

  /** Reads the file back from RustFS with Spark to prove it is a valid parquet. */
  private def verify(spark: SparkSession, target: FsPath): Unit = {
    val df = spark.read.parquet(target.toString)
    println(s"[verify] ${df.count()} rows, ${df.columns.length} columns in $target")
  }

  private def report(bytes: Long): Unit = println(f"         ${bytes / 1e6}%.1f MB transferred")

  /** Spark session wired to RustFS through S3A (same settings as the course template). */
  private def createSparkSession(): SparkSession = {
    val spark = SparkSession.builder()
      .appName("exo1_data_retrieval")
      .master("local[*]")
      .config("spark.hadoop.fs.s3a.endpoint", env("S3_ENDPOINT", "http://localhost:9000"))
      .config("spark.hadoop.fs.s3a.access.key", env("S3_ACCESS_KEY", "rustfsadmin"))
      .config("spark.hadoop.fs.s3a.secret.key", env("S3_SECRET_KEY", "rustfsadmin"))
      .config("spark.hadoop.fs.s3a.path.style.access", "true")
      .config("spark.hadoop.fs.s3a.connection.ssl.enabled", "false")
      .config("spark.hadoop.fs.s3a.impl", "org.apache.hadoop.fs.s3a.S3AFileSystem")
      .config("spark.hadoop.fs.s3a.aws.credentials.provider",
        "org.apache.hadoop.fs.s3a.SimpleAWSCredentialsProvider")
      .config("spark.hadoop.fs.s3a.attempts.maximum", "1")
      .config("spark.hadoop.fs.s3a.connection.establish.timeout", "15000") // Hadoop 3.4 minimum
      .config("spark.hadoop.fs.s3a.connection.timeout", "15000")             // Hadoop 3.4 minimum
      // buffer upload parts in memory, so step 3 never writes to the local disk
      .config("spark.hadoop.fs.s3a.fast.upload.buffer", "bytebuffer")
      .getOrCreate()
    spark.sparkContext.setLogLevel("WARN")
    spark
  }
}
