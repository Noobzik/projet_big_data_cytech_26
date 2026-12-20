import java.net.URI
import org.apache.spark.sql.{DataFrame, SparkSession}
import org.apache.spark.sql.functions._
import software.amazon.awssdk.auth.credentials.{AwsBasicCredentials, StaticCredentialsProvider}
import software.amazon.awssdk.http.apache.ApacheHttpClient
import software.amazon.awssdk.regions.Region
import software.amazon.awssdk.services.s3.S3Client
import software.amazon.awssdk.services.s3.model.{CreateBucketRequest, HeadBucketRequest, NoSuchBucketException}

/** Job Spark unique à deux branches :
  *  - branche 1 : courses conformes au contrat, en parquet dans RustFS (pour le ML) ;
  *  - branche 2 : mêmes courses transformées en mémoire puis chargées dans PostgreSQL.
  */
object Main {
  def main(args: Array[String]): Unit = {
    val mois = if (args.nonEmpty && !args(0).startsWith("--")) args(0) else Config.DefaultMonth
    val fichier = Config.parquetName(mois)

    val spark = creerSession()
    println(s"Spark ${spark.version}, mois traité : $mois")

    // Règle 2.4 d'abord : un fichier sans les colonnes du contrat arrête le job
    val brut = Contrat.verifierColonnes(lireBrut(spark, Config.RawBucket + fichier))
    val controle = Contrat.controler(brut, mois)
    val bilan = Contrat.bilan(controle)
    afficherBilan(bilan, controle)

    // Gardées en mémoire : les deux branches partent des mêmes données sans relire RustFS
    val conformes = controle.filter(size(col(Contrat.Motifs)) === 0).drop(Contrat.Motifs).cache()
    brancheUn(spark, conformes, Config.CleanBucket + fichier, bilan.valides)
    brancheDeux(spark, conformes, mois)

    conformes.unpersist()
    spark.stop()
  }

  /** Session Spark configurée pour lire et écrire dans RustFS par le connecteur S3A. */
  def creerSession(): SparkSession = Config.sparkSession("Exo2")

  /** Lit le parquet brut et affiche son schéma et ses 5 premières lignes. */
  def lireBrut(spark: SparkSession, chemin: String): DataFrame = {
    val brut = spark.read.parquet(chemin)
    println(s"Fichier brut : $chemin")
    brut.printSchema()
    brut.show(5)
    brut
  }

  private def afficherBilan(bilan: Contrat.Bilan, controle: DataFrame): Unit = {
    val part = 100.0 * bilan.rejetees / math.max(bilan.total, 1)
    println(s"Lignes lues : ${bilan.total}")
    println(s"Lignes valides : ${bilan.valides}")
    println(f"Lignes rejetées : ${bilan.rejetees} ($part%.1f %%)")
    println("Lignes non conformes par colonne (une ligne peut enfreindre plusieurs règles) :")
    controle.select(explode(col(Contrat.Motifs)).as("colonne"))
      .groupBy("colonne").count()
      .orderBy(desc("count"))
      .show(30, truncate = false)
  }

  /** Branche 1 : courses valides en parquet dans RustFS. Le fichier est relu et doit
    * contenir autant de lignes que de courses valides.
    */
  def brancheUn(spark: SparkSession, conformes: DataFrame, destination: String, valides: Long): Unit = {
    creerBucketSiAbsent(Config.CleanBucket)
    conformes.write.mode("overwrite").parquet(destination)

    val n = spark.read.parquet(destination).count()
    require(n == valides, s"Branche 1 : $n lignes relues dans $destination, $valides attendues")
    println(s"Branche 1 OK : $destination contient $n courses conformes, autant que de lignes valides")
  }

  /** Crée le bucket de destination s'il n'existe pas (Spark ne crée pas les buckets),
    * pour que le job puisse être lancé sans demo.sh.
    */
  private def creerBucketSiAbsent(bucket: String): Unit = {
    val nom = new URI(bucket).getHost
    val s3 = S3Client.builder()
      .endpointOverride(new URI(Config.S3Endpoint.stripSuffix("/")))
      .region(Region.of(Config.S3Region))
      .forcePathStyle(true)
      .credentialsProvider(StaticCredentialsProvider.create(
        AwsBasicCredentials.create(Config.S3AccessKey, Config.S3SecretKey)))
      .httpClientBuilder(ApacheHttpClient.builder())
      .build()
    try {
      try s3.headBucket(HeadBucketRequest.builder().bucket(nom).build())
      catch {
        case _: NoSuchBucketException =>
          s3.createBucket(CreateBucketRequest.builder().bucket(nom).build())
          println(s"Bucket $nom absent : créé")
      }
    } finally s3.close()
  }

  /** Branche 2 : transformation au format du Data Warehouse et chargement dans PostgreSQL.
    * La dimension temps d'abord, puis les faits qui y font référence.
    */
  def brancheDeux(spark: SparkSession, conformes: DataFrame, mois: String): Unit = {
    val ajoutees = Entrepot.chargerDates(spark, Entrepot.dimDate(conformes), mois)
    val dates = Entrepot.compter(Entrepot.TableDates, mois)
    println(s"Dimension temps : $ajoutees dates ajoutées, ${Entrepot.TableDates} contient $dates dates pour $mois")

    Entrepot.charger(Entrepot.versModele(conformes), mois)
    println(s"Branche 2 OK : ${Entrepot.TableFaits} contient ${Entrepot.compter(Entrepot.TableFaits, mois)} courses pour $mois")
  }
}
