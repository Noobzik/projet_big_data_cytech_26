import java.nio.charset.StandardCharsets
import java.nio.file.{Files, Paths, Path}
import java.util.Properties
import org.apache.spark.sql.SparkSession

/** Configuration partagée par les deux modules Scala ; le fichier racine est
  * aussi lu par Docker Compose. Les variables d'environnement ont priorité.
  */
object Config {
  private lazy val fichier: Path = Paths.get(
    sys.env.getOrElse("PROJECT_CONFIG_FILE", "../.env")
  ).toAbsolutePath.normalize()

  private lazy val proprietes: Properties = {
    val p = new Properties()
    require(Files.isRegularFile(fichier), s"Configuration introuvable : $fichier")
    val reader = Files.newBufferedReader(fichier, StandardCharsets.UTF_8)
    try p.load(reader) finally reader.close()
    p
  }

  def param(nom: String): String = sys.env.get(nom)
    .orElse(Option(proprietes.getProperty(nom)))
    .getOrElse(throw new IllegalStateException(s"Paramètre absent : $nom dans $fichier"))

  private lazy val dansDocker = sys.env.get("PROJECT_RUNTIME").contains("docker")
  lazy val SparkMaster: String = sys.env.getOrElse("SPARK_MASTER",
    if (dansDocker) s"spark://${param("SPARK_MASTER_HOST")}:${param("SPARK_MASTER_PORT")}"
    else param("SPARK_LOCAL_MASTER"))

  lazy val SourceUrl: String = param("NYC_SOURCE_URL").stripSuffix("/") + "/"
  lazy val DefaultMonth: String = param("NYC_DEFAULT_MONTH")
  def parquetName(mois: String): String = s"${param("NYC_FILE_PREFIX")}$mois.parquet"
  lazy val RawDir: Path = sys.env.get("NYC_RAW_DIR").map(p => Paths.get(p)).getOrElse(
    if (dansDocker) Paths.get(param("CONTAINER_RAW_DIR"))
    else fichier.getParent.resolve(param("DATA_RAW_DIR")).normalize())

  lazy val S3Endpoint: String = sys.env.getOrElse("S3_ENDPOINT", {
    val host = if (dansDocker) param("RUSTFS_DOCKER_HOST") else param("HOST_ADDRESS")
    val port = if (dansDocker) param("RUSTFS_PORT") else param("RUSTFS_HOST_PORT")
    s"http://$host:$port/"
  })
  lazy val S3AccessKey: String = param("S3_ACCESS_KEY")
  lazy val S3SecretKey: String = param("S3_SECRET_KEY")
  lazy val S3Region: String = param("S3_REGION")
  private def bucket(nom: String): String = {
    val valeur = param(nom).stripSuffix("/")
    (if (valeur.startsWith("s3a://")) valeur else s"s3a://$valeur") + "/"
  }
  lazy val RawBucket: String = bucket("RAW_BUCKET")
  lazy val CleanBucket: String = bucket("CLEAN_BUCKET")

  lazy val JdbcUrl: String = sys.env.getOrElse("JDBC_URL", {
    val host = if (dansDocker) param("POSTGRES_DOCKER_HOST") else param("HOST_ADDRESS")
    val port = if (dansDocker) param("POSTGRES_PORT") else param("POSTGRES_HOST_PORT")
    s"jdbc:postgresql://$host:$port/${param("POSTGRES_DB")}?reWriteBatchedInserts=true"
  })
  lazy val JdbcUser: String = sys.env.getOrElse("JDBC_USER", param("POSTGRES_USER"))
  lazy val JdbcPassword: String = sys.env.getOrElse("JDBC_PASSWORD", param("POSTGRES_PASSWORD"))

  /** spark-submit fixe le master ; sbt run garde un mode local de développement. */
  def sparkSession(appName: String): SparkSession = {
    val builder = SparkSession.builder().appName(appName)
    if (!sys.props.contains("spark.master")) builder.master(SparkMaster)
    val spark = builder
      .config("spark.hadoop.fs.s3a.access.key", S3AccessKey)
      .config("spark.hadoop.fs.s3a.secret.key", S3SecretKey)
      .config("spark.hadoop.fs.s3a.endpoint", S3Endpoint)
      .config("spark.hadoop.fs.s3a.endpoint.region", S3Region)
      .config("spark.hadoop.fs.s3a.path.style.access", "true")
      .config("spark.hadoop.fs.s3a.connection.ssl.enabled", "false")
      .config("spark.hadoop.fs.s3a.fast.upload.buffer", "bytebuffer")
      .config("spark.hadoop.fs.s3a.aws.credentials.provider", "org.apache.hadoop.fs.s3a.SimpleAWSCredentialsProvider")
      .getOrCreate()
    spark.sparkContext.setLogLevel("WARN")
    println(s"Spark Master : ${spark.sparkContext.master}")
    spark
  }
}
