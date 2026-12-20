# Fare Prediction

Independent UV project for training and inference scripts. M1.1 provides
development tools and runtime checks. M6.2 adds the reader of the cleaned
months, the eligible datasets, the two candidates, and the evaluation script.
M6.3 adds the saved model and the inference script. M7.2 adds an optional
interactive page.

The training and inference scripts follow the
[prediction specification](../docs/prediction-specification.md). It fixes the target,
the inputs known at pickup, the training, validation, and test months, and the
evaluation protocol. The [model evaluation](../docs/model-evaluation.md) records
the results of M6.2.

[![Model persistence and fare inference in two paths that meet only at the saved model. 1. Training refits the gradient_boosting model frozen in June on 4,050,919 certified May trips, scores it once on July with an RMSE of 10.0389 USD, which misses the 10 USD target, writes the report, and then saves that same instance without a second fit. 2. models/fare-v1.zip holds model.pkl and manifest.json and is published atomically. 3. Offline, predict.py reads request.json as strict JSON with only the four request fields and exits with status 2 otherwise, then loads the artifact after checking its manifest, versions, and model.pkl digest, and exits with status 1 if a check fails. 4. inference.py returns the first of eight refusal reasons or builds the model inputs, and predict.py prints the refusal or the total_amount estimate in USD with exit status 0, without RustFS, PostgreSQL, or Spark.](../docs/diagrams/m6-3-model-inference.svg)](../docs/diagrams/m6-3-model-inference.svg)

[Editable Excalidraw source](../docs/diagrams/m6-3-model-inference.excalidraw).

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
| `datasets.py` | Assigns each row to the month of its local pickup date, counts the rows set aside and the exclusions, reconciles each read, and sorts the eligible trips into internal, inbound, and outbound trips and the refused trips, with the zone rules that inference applies to a request |
| `candidates.py` | Fits the constant baselines and the two candidates, in their preference order, with fixed settings and seed |
| `evaluation.py` | Scores the candidates, describes the larger errors of the served trips, applies the three June decisions, freezes the selection, measures the value of the destination, and runs the July test, which returns the model that it scored |
| `train.py` | Runs the evaluation, writes its JSON report, and saves the model that July scored with `--save-model` |
| `artifacts.py` | Saves a tested model as the artifact of interface I10 after loading it back, and loads an artifact only after checking its members, its manifest, its runtime versions, and its digest |
| `strict_json.py` | Decodes JSON text strictly, without `NaN`, `Infinity`, `-Infinity`, or a name repeated in one object, for the request and for the manifest |
| `inference.py` | Decodes one request as strict JSON, checks that it is a request, applies the request rules of the specification, and returns an estimate or the first refusal reason |
| `predict.py` | Reads and checks one request file, then loads the saved model, and prints the result as one JSON line |
| `app.py` | Shows the versioned model and its July scores, builds one request from a form, and shows the estimate or the refusal reason of `inference.estimate` |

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
uv run --locked python train.py --save-model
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
`build/` is ignored by Git. The script prints the selection, the July scores,
and the path of the report. An undefined July score is printed `n/a`.

