package fr.cytech.integration

import java.time.YearMonth

import org.apache.spark.sql.DataFrame

/**
 * Point d'extension du job : une destination de plus pour les courses validées du mois.
 * Le DataFrame reçu est lu depuis le cache du job, sans relire nyc_raw. Il a le schéma de nyc_clean
 * (colonnes de output_schema puis source_file, ingested_at, year, month).
 * Branche 2 (P1) : le WarehouseWriter vers Postgres implémentera ce trait.
 */
trait ValidatedSink {
  def write(valid: DataFrame, month: YearMonth): Unit
}
