package fr.cytech.integration

import org.apache.spark.sql.SparkSession

object Main extends App {

  val year  = if (args.length > 0) args(0).toInt else 2025
  val month = if (args.length > 1) args(1).toInt else 1
  val fileName = f"yellow_tripdata_$year-$month%02d.parquet"

  // Configuration S3 (RustFS) et PostgreSQL, surchargeable par variables d'environnement
  val accessKey = sys.env.getOrElse("S3_ACCESS_KEY", "rustfsadmin")
  val secretKey = sys.env.getOrElse("S3_SECRET_KEY", "rustfsadmin")
  val endpoint  = sys.env.getOrElse("S3_ENDPOINT", "http://localhost:9000/")

  val pgHost = sys.env.getOrElse("PG_HOST", "localhost")
  val pgPort = sys.env.getOrElse("PG_PORT", "5432")
  val pgDb   = sys.env.getOrElse("PG_DB", "nyc_dwh")
  val pgUser = sys.env.getOrElse("PG_USER", "dwh")
  val pgPass = sys.env.getOrElse("PG_PASSWORD", "dwh")

  val spark = SparkSession.builder()
    .appName("Exo2-DataIngestion")
    .master("local[*]")
    .config("spark.sql.session.timeZone", "UTC")
    .config("spark.hadoop.fs.s3a.access.key", accessKey)
    .config("spark.hadoop.fs.s3a.secret.key", secretKey)
    .config("spark.hadoop.fs.s3a.endpoint", endpoint)
    .config("spark.hadoop.fs.s3a.path.style.access", "true")
    .config("spark.hadoop.fs.s3a.connection.ssl.enable", "false")
    .config("spark.hadoop.fs.s3a.multiobjectdelete.enable", "false")
    .getOrCreate()
  spark.sparkContext.setLogLevel("WARN")

  // 1. Lecture du fichier brut depuis le Data Lake
  val raw = spark.read.parquet(s"s3a://nyc-raw/$fileName")

  // 2. Validation, mise en cache pour les deux branches
  val clean = Cleaning.validate(raw, year, month).cache()
  val rawCount   = raw.count()
  val cleanCount = clean.count()
  println(s"Lignes avant validation : $rawCount")
  println(s"Lignes après validation : $cleanCount (rejetées : ${rawCount - cleanCount})")

  // 3. BRANCHE 1 : parquet nettoyé dans RustFS (pour le machine learning)
  clean.write.mode("overwrite").parquet(s"s3a://nyc-processed/$fileName")
  println(s"Branche 1 terminée : s3a://nyc-processed/$fileName")

  // 4. BRANCHE 2 : table de faits dans PostgreSQL
  Transformations.toFact(clean)
    .coalesce(4) // limite le nombre de connexions JDBC simultanées
    .write
    .format("jdbc")
    .option("url", s"jdbc:postgresql://$pgHost:$pgPort/$pgDb?reWriteBatchedInserts=true")
    .option("dbtable", "fact_trip")
    .option("user", pgUser)
    .option("password", pgPass)
    .option("driver", "org.postgresql.Driver")
    .option("batchsize", "10000")
    .mode("append")
    .save()
  println("Branche 2 terminée : table fact_trip alimentée")

  spark.stop()
}
