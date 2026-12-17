# Fare Prediction

Independent UV project for training and inference scripts. M1.1 provides
development tools and runtime checks. M6.2 adds the reader of the cleaned
months, the eligible datasets, the two candidates, and the evaluation script.
Inference and the saved model belong to M6.3.

The training and inference scripts follow the
[prediction specification](../docs/prediction-specification.md). It fixes the target,
the inputs known at pickup, the training, validation, and test months, and the
evaluation protocol. The [model evaluation](../docs/model-evaluation.md) records
the results of M6.2.

Use CPython 3.14.7 and UV 0.12.17. Follow the shared
[Python toolchain guide](../docs/python-toolchain.md) for installation,
verification, and dependency updates.

Run from this directory:

```bash
uv sync --locked
uv run --locked pytest
uv run --locked flake8 .
```

Training and inference must be Python scripts. Document functions with
NumPy-style docstrings. Use `uv run --locked pyment -o numpydoc <script.py>`
to generate a proposed documentation patch. Review and complete its descriptions
before applying it. Pyment does not check documentation quality or run code.

## Modules

| Module | Role |
|---|---|
| `cleaned_months.py` | Reads a cleaned month of interface I9 of the [architecture](../docs/architecture.md#interfaces) after the [four reader checks](../exo2_data_ingestion/README.md#reading-a-cleaned-month), as the reader of the dashboard does, and never writes |
| `datasets.py` | Assigns each row to the month of its local pickup date, counts the rows set aside and the exclusions, reconciles each read, and sorts the eligible trips into internal, inbound, and outbound trips and the refused trips |
| `candidates.py` | Fits the constant baselines and the two candidates, in their preference order, with fixed settings and seed |
| `evaluation.py` | Scores the candidates, describes the larger errors of the served trips, applies the three June decisions, freezes the selection, measures the value of the destination, and runs the July test |
| `train.py` | Runs the evaluation and writes its JSON report |

`cleaned_months.py` is a copy of `exo4_dashboard/cleaned_months.py`, under the
rule [D24](../docs/architecture.md#decisions), and `tests/test_cleaned_months.py`
is a copy of its tests.

## Running the Evaluation

The evaluation needs RustFS and the three certified months. Start RustFS from
the repository root with `docker compose up -d rustfs`, then run from this
directory:

```bash
uv run --locked python train.py
uv run --locked python train.py --report build/other-run.json
```

`cleaned_months.from_environment()` returns the RustFS filesystem and bucket
from `S3_ENDPOINT`, `S3_ACCESS_KEY`, `S3_SECRET_KEY`, and `S3_BUCKET`, with
the local defaults of the [configuration](../docs/architecture.md#configuration).
The months are fixed by the specification, so the script reads no
`TAXI_MONTHS`.

The script reads the May and June partitions, applies the June decisions, and
freezes the selection. Only then does the July test read May and June again.
It requires the same May and June receipts as the frozen selection before it
refits the frozen model on the same May trips and before it opens July, which
it reads last. A month that is not certified, a read that does not reconcile, a
partition that changes while it is read, or a May or June receipt that changes
before the July test raises an exception, and the script ends with exit status 1
without a report.

The report, `build/m6-2-evaluation.json` by default, holds the versions, the
receipts, the counts of each read and each dataset, the settings and the
baselines, the scores and outcomes of each June step, the frozen selection, the
value of the destination, the July scores and coverages, and the larger errors
of the served trips of each candidate in June and of the frozen model in July.
`build/` is ignored by Git. The script saves no model. The script prints the
selection, the July scores, and the path of the report. An undefined July score
is printed `n/a`.

On 17 December 2026, a run took 86 seconds, with a maximum resident set size of
4.02 GB, and a second run gave the same report apart from `runDate` and
`runSeconds`.

## Tests

The tests use local files only, except those of `tests/test_live.py`.
`tests/conftest.py` publishes small certified months in a temporary directory.

| File | Checks |
|---|---|
| `tests/test_cleaned_months.py` | The reader, as in the dashboard |
| `tests/test_datasets.py` | Month assignment by local pickup date, rows set aside, the wall-clock hour, weekday, and date, each exclusion, the unknown passenger count, zone categories and the first refusal reason, reconciliation, the six columns read, and a receipt that changes during a read |
| `tests/test_candidates.py` | Features of each version, the fixed preference order and seeds, inputs outside the features never read, the unknown passenger count, an empty estimate for no trip, repeatable fits, cross-fitted target encoding, the back-off of the zone-pair mean, and the baselines |
| `tests/test_evaluation.py` | Metrics, the larger errors with and without trips, coverage, the criteria of each June step at their boundaries, a Step 1 group without trips, an enabled direction without trips, the selection rules, the freeze with its receipts, the value of the destination, and the inputs of the July test |
| `tests/test_train.py` | The order of the reads around the freeze, the refit before the July read, the July pickups of the three partitions among the scored trips, a strict JSON report, the May baselines, the summary with an undefined score, a May or June month republished before the July test, and May trips that change before it |
| `tests/test_live.py` | The three certified months on RustFS, their pickups per month, the 68 pickups outside May to July, and their 11,458,193 rows |
| `tests/test_toolchain.py` | The runtime and the development tools |

The tests of `tests/test_live.py` carry the marker `live`, which
`uv run --locked pytest` excludes. With RustFS and the three certified months
in place, run from this directory:

```bash
uv run --locked pytest -m live
```

On 17 December 2026, `uv run --locked pytest` passed 174 tests and deselected
the 2 live tests, which then passed with `-m live` in 1.57 seconds.
