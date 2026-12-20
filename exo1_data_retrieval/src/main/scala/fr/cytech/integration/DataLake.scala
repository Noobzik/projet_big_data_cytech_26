package fr.cytech.integration

import java.io.{FileNotFoundException, IOException, OutputStream}
import java.net.URI
import java.nio.file.{Path => LocalPath}

import org.apache.hadoop.conf.Configuration
import org.apache.hadoop.fs.{FileSystem, Path}
import software.amazon.awssdk.auth.credentials.{AwsBasicCredentials, StaticCredentialsProvider}
import software.amazon.awssdk.http.apache.ApacheHttpClient
import software.amazon.awssdk.regions.Region
import software.amazon.awssdk.services.s3.S3Client
import software.amazon.awssdk.services.s3.model.{CreateBucketRequest, HeadBucketRequest, NoSuchBucketException}

/** Le Data Lake, un bucket RustFS joint par le connecteur S3A de Hadoop, le même que Spark.
  *
  * @param streamingUpload si vrai (mode direct), S3A garde les morceaux en mémoire plutôt que dans un fichier
  *                        temporaire, et rien ne touche le disque local
  */
final class DataLake(config: AppConfig, streamingUpload: Boolean) extends AutoCloseable {

  private val fs: FileSystem =
    FileSystem.newInstance(new URI(s"s3a://${config.bucket}/"), DataLake.hadoopConfiguration(config, streamingUpload))

  def uri(key: String): String = TaxiFiles.s3aUri(config.bucket, key)

  /** Taille de l'objet en octets, ou None s'il n'existe pas. */
  def size(key: String): Option[Long] =
    try Some(fs.getFileStatus(new Path(uri(key))).getLen)
    catch { case _: FileNotFoundException => None }

  /** Étape 2, envoie un fichier local dans le bucket en remplaçant l'objet s'il existe. */
  def upload(local: LocalPath, key: String): Unit =
    fs.copyFromLocalFile(false, true, new Path(local.toUri), new Path(uri(key)))

  /** Étape 3, écrit un objet à partir d'un flux.
    *
    * S3A envoie le fichier par morceaux (multipart upload) et ne le rend visible qu'à la fermeture du flux. En cas
    * d'erreur on annule l'envoi, et aucun fichier tronqué n'apparaît dans le bucket.
    */
  def write[A](key: String)(body: OutputStream => A): A = {
    val out = fs.create(new Path(uri(key)), true)
    val result =
      try body(out)
      catch {
        case e: Throwable =>
          out.abort()
          throw e
      }
    out.close()
    result
  }

  /** Crée le bucket s'il n'existe pas (S3A ne sait pas créer de bucket). Renvoie vrai s'il a été créé. */
  def ensureBucket(): Boolean = {
    val client = DataLake.s3Client(config)
    try {
      client.headBucket(HeadBucketRequest.builder().bucket(config.bucket).build())
      false
    } catch {
      case _: NoSuchBucketException =>
        client.createBucket(CreateBucketRequest.builder().bucket(config.bucket).build())
        true
    } finally client.close()
  }

  override def close(): Unit = fs.close()
}

object DataLake {

  /** Réglages S3A pour RustFS, partagés avec Spark (qui les préfixe par « spark.hadoop. »). */
  def s3aOptions(config: AppConfig, streamingUpload: Boolean = false): Map[String, String] = {
    val common = Map(
      "fs.s3a.endpoint" -> config.s3Endpoint,
      "fs.s3a.endpoint.region" -> "us-east-1", // RustFS ignore la région, mais le SDK AWS en exige une
      "fs.s3a.access.key" -> config.s3AccessKey,
      "fs.s3a.secret.key" -> config.s3SecretKey,
      "fs.s3a.aws.credentials.provider" -> "org.apache.hadoop.fs.s3a.SimpleAWSCredentialsProvider",
      "fs.s3a.path.style.access" -> "true", // http://localhost:9000/bucket/clé, et non http://bucket.localhost:9000/clé
      "fs.s3a.connection.ssl.enabled" -> config.s3Endpoint.startsWith("https://").toString
    )
    if (streamingUpload) common + ("fs.s3a.fast.upload.buffer" -> "bytebuffer") else common
  }

  def hadoopConfiguration(config: AppConfig, streamingUpload: Boolean): Configuration = {
    val conf = new Configuration()
    s3aOptions(config, streamingUpload).foreach { case (key, value) => conf.set(key, value) }
    conf
  }

  /** Client S3 du SDK AWS, utilisé seulement pour créer le bucket. */
  def s3Client(config: AppConfig): S3Client =
    S3Client
      .builder()
      .endpointOverride(URI.create(config.s3Endpoint))
      .forcePathStyle(true)
      .region(Region.US_EAST_1)
      .credentialsProvider(
        StaticCredentialsProvider.create(AwsBasicCredentials.create(config.s3AccessKey, config.s3SecretKey))
      )
      .httpClientBuilder(ApacheHttpClient.builder())
      .build()

  /** Erreur levée quand la taille transférée ne correspond pas à celle annoncée par le site de la TLC. */
  final class TruncatedTransfer(message: String) extends IOException(message)
}
