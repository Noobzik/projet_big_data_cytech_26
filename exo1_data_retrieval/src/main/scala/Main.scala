
import java.net.URI
import java.net.http.{HttpClient, HttpRequest, HttpResponse}
import java.time.Duration
import java.time.YearMonth

import software.amazon.awssdk.auth.credentials.{
  AwsBasicCredentials,
  StaticCredentialsProvider
}
import software.amazon.awssdk.regions.Region
import software.amazon.awssdk.services.s3.S3Client
import software.amazon.awssdk.services.s3.model.HeadBucketRequest
import software.amazon.awssdk.services.s3.model.PutObjectRequest
import software.amazon.awssdk.core.sync.RequestBody
import software.amazon.awssdk.services.s3.S3Configuration

object Main {

  private val bucket = "nyc-raw"
  private val endpoint = "http://localhost:9000"
  private val monthsToDownload = 3

  private val baseUrl =
    "https://d37ci6vzurychx.cloudfront.net/trip-data/"

  def main(args: Array[String]): Unit = {

    val credentials = AwsBasicCredentials.create(
      "rustfsadmin",
      "rustfsadmin"
    )

    val s3 = S3Client.builder()
        .endpointOverride(URI.create(endpoint))
        .region(Region.US_EAST_1)
        .credentialsProvider(
          StaticCredentialsProvider.create(credentials)
        )
        .serviceConfiguration(
          S3Configuration.builder()
              .pathStyleAccessEnabled(true)
              .build()
        )
        .build()

    val http = HttpClient.newBuilder()
        .connectTimeout(Duration.ofSeconds(30))
        .followRedirects(HttpClient.Redirect.NORMAL)
        .build()

    try {

      s3.headBucket(
        HeadBucketRequest.builder()
            .bucket(bucket)
            .build()
      )

      // Recherche des derniers mois réellement disponibles
      def isAvailable(month: YearMonth): Boolean = {

        val fileName =
          s"yellow_tripdata_${month}.parquet"

        val request = HttpRequest.newBuilder()
            .uri(URI.create(baseUrl + fileName))
            .timeout(Duration.ofSeconds(30))
            .method("HEAD", HttpRequest.BodyPublishers.noBody())
            .build()

        val response = http.send(
          request,
          HttpResponse.BodyHandlers.discarding()
        )

        response.statusCode() match {
          case 200 => true
          case 403 | 404 => false
          case status =>
            throw new RuntimeException(
              s"Erreur HTTP $status pour $fileName"
            )
        }
      }

      println("Recherche des derniers fichiers TLC...")

      var month = YearMonth.now()
      var found = List.empty[YearMonth]
      var attempts = 0

      while (found.size < monthsToDownload && attempts < 12) {

        if (isAvailable(month)) {
          found = found :+ month
        }

        month = month.minusMonths(1)
        attempts += 1
      }

      if (found.size < monthsToDownload) {
        throw new RuntimeException(
          "Impossible de trouver trois mois disponibles."
        )
      }

      println(
        "Mois sélectionnés : " +
            found.reverse.mkString(", ")
      )

      // Téléchargement et transfert direct vers RustFS
      found.reverse.foreach { selectedMonth =>

        val fileName =
          s"yellow_tripdata_${selectedMonth}.parquet"

        val url = baseUrl + fileName

        println(s"Téléchargement : $fileName")

        val request = HttpRequest.newBuilder()
            .uri(URI.create(url))
            .timeout(Duration.ofMinutes(10))
            .GET()
            .build()

        val response = http.send(
          request,
          HttpResponse.BodyHandlers.ofInputStream()
        )

        try {

          if (response.statusCode() != 200) {
            throw new RuntimeException(
              s"Erreur HTTP ${response.statusCode()} pour $fileName"
            )
          }

          val contentLength =
            response.headers().firstValueAsLong("Content-Length")

          if (contentLength.isEmpty) {
            throw new RuntimeException(
              s"Taille inconnue pour $fileName"
            )
          }

          val putRequest = PutObjectRequest.builder()
              .bucket(bucket)
              .key(fileName)
              .contentType("application/vnd.apache.parquet")
              .build()

          s3.putObject(
            putRequest,
            RequestBody.fromInputStream(
              response.body(),
              contentLength.getAsLong
            )
          )

          println(s"Transfert réussi : $fileName")

        } finally {
          response.body().close()
        }
      }

      println("Collecte et intégration terminées !")

    } finally {
      s3.close()
    }
  }
}
