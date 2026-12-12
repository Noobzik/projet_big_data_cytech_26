package fr.cytech.ingestion

import org.apache.spark.sql.SparkSession

/**
 * Monthly ingestion job: one Spark job, one month, several branches.
 *
 * {{{
 * raw parquet (nyc-raw) -> cleaning -> branch 1: clean parquet (nyc-clean), for machine learning
 *                                   -> branch 2: PostgreSQL data warehouse (to do)
 * }}}
 */
object Ingestion {

  /** Row counts of one run, printed at the end and later stored in etl_load (branch 2). */
  case class Counts(read: Long, valid: Long, rejectedByReason: Map[String, Long]) {
    def rejected: Long = rejectedByReason.values.sum
  }

  /**
   * Cleans one month and writes the branches.
   *
   * @param inputPath raw parquet of the month (folder or file, local or s3a://)
   */
  def run(spark: SparkSession, inputPath: String, year: Int, month: Int): Counts = {
    println(s"Reading $inputPath ...")
    val raw = spark.read.parquet(inputPath)
    val result = Cleaner.clean(raw, year, month)

    val read = raw.count()
    val rejectedByReason = result.rejected.groupBy("reject_reason").count().collect()
      .map(row => row.getString(0) -> row.getLong(1)).toMap
    val counts = Counts(read, read - rejectedByReason.values.sum, rejectedByReason)

    val cleanPath = SparkConfig.cleanMonthPath(year, month)
    println(s"Branch 1: writing ${counts.valid} clean trips to $cleanPath ...")
    // overwrite only replaces this month's folder, so re-running a month gives the same result
    result.valid.write.mode("overwrite").parquet(cleanPath)

    printCounts(counts)
    counts
  }

  private def printCounts(counts: Counts): Unit = {
    def line(label: String, n: Long): Unit = {
      val percent = if (counts.read == 0) 0.0 else n * 100.0 / counts.read
      println(f"  $label%-35s $n%12d  $percent%7.3f %%")
    }
    println("\n=== Cleaning summary")
    line("rows read", counts.read)
    line("valid rows", counts.valid)
    line("rejected rows", counts.rejected)
    counts.rejectedByReason.toSeq.sortBy(-_._2).foreach { case (reason, n) => line(s"  $reason", n) }
  }
}