Without `--save-model`, the script saves no model. With it, the script also
saves the model that the July test fitted and scored, at `build/fare-v1.zip`
or at the path given after the option. It fits no second model. When
`--report` and `--save-model` name the same file, through equal paths or a
symbolic or hard link, the script exits with status 2 before it reads any data.
Two spellings that a disk treats as one new file, by case or Unicode
normalization, are detected only after the report is written. The script then
exits with status 2, keeps the report, and writes no archive.
It writes the report first, then the [saved model](#saved-model), and then
prints a fourth line with the path of the artifact. A run that stops before the
save leaves an earlier artifact as it was. A publication that fails ends the
script with exit status 1 after the report is written, and it also leaves an
earlier artifact as it was. The repository versions the artifact at
`models/fare-v1.zip`, which a run replaces only when given that path, as in
`--save-model models/fare-v1.zip`.

On 17 December 2026, a run took 86 seconds, with a maximum resident set size of
4.02 GB, and a second run gave the same report apart from `runDate` and
`runSeconds`. On 18 December 2026, on macOS ARM64, a run with `--save-model`
took 93 seconds up to its report and 94.6 seconds for the whole command, save
included, with a maximum resident set size of 4.06 GB. Its report was the same
as that of 17 December apart from `runDate` and `runSeconds`, and its artifact
is 2.8 MB. The versioned artifact comes from a run of 18 December 2026 at
23:15:50 UTC, which gave the same selection and July scores.

## Saved Model

The artifact is interface I10 of the
[architecture](../docs/architecture.md#interfaces). It is one ZIP archive with
exactly two members. `model.pkl` holds the pickled model, with its fitted
encoder or its learned tables. `manifest.json` describes the model and the run
that tested it:

| Field | Content |
|---|---|
| `formatVersion` | `1`, the version of this layout |
| `target`, `currency` | `total_amount` and `USD` |
| `selection` | The frozen selection as the report records it, with the candidate, the passenger count, the enabled directions, the training month, categories, and trips, the features, the settings, and the baselines |
| `model` | The features of the fitted model and, for gradient boosting, its boosting iterations |
| `versions` | The versions of Python, NumPy, PyArrow, and scikit-learn that saved the model |
| `inputs` | The contract version, source SHA-256, and lookup SHA-256 of the May and June receipts frozen with the selection |
| `evaluation` | The `task` and `runDate` of the report, and the overall July `servedTrips`, `rmse`, `mae`, and `r2` |
| `modelSha256` | The SHA-256 of `model.pkl` |

`artifacts.publish` writes the artifact under a temporary name beside the
destination and loads it back with the checks below. The loaded model must give
the same estimates as the model in memory on a fixed probe of 4,240 inputs. The
probe gives each input a distinct pair of zones and puts every zone key at both
ends. It covers every hour of every weekday and the passenger counts 0 to 3 and
unknown. Only then does `os.replace` put the artifact at the destination in one
step. The published file has mode 0600, so only its owner can read or write it.
A failure removes the temporary file and leaves the destination as it was. A
process killed during the save, by SIGKILL, SIGTERM, or a power cut, can leave
a temporary file beside the destination, named `.fare-v1.zip.<random>.tmp` for
the default path. That file can be deleted, and the destination stays as it
was.

`artifacts.load` checks the artifact before it unpickles the model. The file
must be a readable ZIP archive that holds exactly the two members, each once.
Both members are stored without compression, and a compressed member is
refused before any member is read. An encrypted or damaged member is refused
too. The manifest must be strict JSON with the fields above. Its `target`
must be `total_amount`, its `currency` must be `USD`, and its candidate must be
known. Its directions must be known and listed once each. They must also agree
with the training categories, which are the three categories when a direction
is enabled and `internal` alone otherwise. Its format version must be 1, and
its runtime versions must equal those of the running code. `model.pkl`
must match the digest `modelSha256`. Only then is the model unpickled. Its
class and its use of the passenger count must match the selection of the
manifest, and its description must equal the `model` field. An artifact
therefore loads only with the versions that saved it, which are the pinned
versions of Python, NumPy, PyArrow, and scikit-learn.

Unpickling executes code, so load an artifact only from a trusted source. The
digest detects a damaged `model.pkl`. It does not detect an archive whose two
members were both replaced. No digest covers `manifest.json`, so an edit of the
manifest that stays consistent, such as directions and training categories
changed together, is not detected.

## Inference

Inference needs only the saved model, which the repository versions at
`models/fare-v1.zip`, so a clone runs `predict.py` without RustFS or a
training run. `uv run --locked python train.py --save-model models/fare-v1.zip`
regenerates it from RustFS and the three certified months. A run with
`--save-model` alone writes `build/fare-v1.zip`, which
`predict.py --model build/fare-v1.zip` loads. Run from this directory:

```bash
uv run --locked python predict.py --input examples/internal.json
uv run --locked python predict.py --input examples/refused.json --model models/fare-v1.zip
```

`--model` names the artifact to load. Its default, `models/fare-v1.zip`, is
relative to the current directory, so run from this directory or pass
`--model`. The input is one JSON request, as in `examples/internal.json`:

```json
{
    "pickup_datetime": "2026-07-14T18:30:00",
    "pickup_zone": 161,
    "destination_zone": 132,
    "passenger_count": 2
}
```

The [request rules](../docs/prediction-specification.md#which-requests-receive-an-estimate)
and the [passenger count rule](../docs/prediction-specification.md#inputs-known-at-pickup)
of the specification apply to the four fields:

| Field | Requirement | Rule |
|---|---|---|
| `pickup_datetime` | Required | New York wall-clock time written `YYYY-MM-DDTHH:MM[:SS[.ffffff]]`, without an offset, which must match exactly one instant in `America/New_York` |
| `pickup_zone` | Required | Integer key of the zone lookup, from 1 to 265 |
| `destination_zone` | Required | Integer key of the zone lookup, from 1 to 265 |
| `passenger_count` | Optional | Integer of 0 or more. An absent field or `null` means an unknown count |

The command prints one JSON line, which for `examples/internal.json` is:

```json
{"status": "estimated", "estimate_usd": 98.36, "reason": null}
```

The three keys hold the status, the amount in US dollars, and the refusal
reason, which is `null` for an estimate. On 18 December 2026, on macOS ARM64,
`.venv/bin/python predict.py` took 1.7 seconds on this example, with a maximum
resident set size of 0.20 GB. The first `uv run` of the command in a new
environment took 29 seconds.
`examples/refused.json` asks for a trip to zone 265, and the frozen selection
enables no direction, so it prints:

```json
{"status": "refused", "estimate_usd": null, "reason": "outbound_disabled"}
```

A refused request takes the first reason that applies, in this order:

| Order | Reason | When |
|---:|---|---|
| 1 | `missing_zone_key` | A zone field is absent or `null` |
| 2 | `unmatched_zone_key` | A zone value is not an integer key of the lookup, such as `266`, `161.0`, `"161"`, or `true` |
| 3 | `zone_264` | Either end is 264, the Unknown zone |
| 4 | `zone_265_both_ends` | Both ends are 265, Outside of NYC |
| 5 | `invalid_pickup_datetime` | The pickup is absent, not written as above, not a real date and time, or skipped or repeated by a clock change |
| 6 | `invalid_passenger_count` | The count is present, not `null`, and not an integer of 0 or more, such as `-1`, `2.0`, `"2"`, or `true` |
| 7 | `inbound_disabled` | Pickup 265 and an identified destination, while the saved selection does not enable inbound trips |
| 8 | `outbound_disabled` | An identified pickup and destination 265, while the saved selection does not enable outbound trips |

The count has no business limit, but the models read it as a 64-bit float. A
count that does not convert to a finite 64-bit float is therefore refused with
`invalid_passenger_count`, and the first refused integer is `2**1024 - 2**970`,
about 1.8e308. An integer literal too long for Python to convert, beyond 4,300
digits, is refused by its field with exit status 0, as `unmatched_zone_key` for
a zone and `invalid_passenger_count` for the count.

| Exit status | Meaning |
|---:|---|
| 0 | The request was handled, with an estimate or a refusal |
| 1 | The artifact is missing, damaged, or incompatible, or no time zone data holds `America/New_York` for a pickup date and time that passed its other checks |
| 2 | The command line is not valid, the input file cannot be read as UTF-8 text or is not strict JSON, or the document is not a request |

`predict.py` checks the command line, then the input, and only then loads the
artifact. Strict JSON refuses `NaN`, `Infinity`, `-Infinity`, a name repeated
in one object, and a document nested too deeply. An input that is not strict
JSON, or a document that is not a request, exits with status 2 whatever the
artifact. A request, even `{}`, exits with status 1 when the artifact is
missing. With a valid artifact, it receives an estimate or the first refusal
reason that applies.

Each run handles one request. Standard output holds only the result, and every
message goes to standard error. `predict.py` rounds `estimate_usd` to the cent
for display, while `inference.estimate` returns it unrounded. No estimate is
clamped, so the frozen model can return a negative amount. One of the 3,487,800
July estimates is negative. A trip from zone 214 to zone 214, picked up on
Sunday 5 July 2026 between 21:00 and 22:00, receives `-2.12` USD, while its
recorded total is 7.91 USD. On the full grid of internal requests, 263 by 263
zones by the 168 hours of the week, 10 estimates are negative. A refusal never
falls back to an amount.

The enabled directions come from the manifest of the artifact. The pickup date
is not limited to May to July 2026, because the models read only the hour and
the weekday of the pickup. A document that is not a JSON object, or an object
with any other field, is not a request, so an outcome such as `total_amount`
can never enter. A zone key or a passenger count is never converted. When the
saved selection does not keep the passenger count, a valid count changes no
estimate, and an invalid count is still refused.

Inference needs no RustFS, PostgreSQL, Spark, Docker, or network, and it fits
no model. The New York time zone rules come from the system time zone database
through `zoneinfo` or, when it lacks them, from the `tzdata` package, a locked
runtime dependency. They are read at the first check of a pickup date, so
`train.py` does not depend on them. When no source holds `America/New_York`,
`predict.py` exits with status 1 for a request whose pickup date and time
passed its other checks.

On 18 December 2026, the saved model, loaded in a new process without a
connection, gave the same 3,487,800 July estimates as the model in memory. The
request rules, applied to a request built from each of the 3,515,364 eligible
July trips, served 3,487,800 and refused 27,564, as the
[model evaluation](../docs/model-evaluation.md#july-test) records. The last
test of `tests/test_live.py` repeats this check on the versioned model and
requires the July scores of its manifest.

## Interactive Page

[![M7.2 interactive prediction page, offline. 1. A Streamlit form on 127.0.0.1:8502 reads the pickup date and New York wall-clock time to the minute, the pickup and destination zone keys from 1 to 265 without names, and a passenger count, either typed text sent without conversion or unknown, and accepts no upload and no path. 2. app.py builds a request with exactly the four fields of inference.FIELDS and passes it to inference.estimate with the model and the directions of models/fare-v1.zip, which artifacts.load checks beside the page and st.cache_resource keeps by the SHA-256 of the archive, as predict.py does. 3. The page shows the estimate rounded to the cent, 98.36 USD for the internal example, the refusal reason without an amount, or an error without an amount, beside the candidate and the July scores of the manifest, with an RMSE of 10.0389 USD that misses the 10 USD target, no enabled direction, and a passenger count that changes no estimate. The form can produce six of the eight refusal reasons, and predict.py and its tests cover the other two, missing_zone_key and unmatched_zone_key.](../docs/diagrams/m7-2-prediction-interface.svg)](../docs/diagrams/m7-2-prediction-interface.svg)

[Editable Excalidraw source](../docs/diagrams/m7-2-prediction-interface.excalidraw).

The optional page of M7.2, `app.py`, estimates one request with the versioned
model from a Streamlit form. Like `predict.py`, it needs only
`models/fare-v1.zip`, and no RustFS, PostgreSQL, Spark, network, or environment
variable. Run from this directory:

```bash
uv run --locked streamlit run app.py --server.port 8502 --server.address 127.0.0.1 --server.headless true --browser.gatherUsageStats false
```

The page is at <http://127.0.0.1:8502>. Port 8501 is the default port of the
dashboard, and the address keeps the page on the local machine.
`--server.headless true` skips the optional email question of a first run and
opens no browser, and `--browser.gatherUsageStats false` stops the usage
statistics that Streamlit sends when a browser opens the page.

The page shows the candidate of the manifest and its July RMSE, MAE, R², and
served trips, all read in `manifest.json`. It states whether the RMSE meets the
target of an RMSE below 10 USD, which the versioned model misses with
10.0389 USD. It also states which directions with zone 265 the selection
enables, none for the versioned model, and that a valid passenger count changes
no estimate when the selection does not keep the count.

A score that is `null` in the manifest is shown as `n/a`, and the form still
works. `evaluation.scores` gives `null` for the three scores when no trip is
served, and for R² alone with fewer than two trips or equal recorded totals.
When the RMSE is `null`, the page says that the target of an RMSE below 10 USD
is not assessed.

The form reads the four fields of a request:

- The pickup date and the pickup time, to the minute, are sent as
  `YYYY-MM-DDTHH:MM:SS`, a New York wall-clock time without an offset, which is
  never converted. The date picker covers 14 July 2016 to 14 July 2036, the
  default range of `st.date_input` around the default date.
- The pickup and destination zones are the keys 1 to 265 of
  `datasets.ZONE_KEYS`, without names. The names are in the zone lookup on
  RustFS or in the ignored `data/reference/`, so showing them would add a data
  source to the page.
- The passenger count is a text field, because a number field of the browser
  converts the typed text before the page sees it, `3.5` to 3, `2.0` to 2, and
  `1e2` to 1. A text that `inference.decode` reads as a JSON integer, such as
  `0` or `7`, is sent as a Python integer. Any other text is sent exactly as
  typed, as a string. The box **Unknown passenger count** is the only way to
  send `null`.

The page builds a request with exactly the four fields of `inference.FIELDS`,
with Python integers for the zones, and passes it to `inference.estimate` with
the directions of the manifest, as `predict.py` does. It applies no request
rule of its own. It shows the estimate rounded to the cent, as `predict.py`
prints it, or the refusal reason without an amount. It then shows the request
that it passed as JSON text, so an integer above `2**53` keeps its exact
digits. Its default request is the one of `examples/internal.json`, which
receives 98.36 USD, the output of `predict.py`.

The form can produce six of the eight refusal reasons:

| Reason | Form input |
|---|---|
| `zone_264` | Zone 264 at either end |
| `zone_265_both_ends` | Zone 265 at both ends |
| `invalid_pickup_datetime` | A time repeated or skipped by a clock change, such as 2026-11-01 01:30 or 2026-03-08 02:30 |
| `invalid_passenger_count` | A typed count that is not a JSON integer of 0 or more, such as `3.5`, `2.0`, `1e2`, `-1`, or an empty field |
| `inbound_disabled` | Pickup 265 and a destination from 1 to 263 |
| `outbound_disabled` | A pickup from 1 to 263 and destination 265 |

`missing_zone_key` and `unmatched_zone_key` cannot come from the form, because
each zone is a key of the lookup. `predict.py` and its tests cover them.

`st.cache_resource` keeps one loaded model, keyed by the SHA-256 of the
archive, which each run of the page reads again. An interaction or a reload
reuses the model while the bytes are the same, and changed bytes load the
archive again. A model whose archive changed during its load is not kept.
Streamlit caches no exception, so a failed load runs again at the next
interaction or reload.

A missing, damaged, or incompatible archive shows `The saved model cannot be
loaded:` with the message of `artifacts.load`. `artifacts.load` does not check
the content of the `evaluation` block of the manifest, so the page checks it
after the load. The block must hold the three scores, each a finite number or
`null`, and the served trips, an integer of 0 or more. Any other block shows
the same error with a message that names `manifest.json`. The page then shows
no form and caches nothing. Without time zone data for a pickup date and time
that passed its other checks, the page shows
`No time zone data holds America/New_York.` None of these errors shows an
amount or a traceback.

The page loads only `models/fare-v1.zip` in the directory of `app.py`,
whatever the current directory, and only through `artifacts.load`, with every
check of the [saved model](#saved-model). It has no upload and no path field,
because unpickling executes code.

The screenshots show the page on 20 December 2026:
[the internal example](../docs/screenshots/m7-2-estimate.png), estimated at
98.36 USD, and [the same request to zone 265](../docs/screenshots/m7-2-refusal.png),
refused with `outbound_disabled`. `tests/test_app.py` runs the page in
`streamlit.testing.v1.AppTest` with the versioned model. Streamlit puts the
directory of `app.py` on the import path.

## Tests

The tests use local files only, except those of `tests/test_live.py`.
`tests/conftest.py` publishes small certified months in a temporary directory.

| File | Checks |
|---|---|
| `tests/test_cleaned_months.py` | The reader, as in the dashboard |
| `tests/test_datasets.py` | Month assignment by local pickup date, rows set aside, the wall-clock hour, weekday, and date, each exclusion, the unknown passenger count, zone categories and the first refusal reason, reconciliation, the six columns read, and a receipt that changes during a read |
| `tests/test_candidates.py` | Features of each version, the fixed preference order and seeds, inputs outside the features never read, the unknown passenger count, an empty estimate for no trip, repeatable fits, cross-fitted target encoding, the back-off of the zone-pair mean, and the baselines |
| `tests/test_evaluation.py` | Metrics, the larger errors with and without trips, coverage, the criteria of each June step at their boundaries, a Step 1 group without trips, an enabled direction without trips, the selection rules, the freeze with its receipts, the value of the destination, and the inputs of the July test |
| `tests/test_train.py` | The order of the reads around the freeze, the refit before the July read, the July pickups of the three partitions among the scored trips, a strict JSON report, the May baselines, the summary with an undefined score, a May or June month republished before the July test, May trips that change before it, the saved model, which is the instance that July scored, with a manifest that matches the report and no extra fit, a stopped July test that saves nothing and keeps an earlier artifact, a report and a model that name the same file, refused before any read or once the report exists, a failed publication that keeps the report and an earlier artifact, a save without a path that writes `build/fare-v1.zip` and keeps the versioned model, and the help without a time zone database |
| `tests/test_artifacts.py` | The same estimates after loading for each candidate with and without the count, the manifest fields, the probe, its distinct pairs of zones, each damaged archive or manifest refused before any code of the model runs, a repeated member, a model that does not unpickle or disagrees with its manifest, an estimate one unit in the last place away that publishes nothing, the archive synced beside its destination before the replacement, its mode 0600, and a failed or interrupted publication that keeps an earlier artifact or leaves none |
| `tests/test_inference.py` | A valid request and its inputs, each refusal reason in its order, zone keys and counts never converted, malformed, skipped, and repeated pickup times, the directions of the selection, documents that are not requests, strict JSON, integers too long to convert, the largest count that a 64-bit float holds, the clock changes with only the `tzdata` package, inputs without an outcome, and the same inputs and groups as the historical trips |
| `tests/test_predict.py` | The command in new processes without a connection or a fit, the estimate of the internal example equal to the one in memory, the refused example, both examples on the versioned artifact, the directions of the artifact, a document checked before the model, missing time zone data, and exit statuses 1 and 2 with one message and nothing printed |
| `tests/test_app.py` | The page in `AppTest` without a connection, a fit, or a training module: the internal example equal to `inference.estimate` and to `predict.py`, the four fields with Python integers for the zones, each zone refusal, the repeated and skipped clock times, decimal, exponent, negative, empty, and text counts refused without conversion, typed integers sent exactly up to the largest count that a 64-bit float holds, the order of reasons with an invalid count, the unknown count, undefined scores shown as `n/a` without blocking the estimate, a missing, damaged, or incompatible archive, a manifest without usable scores, and missing time zone data shown as an error, a failed load not cached, a load that failed on unchanged bytes run again, changed bytes loaded again, an archive changed during its load not kept, the archive found beside the page, no upload and no path, and the facts of the manifest |
| `tests/test_live.py` | The three certified months on RustFS, their pickups per month, the 68 pickups outside May to July, their 11,458,193 rows, the zone lookup of the reference snapshot, whose keys are those of inference and whose SHA-256 is that of the May receipt, and the versioned model on every eligible July trip, with the July refusals by reason, the internal trips served with their own inputs, the July scores of its manifest, and its one negative estimate |
| `tests/test_toolchain.py` | The runtime and the development tools |

The tests of `tests/test_live.py` carry the marker `live`, which
`uv run --locked pytest` excludes. With RustFS, the three certified months, and
the reference snapshot of M2.3 in place, run from this directory:

```bash
uv run --locked pytest -m live
```

On 20 December 2026, `uv run --locked pytest` passed 533 tests and deselected
the 4 live tests. The 4 live tests passed with `-m live` on 19 December 2026,
before M7.2 added Streamlit, in 109.89 seconds, of which the July check of the
versioned model took 84.95 seconds. M7.2 changes none of the locked versions
that they load.
