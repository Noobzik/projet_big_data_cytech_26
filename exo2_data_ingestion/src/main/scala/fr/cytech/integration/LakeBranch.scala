package fr.cytech.integration

import java.time.YearMonth

import org.apache.spark.sql.{DataFrame, SaveMode, SparkSession}

/** Branche 1, les courses valides vont en Parquet dans la zone propre de RustFS (pour le ML) et les rejets à part.
  *
  * Chaque mois a sa partition (`year=2026/month=10`), réécrite en entier à chaque exécution. Relancer le job sur un
  * mois le remplace donc sans doublon.
  */
object LakeBranch {

  /** Écrit les deux sorties du mois et renvoie le nombre de lignes relues dans la zone propre. */
  def write(spark: SparkSession, validated: DataFrame, config: JobConfig, month: YearMonth): Long = {
    validated
      .filter(Validation.isValid)
      .drop(Validation.ReasonsColumn)
      .write
      .mode(SaveMode.Overwrite)
      .parquet(config.cleanUri(month))

    validated
      .filter(!Validation.isValid)
      .write
      .mode(SaveMode.Overwrite)
      .parquet(config.rejectedUri(month))

    // On relit ce qui vient d'être écrit, le nombre de lignes est dans les métadonnées Parquet
    spark.read.parquet(config.cleanUri(month)).count()
  }
}
