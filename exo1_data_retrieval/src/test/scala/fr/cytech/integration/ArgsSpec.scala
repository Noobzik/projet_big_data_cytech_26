package fr.cytech.integration

import java.time.YearMonth

import org.scalatest.funsuite.AnyFunSuite

/** Ligne de commande, plages de mois et codes de sortie (sans réseau ni Spark). */
class ArgsSpec extends AnyFunSuite {

  private def parse(args: String*): Either[String, Request] = Main.parseArgs(args.toArray)

  private def refused(args: String*): String = {
    val result = parse(args: _*)
    assert(result.isLeft, s"« ${args.mkString(" ")} » aurait dû être refusé")
    val message = result.swap.toOption.get
    assert(message.contains(Main.Usage), "le message d'erreur doit rappeler l'usage")
    message
  }

  test("un mois seul reste accepté (compatibilité avec la boucle de backfill)") {
    assert(parse("direct", "2025-01") == Right(Request(Mode.Direct, Seq(YearMonth.of(2025, 1)))))
    assert(parse("local", "2024-10").map(_.mode) == Right(Mode.Local))
    assert(parse("upload", "2024-10").map(_.mode) == Right(Mode.Upload))
  }

  test("une plage donne tous les mois dans l'ordre, bornes incluses, à cheval sur deux années") {
    val expected = Seq((2024, 10), (2024, 11), (2024, 12), (2025, 1), (2025, 2), (2025, 3)).map { case (y, m) => YearMonth.of(y, m) }
    assert(parse("direct", "--from", "2024-10", "--to", "2025-03") == Right(Request(Mode.Direct, expected)))
  }

  test("les options --from et --to sont acceptées dans les deux ordres") {
    assert(parse("direct", "--to", "2025-03", "--from", "2025-02").map(_.months) ==
      Right(Seq(YearMonth.of(2025, 2), YearMonth.of(2025, 3))))
  }

  test("une plage d'un seul mois est acceptée") {
    assert(parse("direct", "--from", "2025-01", "--to", "2025-01").map(_.months) == Right(Seq(YearMonth.of(2025, 1))))
  }

  test("un mode inconnu est refusé et les modes possibles sont cités") {
    assert(refused("telecharger", "2025-01").contains("local, upload, direct"))
  }

  test("un mois mal formé est refusé, seul ou dans une plage") {
    Seq("2025-13", "2025-1", "janvier").foreach { bad =>
      assert(refused("direct", bad).contains(s"« $bad »"))
      assert(refused("direct", "--from", bad, "--to", "2025-03").contains(s"« $bad »"))
      assert(refused("direct", "--from", "2024-10", "--to", bad).contains(s"« $bad »"))
    }
  }

  test("--from après --to est refusé avec les deux bornes dans le message") {
    val message = refused("direct", "--from", "2025-03", "--to", "2024-10")
    assert(message.contains("2025-03") && message.contains("2024-10"))
  }

  test("une plage incomplète ou mal écrite est refusée") {
    Seq(
      Seq(),
      Seq("direct"),
      Seq("direct", "--from", "2025-01"),
      Seq("direct", "--to", "2025-01"),
      Seq("direct", "--from"),
      Seq("direct", "--from", "2025-01", "--to"),
      Seq("direct", "--from", "2025-01", "--from", "2025-02"),
      Seq("direct", "--from", "2025-01", "--until", "2025-02"),
      Seq("direct", "2025-01", "2025-02"),
      Seq("direct", "--from", "2025-01", "--to", "2025-02", "2025-03")
    ).foreach(args => refused(args: _*))
  }

  test("les mois de monthRange sont consécutifs et bornés") {
    assert(Sources.monthRange(YearMonth.of(2024, 11), YearMonth.of(2025, 2)).map(_.size) == Right(4))
    assert(Sources.monthRange(YearMonth.of(2025, 2), YearMonth.of(2025, 1)).isLeft)
  }

  test("code de sortie 2 pour une erreur d'arguments ou de configuration, sans rien lancer") {
    assert(Main.execute(Array("direct", "--from", "2025-03", "--to", "2024-10"), Map.empty) == Main.ExitUsage)
    assert(Main.execute(Array("telecharger", "2025-01"), Map.empty) == Main.ExitUsage)
    assert(Main.execute(Array("direct", "2025-01"), Map.empty) == Main.ExitUsage)
  }

  test("code de sortie 1 si au moins un mois a échoué, 0 sinon") {
    val jan = YearMonth.of(2025, 1)
    val feb = YearMonth.of(2025, 2)
    assert(Report(Seq(jan, feb), Seq.empty).exitCode == Main.ExitOk)
    assert(Report(Seq(jan), Seq(feb -> "HTTP 404")).exitCode == Main.ExitMonthFailed)
    assert(Report(Seq.empty, Seq(feb -> "HTTP 404")).exitCode == Main.ExitMonthFailed)
  }

  test("le bilan liste les mois réussis et la raison de chaque échec") {
    val summary = Report(Seq(YearMonth.of(2025, 1)), Seq(YearMonth.of(2025, 2) -> "HTTP 404")).summary
    assert(summary.contains("1 mois réussi(s), 1 échoué(s)"))
    assert(summary.contains("2025-01"))
    assert(summary.contains("échec 2025-02 : HTTP 404"))
  }
}
