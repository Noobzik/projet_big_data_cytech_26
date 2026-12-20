package fr.cytech.integration

import java.time.YearMonth

import org.apache.spark.sql.DataFrame
import org.apache.spark.sql.functions._

/** Bilan de la validation d'un mois (lignes lues, valides, rejetées, et rejets par règle). */
final case class QualityReport(
    month: YearMonth,
    rowsRead: Long,
    rowsValid: Long,
    rejectionsByRule: Seq[(String, Long)]
) {

  def rowsRejected: Long = rowsRead - rowsValid

  def validShare: Double = if (rowsRead == 0) 0.0 else rowsValid.toDouble / rowsRead

  /** Lignes du bilan pour les logs. Une course rejetée pour deux motifs compte dans les deux règles. */
  def lines: Seq[String] =
    f"$month : $rowsRead%,d lignes lues, $rowsValid%,d valides (${validShare * 100}%.2f %%), $rowsRejected%,d rejetées" +:
      rejectionsByRule.map { case (rule, count) => f"  $rule%-26s $count%,12d" }
}

object QualityReport {

  /** Calcule le bilan en deux passages sur les données validées, à mettre en cache avant. */
  def compute(validated: DataFrame, month: YearMonth): QualityReport = {
    val totals = validated
      .agg(count(lit(1)).as("lues"), coalesce(sum(when(Validation.isValid, 1L).otherwise(0L)), lit(0L)).as("valides"))
      .head()
    val byRule = validated
      .select(explode(col(Validation.ReasonsColumn)).as("motif"))
      .groupBy("motif")
      .count()
      .collect()
      .map(row => row.getString(0) -> row.getLong(1))
      .sortBy { case (rule, count) => (-count, rule) }
      .toSeq
    QualityReport(month, totals.getLong(0), totals.getLong(1), byRule)
  }
}
