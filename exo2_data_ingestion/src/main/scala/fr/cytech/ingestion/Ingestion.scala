package fr.cytech.ingestion

import org.apache.spark.sql.SparkSession
import org.apache.spark.storage.StorageLevel

/**
 * Monthly ingestion job: one Spark job, one month, two branches.
 *
 * {{{
 * raw parquet (nyc-raw) -> cleaning -> branch 1: clean parquet (nyc-clean), for machine learning
 *                                   -> branch 2: PostgreSQL data warehouse (fact_trip, agg_trip_daily)
 * }}}
 */
object Ingestion {

  /** Row counts of one run, printed at the end and stored in etl_load by branch 2. */
  case class Counts(read: Long, valid: Long, rejectedByReason: Map[String, Long]) {
    def rejected: Long = rejectedByReason.values.sum
  }

  /**
   * Cleans one month and writes both branches.
   *
   * @param inputPath raw parquet of the month (folder or file, local or s3a://)
   */
  def run(spark: SparkSession, inputPath: String, year: Int, month: Int): Counts = {
    // fail fast, before reading 3 million rows, if the warehouse cannot receive this month
    Warehouse.checkReady(year, month)

    println(s"Reading $inputPath ...")
    val raw = spark.read.parquet(inputPath)
    val result = Cleaner.clean(raw, year, month)

    // Both branches use the cleaned trips. Without persist, Spark would read and clean the raw
    // file again for branch 2 (each write recomputes everything). What does not fit in memory
    // goes to the local disk (data/tmp/spark).
    val valid = result.valid.persist(StorageLevel.MEMORY_AND_DISK)
    try {
      val read = raw.count()
      val rejectedByReason = result.rejected.groupBy("reject_reason").count().collect()
        .map(row => row.getString(0) -> row.getLong(1)).toMap
      val counts = Counts(read, read - rejectedByReason.values.sum, rejectedByReason)
      printCounts(counts)

      val cleanPath = SparkConfig.cleanMonthPath(year, month)
      println(s"\nBranch 1: writing ${counts.valid} clean trips to $cleanPath ...")
      // overwrite only replaces this month's folder, so re-running a month gives the same result
      valid.write.mode("overwrite").parquet(cleanPath)

      println()
      val loadId = Warehouse.load(valid, counts, inputPath, year, month)
      println(s"\nDone: branch 1 in $cleanPath, branch 2 in PostgreSQL (load_id $loadId)")
      counts
    } finally valid.unpersist()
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
