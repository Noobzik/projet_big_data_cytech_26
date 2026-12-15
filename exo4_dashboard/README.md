# Dashboard

Independent UV project for the dashboard and exploratory Marimo notebooks.
M1.1 provides development tools and a notebook smoke check. M5.1 adds the reader
of the cleaned months and the notebook that selects the dashboard indicators.
Dashboard features and warehouse access are not implemented yet.

Use CPython 3.14.7 and UV 0.12.17. Follow the shared
[Python toolchain guide](../docs/python-toolchain.md) for installation,
verification, and dependency updates.

Run from this directory:

```bash
uv sync --locked
uv run --locked pytest
uv run --locked flake8 .
uv run --locked marimo check notebooks/cleaned_exploration.py notebooks/toolchain_smoke.py
uv run --locked marimo edit notebooks/toolchain_smoke.py
```

The notebook generates ten integers and displays their count and sum. It uses
this project's environment and lockfile, without separate notebook dependency
metadata. Use Marimo for future exploratory notebooks, in `notebooks/`.

## Reading a Cleaned Month

`cleaned_months.py` reads the cleaned Parquet of interface I9 of the
[architecture](../docs/architecture.md#interfaces) and never writes.
`certified(month, filesystem, bucket)` applies the
[four reader checks](../exo2_data_ingestion/README.md#reading-a-cleaned-month)
to a month written `YYYY-MM` and returns its publication receipt. The receipt
must list at least one file, each with a string `key` and a `bytes` size above 0,
and `rows.accepted` and `cleaned.rows` must be integers of at least 0. A month
without rows stays usable: its receipt lists one Parquet file with the schema and no
row, and `read_month` returns the requested columns without a row.
`read_month(month, filesystem, bucket, columns=None)` reads only the files that
the receipt lists, adds `source_month` from the partition path, applies the
checks again, and requires the same receipt. A missing marker raises
`FileNotFoundError`, and every other failure raises `ValueError`.
`from_environment()` returns the RustFS filesystem and bucket from `S3_ENDPOINT`,
`S3_ACCESS_KEY`, `S3_SECRET_KEY`, and `S3_BUCKET`, with the local defaults of
the [configuration](../docs/architecture.md#configuration). `pyproject.toml`
puts this directory on the import path of pytest and Marimo, so tests and
notebooks import the module as `cleaned_months`. The tests use local files only.

## Exploring the Cleaned Months

`notebooks/cleaned_exploration.py` needs RustFS and the three certified months.
Start RustFS from the repository root with `docker compose up -d rustfs`, then
run from this directory:

```bash
uv run --locked marimo edit notebooks/cleaned_exploration.py
uv run --locked marimo export html notebooks/cleaned_exploration.py -o build/cleaned_exploration.html
```

The notebook certifies the three months, reconciles their rows with recorded
values, and profiles the business questions BQ1 to BQ12. A failed read stops it
with the exception of the reader. A reconciliation difference raises one
`ValueError` that lists every difference, and no profile runs. A profile value
that differs from its reference value raises `ValueError`. The export then ends
with exit status 1. The
[dashboard indicator catalog](../docs/dashboard-indicators.md) records the
indicators that it selects and their reference values. Exported HTML stays in
`build/`, which Git ignores.

On 15 December 2026, `pytest` passed 68 tests on local files: 63 of the reader,
3 of the notebook, and 2 of the toolchain. The export ended with exit status 0
after 16.14 seconds, with a maximum resident set size of 1.55 GB, and with exit
status 1 when `S3_BUCKET` named a missing bucket. The
[verification](../docs/dashboard-indicators.md#verification) of the catalog
records the versions and the reconciliation.
