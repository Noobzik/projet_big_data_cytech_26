package fr.cytech.integration

import org.apache.spark.sql.SparkSession

/** Crée une SparkSession locale connectée au Data Lake RustFS (protocole S3A). */
object SparkSessionFactory {

  val Endpoint: String  = sys.env.getOrElse("RUSTFS_ENDPOINT", "http://localhost:9000")
  val AccessKey: String = sys.env.getOrElse("RUSTFS_ACCESS_KEY", "rustfsadmin")
  val SecretKey: String = sys.env.getOrElse("RUSTFS_SECRET_KEY", "rustfsadmin123")

  def create(appName: String): SparkSession = {
    val spark = SparkSession.builder()
      .appName(appName)
      .master("local[*]")
      .config("spark.hadoop.fs.s3a.endpoint", Endpoint)
      .config("spark.hadoop.fs.s3a.access.key", AccessKey)
      .config("spark.hadoop.fs.s3a.secret.key", SecretKey)
      .config("spark.hadoop.fs.s3a.path.style.access", "true")
      .config("spark.hadoop.fs.s3a.connection.ssl.enabled", "false")
      .config("spark.hadoop.fs.s3a.impl", "org.apache.hadoop.fs.s3a.S3AFileSystem")
      .config("spark.hadoop.fs.s3a.aws.credentials.provider",
        "org.apache.hadoop.fs.s3a.SimpleAWSCredentialsProvider")
      .config("spark.sql.session.timeZone", "UTC")
      .getOrCreate()
    spark.sparkContext.setLogLevel("WARN")
    spark
  }
}
