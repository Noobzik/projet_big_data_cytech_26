package fr.cytech.integration

import java.io.{InputStream, OutputStream}
import java.net.URI
import java.net.http.{HttpClient, HttpRequest, HttpResponse}
import java.nio.file.{Files, StandardCopyOption, Path => LocalPath}
import java.time.Duration

import org.apache.hadoop.fs.{Abortable, FileSystem, Path => FsPath}

import scala.util.Using

/** Byte-level transfers between the NYC TLC website, the local disk and RustFS. */
object Transfer {

  private val BufferSize = 1 << 20 // 1 MiB

  private lazy val http: HttpClient = HttpClient.newBuilder()
    .followRedirects(HttpClient.Redirect.NORMAL)
    .connectTimeout(Duration.ofSeconds(30))
    .build()

  /** Copies everything from `in` to `out` in 1 MiB chunks. Returns the number of bytes copied. */
  def copy(in: InputStream, out: OutputStream): Long = {
    val buffer = new Array[Byte](BufferSize)
    var total = 0L
    var n = in.read(buffer)
    while (n != -1) {
      out.write(buffer, 0, n)
      total += n
      n = in.read(buffer)
    }
    total
  }

  /** Opens a source as a stream: `https://` (NYC TLC) or `file:` (tests). */
  def open(source: String): InputStream = {
    val uri = URI.create(source)
    uri.getScheme match {
      case "file" => Files.newInputStream(LocalPath.of(uri))
      case _ =>
        val request = HttpRequest.newBuilder(uri).timeout(Duration.ofMinutes(10)).GET().build()
        val response = http.send(request, HttpResponse.BodyHandlers.ofInputStream())
        if (response.statusCode() != 200) {
          response.body().close()
          throw new IllegalStateException(
            s"HTTP ${response.statusCode()} for $source (is this month published yet?)")
        }
        response.body()
    }
  }

  /** Step 1: downloads `source` to a local file. Written to a `.part` file first, so an
    * interrupted download never leaves a truncated parquet behind. */
  def downloadToLocal(source: String, target: LocalPath): Long = {
    Files.createDirectories(target.getParent)
    val part = target.resolveSibling(target.getFileName.toString + ".part")
    val bytes = Using.resources(open(source), Files.newOutputStream(part))(copy)
    Files.move(part, target, StandardCopyOption.REPLACE_EXISTING)
    bytes
  }

  /** Step 2: uploads a local file to the target file system (RustFS through S3A). */
  def uploadFile(local: LocalPath, fs: FileSystem, target: FsPath, overwrite: Boolean): Long =
    Using.resource(Files.newInputStream(local))(writeTo(_, fs, target, overwrite))

  /** Step 3: streams `source` straight into the target file system, no local copy. */
  def streamToFs(source: String, fs: FileSystem, target: FsPath, overwrite: Boolean): Long =
    Using.resource(open(source))(writeTo(_, fs, target, overwrite))

  /** Writes `in` to `target`. If anything fails mid-way, the upload is aborted and the
    * target removed: closing an S3A stream normally would publish a truncated file. */
  def writeTo(in: InputStream, fs: FileSystem, target: FsPath, overwrite: Boolean): Long = {
    val out = fs.create(target, overwrite)
    try {
      val bytes = copy(in, out)
      out.close()
      bytes
    } catch {
      case e: Throwable =>
        try out.asInstanceOf[Abortable].abort()
        catch { case _: Throwable => try out.close() catch { case _: Throwable => () } }
        try fs.delete(target, false) catch { case _: Throwable => () }
        throw e
    }
  }
}
