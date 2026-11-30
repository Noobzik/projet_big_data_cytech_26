package fr.cytech.integration

/** Réglages de session communs au job et aux tests. */
object SparkSettings {

  /**
   * UTC : les dates TLC sont des heures locales de New York sans fuseau. Si Spark les lit en timestamp
   * (avec fuseau), le cast vers timestamp_ntz passe par le fuseau de session : en UTC, l'heure ne bouge pas.
   * dynamic : un overwrite partitionné ne remplace que les partitions écrites (relancer un mois remplace ce mois).
   * TIMESTAMP_MICROS : ingested_at est écrit en INT64 standard plutôt qu'en INT96 (déprécié, mal relu hors de Spark).
   * Committers : avec spark-hadoop-cloud, Spark active sinon le committer S3A « magic », incompatible avec
   * l'overwrite dynamique. On fixe les committers classiques (sur S3A, le committer « file » valide par copie).
   */
  val SessionConf: Map[String, String] = Map(
    "spark.sql.session.timeZone" -> "UTC",
    "spark.sql.sources.partitionOverwriteMode" -> "dynamic",
    "spark.sql.parquet.outputTimestampType" -> "TIMESTAMP_MICROS",
    "spark.hadoop.fs.s3a.committer.name" -> "file",
    "spark.sql.sources.commitProtocolClass" -> "org.apache.spark.sql.execution.datasources.SQLHadoopMapReduceCommitProtocol",
    "spark.sql.parquet.output.committer.class" -> "org.apache.parquet.hadoop.ParquetOutputCommitter"
  )
}
