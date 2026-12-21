package fr.cytech.integration

/** Exercice 2 : job Spark unique avec deux branches.
  *
  *   nyc_raw (RustFS) -> nettoyage -+-> Branche 1 : parquet propre (RustFS, pour le ML)
  *                                  +-> Branche 2 : fact_trip (PostgreSQL, pour l'analyse)
  *
  * Usage : sbt "run 2025-01 2025-02"   (par défaut : 2025-01)
  */
object Main {

  def main(args: Array[String]): Unit = {
    val months = if (args.nonEmpty) args.toSeq else Seq("2025-01")
    val spark  = SparkSessionFactory.create("NYC Taxi - Exercice 2")
    try {
      months.foreach { month =>
        val clean = Branch1.run(spark, month)
        Branch2.run(clean, month)
        clean.unpersist()
      }
    } finally {
      spark.stop()
    }
  }
}
