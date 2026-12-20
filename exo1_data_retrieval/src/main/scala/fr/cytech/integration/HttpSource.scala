package fr.cytech.integration

import java.io.{IOException, InputStream, OutputStream}
import java.net.URI
import java.net.http.{HttpClient, HttpRequest, HttpResponse}
import java.time.Duration

/** Accès HTTP au site de la TLC (servi par CloudFront). Un mois pas encore publié répond 403 ou 404. */
final class HttpSource(client: HttpClient) {

  /** Taille du fichier annoncée par le serveur (requête HEAD), ou la raison pour laquelle il n'est pas disponible. */
  def size(url: String): Either[String, Long] = {
    val request = HttpRequest
      .newBuilder(URI.create(url))
      .method("HEAD", HttpRequest.BodyPublishers.noBody())
      .timeout(HttpSource.Timeout)
      .build()
    val response = client.send(request, HttpResponse.BodyHandlers.discarding())
    response.statusCode() match {
      case 200 =>
        val length = response.headers().firstValueAsLong("Content-Length")
        if (length.isPresent) Right(length.getAsLong) else Left(s"Taille inconnue pour $url")
      case 403 | 404 => Left(s"fichier non publié (HTTP ${response.statusCode()}) : $url")
      case other => Left(s"réponse HTTP $other inattendue pour $url")
    }
  }

  /** Ouvre le flux du fichier (requête GET). L'appelant doit fermer le flux. */
  def open(url: String): InputStream = {
    val request = HttpRequest.newBuilder(URI.create(url)).GET().timeout(HttpSource.Timeout).build()
    val response = client.send(request, HttpResponse.BodyHandlers.ofInputStream())
    if (response.statusCode() != 200) {
      response.body().close()
      throw new IOException(s"HTTP ${response.statusCode()} pour $url")
    }
    response.body()
  }
}

object HttpSource {

  private val Timeout: Duration = Duration.ofSeconds(60)

  def default(): HttpSource =
    new HttpSource(
      HttpClient.newBuilder().followRedirects(HttpClient.Redirect.NORMAL).connectTimeout(Duration.ofSeconds(30)).build()
    )
}

/** Copie d'un flux vers un autre par blocs de 1 Mo, sans jamais charger le fichier entier en mémoire. */
object Streams {

  /** Copie `in` dans `out` et appelle `onProgress` à 25, 50, 75 et 100 % de `expected` octets.
    *
    * @return le nombre d'octets copiés
    */
  def copy(in: InputStream, out: OutputStream, expected: Long, onProgress: Int => Unit = _ => ()): Long = {
    val buffer = new Array[Byte](1 << 20)
    var copied = 0L
    var nextStep = 25
    var read = in.read(buffer)
    while (read != -1) {
      out.write(buffer, 0, read)
      copied += read
      while (expected > 0 && nextStep <= 100 && copied * 100 >= expected * nextStep) {
        onProgress(nextStep)
        nextStep += 25
      }
      read = in.read(buffer)
    }
    copied
  }
}
