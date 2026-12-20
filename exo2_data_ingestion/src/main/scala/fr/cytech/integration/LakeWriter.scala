package fr.cytech.integration

import java.time.YearMonth

import org.apache.hadoop.fs.Path
import org.apache.spark.sql.{DataFrame, SaveMode}

/** Écriture parquet partitionnée par year et month, idempotente par mois. */
object LakeWriter {

  /**
   * Remplace la partition du mois sous root, sans toucher aux autres mois. L'overwrite dynamique est aussi
   * fixé sur l'écriture elle-même : un overwrite statique effacerait tous les mois déjà écrits.
   * Un DataFrame vide n'écrit aucune partition : l'ancienne serait gardée, on la supprime donc explicitement.
   */
  def write(df: DataFrame, root: String, month: YearMonth): Unit =
    if (df.isEmpty) {
      val partition = new Path(Lake.partitionPath(root, month))
      partition.getFileSystem(df.sparkSession.sparkContext.hadoopConfiguration).delete(partition, true)
    } else {
      df.write
        .mode(SaveMode.Overwrite)
        .option("partitionOverwriteMode", "dynamic")
        .partitionBy("year", "month")
        .parquet(root)
    }
}
