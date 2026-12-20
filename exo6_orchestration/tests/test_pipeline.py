"""Tests unitaires de l'orchestration, sans services externes."""

from datetime import date
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dags"))
from nyc_pipeline_utils import (  # noqa: E402
    month_bounds, parse_collection, parse_ingestion, postgres_command,
    run_command, select_month, spark_command, validate_month, verify_postgres,
)

LOG = """Lignes lues : 2964624
Lignes valides : 2724055
Lignes rejetées : 240569 (8.1 %)
Branche 1 OK : s3a://nyc-clean/yellow_tripdata_2024-01.parquet contient 2724055 courses conformes, autant que de lignes valides
Branche 2 OK : fait_course contient 2724055 courses pour 2024-01"""


class PipelineTests(unittest.TestCase):
    def test_month(self):
        self.assertEqual(validate_month("2024-01"), "2024-01")

    def test_invalid_month(self):
        for invalid in ("2024-13", "2024-1", "2024-01;echo x", None, "2000-01"):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                validate_month(invalid)

    def test_manual(self):
        self.assertEqual(select_month("2024-01", date(2026, 12, 15), "2024-02"), "2024-01")

    def test_default(self):
        self.assertEqual(select_month(None, None, "2024-01"), "2024-01")

    def test_schedule(self):
        self.assertEqual(select_month(None, date(2026, 12, 15), "2024-01"), "2026-09")
        self.assertEqual(select_month(None, date(2027, 1, 15), "2024-01"), "2026-10")

    def test_leap_year(self):
        self.assertEqual(month_bounds("2024-02"), (20240201, 20240229, 29))

    def test_spark_commands(self):
        with patch.dict(os.environ, {"PROJECT_CONTAINER_ROOT": "/workspace"}):
            self.assertEqual(spark_command("exo1", "2024-01"), [
                "docker", "exec", "spark-master", "bash", "/workspace/scripts/submit-spark.sh",
                "exo1", "2024-01", "--direct"])
            self.assertEqual(spark_command("exo2", "2024-01")[-2:], ["exo2", "2024-01"])

    def test_collection(self):
        self.assertEqual(parse_collection("OK : s3a://nyc-raw/a.parquet contient 2964624 courses"), 2964624)

    def test_empty_collection(self):
        with self.assertRaises(ValueError):
            parse_collection("OK : s3a://nyc-raw/a.parquet contient 0 courses")

    def test_ingestion(self):
        counts = parse_ingestion(LOG, 2964624)
        self.assertEqual(counts["clean"], 2724055)
        self.assertEqual(counts["warehouse"], 2724055)

    def test_ingestion_mismatch(self):
        with self.assertRaises(ValueError):
            parse_ingestion(LOG.replace("fait_course contient 2724055", "fait_course contient 1"), 2964624)

    def test_wrong_raw(self):
        with self.assertRaises(ValueError):
            parse_ingestion(LOG, 1)

    def test_missing_metric(self):
        with self.assertRaises(ValueError):
            parse_ingestion(LOG.split("Branche 2 OK")[0], 2964624)

    def test_postgres_query(self):
        self.assertIn("BETWEEN 20240101 AND 20240131", postgres_command("2024-01")[-1])

    def test_postgres(self):
        self.assertEqual(verify_postgres("2724055|31", "2024-01", 2724055),
                         {"postgres_facts": 2724055, "active_days": 31})

    def test_postgres_mismatch(self):
        for output in ("1|31", "2724055|32", "not a result"):
            with self.subTest(output=output), self.assertRaises(ValueError):
                verify_postgres(output, "2024-01", 2724055)

    def test_exit_success(self):
        log, seconds = run_command([sys.executable, "-c", "print('ok')"])
        self.assertEqual(log, "ok")
        self.assertGreaterEqual(seconds, 0)

    def test_exit_failure(self):
        with self.assertRaises(RuntimeError):
            run_command([sys.executable, "-c", "raise SystemExit(4)"])


if __name__ == "__main__":
    unittest.main()
