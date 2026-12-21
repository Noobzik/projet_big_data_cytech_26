package fr.cytech.integration

import java.io.{InputStream, OutputStream}
import java.net.URI
import java.nio.file.{Files, Path, StandardCopyOption}

import org.apache.hadoop.fs.{FSDataOutputStream, FileSystem, Path => LakePath}

import scala.util.Using

/** Byte-for-byte copies: the raw zone keeps every file exactly as published. */
object Transfer {

  private val ChunkSize = 1024 * 1024

  /** Opens an `https:` or `file:` URL. */
  def open(url: String): InputStream = {
    val connection = URI.create(url).toURL.openConnection()
    connection.setConnectTimeout(30 * 1000)
    connection.setReadTimeout(60 * 1000)
    connection.getInputStream
  }

  def copy(in: InputStream, out: OutputStream): Long = {
    val chunk = new Array[Byte](ChunkSize)
    var total = 0L
    var read  = in.read(chunk)

    while (read != -1) {
      out.write(chunk, 0, read)
      total += read
      read = in.read(chunk)
    }
    total
  }

  /** Downloads to a `.part` file, renamed only once complete. */
  def download(url: String, target: Path): Long = {
    Files.createDirectories(target.getParent)
    val part = target.resolveSibling(s"${target.getFileName}.part")

    val bytes = Using.resources(open(url), Files.newOutputStream(part))(copy)
    Files.move(part, target, StandardCopyOption.REPLACE_EXISTING)
    bytes
  }

  /** Writes to a Hadoop file system (RustFS through S3A). On failure nothing is left behind,
    * because closing an interrupted S3A stream would publish a truncated file. */
  def write(in: InputStream, fs: FileSystem, target: LakePath): Long = {
    val out = fs.create(target, true)

    try {
      val bytes = copy(in, out)
      out.close()
      bytes
    } catch {
      case error: Exception =>
        cancel(out)
        fs.delete(target, false)
        throw error
    }
  }

  private def cancel(out: FSDataOutputStream): Unit =
    try out.abort()
    catch { case _: UnsupportedOperationException => out.close() }
}
