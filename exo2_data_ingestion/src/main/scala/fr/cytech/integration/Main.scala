package fr.cytech.integration

import org.apache.spark.storage.StorageLevel

import scala.util.Using

/** Exercise 2: one Spark job, two branches.
  *
  *   raw parquet (RustFS) -> validation -> branch 1: clean parquet (RustFS), for the ML team
  *                                      -> branch 2: fact_trip (PostgreSQL), for the dashboard
  */
object Main {

  val Usage = """Usage: sbt "run <yyyy-MM>..."      Example: sbt "run 2026-01 2026-02""""

  def main(args: Array[String]): Unit = {
    val invalid = args.filter(Month.parse(_).isEmpty)

    if (args.isEmpty || invalid.nonEmpty) {
      val reason = if (args.isEmpty) "missing month" else s"invalid month ${invalid.mkString(", ")}"
      System.err.println(s"Error: $reason\n\n$Usage")
      sys.exit(1)
    }

    Using.resource(DataLake.connect()) { lake =>
      args.distinct.flatMap(Month.parse).foreach(month => ingest(lake, month))
    }
  }

  private def ingest(lake: DataLake, month: Month): Unit = {
    println(s"\n=== $month")

    val raw   = lake.readRaw(month)
    val trips = Validation.clean(raw, month).persist(StorageLevel.MEMORY_AND_DISK)

    val rawCount   = raw.count()
    val cleanCount = trips.count()

    Validation.report(raw, month).filter(_._2 > 0).foreach { case (rule, broken) =>
      println(f"[rule]     $rule%-26s $broken%,10d rows dropped")
    }
    println(f"[validate] $rawCount%,d raw -> $cleanCount%,d valid (${100.0 * cleanCount / rawCount}%.1f%%)")

    lake.writeClean(trips, month)
    println(s"[branch 1] clean parquet -> ${lake.cleanPath}/year=${month.year}/month=${month.month}")

    Warehouse.load(trips, month)
    println(f"[branch 2] $cleanCount%,d trips -> PostgreSQL fact_trip")

    trips.unpersist()
  }
}
