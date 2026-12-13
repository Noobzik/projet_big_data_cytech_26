package fr.cytech.integration

import org.apache.spark.sql.{DataFrame, SparkSession}
import org.apache.spark.sql.functions._

/** Exercice 2 - Branche 1 : validation des données brutes et écriture
  * d'un parquet propre dans RustFS (pour le machine learning).
  * Seule : sbt "runMain fr.cytech.integration.Branch1 2025-01"
  */
object Branch1 {

  def rawPath(month: String): String   = s"s3a://datalake/nyc_raw/yellow_tripdata_$month.parquet"
  def cleanPath(month: String): String = s"s3a://datalake/nyc_clean/yellow_tripdata_$month.parquet"

  def main(args: Array[String]): Unit = {
    val months = if (args.nonEmpty) args.toSeq else Seq("2025-01")
    val spark  = SparkSessionFactory.create("NYC Taxi - Exercice 2 - Branche 1")
    try months.foreach(m => run(spark, m).unpersist()) finally spark.stop()
  }

  /** Nettoie un mois, écrit le parquet propre et renvoie les données propres (en cache). */
  def run(spark: SparkSession, month: String): DataFrame = {
    val source = spark.read.parquet(rawPath(month))
    val total  = source.count()
    println(f"\n===== $month : $total%,d lignes brutes")

    println("Corrections :")
    println(f"  ${"R3 RatecodeID vide -> 99"}%-28s : ${source.filter(col("RatecodeID").isNull).count()}%,12d")
    println(f"  ${"R10 passagers 0 -> vide"}%-28s : ${source.filter(col("passenger_count") === 0).count()}%,12d")

    val data  = Cleaning.normalize(source).cache()
    val rules = Cleaning.rules(month)

    println("Rejets par regle (une ligne peut enfreindre plusieurs regles) :")
    rules.foreach { case (name, cond) =>
      val rejected = data.filter(!coalesce(cond, lit(false))).count()
      println(f"  $name%-28s : $rejected%,12d")
    }

    val clean = data.filter(Cleaning.isValid(rules)).cache()
    clean.write.mode("overwrite").parquet(cleanPath(month))
    val kept = clean.count()
    data.unpersist()

    println(f"[Branche 1] Lignes conservees : $kept%,d sur $total%,d (${100.0 * kept / total}%.2f %%)")
    println(s"[Branche 1] Ecrit dans : ${cleanPath(month)}")
    clean
  }
}
