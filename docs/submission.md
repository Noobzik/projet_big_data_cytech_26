# Submission Package

This document records roadmap task [M8.3](roadmap.md#m8-final-delivery). It defines the
submission of the project, which is the GitHub repository, the source ZIP, and the deposit on
Teams. It gives the commands that build and check the ZIP, and the steps that follow the merge.
The deadline is **Monday 21 December 2026 at 06:00**, and each started hour of delay costs
5 points.

## Requirements

| Source | Asks for |
|---|---|
| [Course instructions](instructions/README.md) | A pull request to `main`, then the report and the zipped source code on Teams |
| [Assignment](instructions/instructions.pdf) | A link to the GitHub project, and a mini-report on the five exercises with dashboard screenshots, by email and in `docs/` |

The package covers both documents. The report is versioned in `docs/`, deposited on Teams with
the ZIP, and sent by email with the link.

## Contents

| Part | Content |
|---|---|
| Repository | The public repository <https://github.com/mcrayssac/ING3_IAA_GB_BD>, where every task reached `main` through a pull request |
| Submitted state | The merge commit of the final pull request on `main`, from branch `chore/submission-readiness`, marked by the annotated tag `submission` |
| Report | [`docs/report/report.pdf`](report/report.pdf), the final report of M8.2, 18 pages |
| Source ZIP | `ING3_IAA_GB_BD.zip`, built from the tag, with the tracked files of the submitted state in one folder `ING3_IAA_GB_BD/` |

The tag fixes the submitted state, so the link and the ZIP show the same files even if `main`
changes after the deadline.

## Source ZIP

`git archive` builds the ZIP from a commit, so it holds the files that Git tracks and nothing
from a working copy. A ZIP of the repository folder would add `.env` with its password, the trip
files of `data/`, and the build outputs, virtual environments, caches, and tool folders that Git
ignores.

The ZIP holds no trip data. [Exercise 1](../exo1_data_retrieval/README.md) downloads the three
monthly files, and the [source catalog](data-sources.md) gives their checksums. The ZIP holds the
dictionary and the zone lookup of the [reference snapshot](data-sources.md#reference-snapshot),
which `upload` publishes, because TLC no longer serves that dictionary. It also holds the
versioned model `exo5_ml_prediction_service/models/fare-v1.zip`, so inference and the
interactive page run without a new training.

From the repository root, once the tag exists:

```bash
mkdir -p build
TZ=UTC git archive --format=zip --prefix=ING3_IAA_GB_BD/ -o build/ING3_IAA_GB_BD.zip submission
```

`.gitignore` ignores `build/`, so the ZIP never enters the repository. `git archive` writes the
commit identifier as the comment of the ZIP and the commit time as the time of each file. The ZIP
format stores that time in the local time zone, and `TZ=UTC` removes this dependence on the host.
A rebuild of the same commit with the same version of Git and `TZ=UTC` gives the same bytes.
Check the ZIP:

```bash
unzip -Z1 build/ING3_IAA_GB_BD.zip | grep -v '/$' | sed 's|^ING3_IAA_GB_BD/||' | sort > build/zip-files.txt
git ls-tree -r --name-only submission | sort | diff - build/zip-files.txt
unzip -z build/ING3_IAA_GB_BD.zip | tail -n 1
git rev-parse 'submission^{commit}'
shasum -a 256 build/ING3_IAA_GB_BD.zip
```

| Check | Expected |
|---|---|
| `diff` | No output, so the ZIP holds exactly the tracked files |
| `unzip -z` | The same identifier as `git rev-parse` |
| `shasum` | The digest to record in the M8.3 issue |

## Verification

On **20 December 2026**, on macOS ARM64 with Git 2.54.0, an archive of the tree of this task
was built with the `git archive` options above, from the tree instead of the tag:

- It held 350 files, exactly those of `git ls-files`, in 7.6 MB. It held no `.env`, no
    file of `data/`, and no `target/`, `build/`, `.venv/`, or cache folder.
- The three shell scripts of `exo3_sql_olap/tests/` kept their executable mode.
- Every file name was ASCII, and the longest path, with the folder, had 102 characters.
- Two archives of commit `1d8ec01` built with `TZ=UTC` had the same SHA-256. Archives of the
    same commit built in the Europe/Paris and America/New_York time zones had two other digests.

Extracted into a new folder outside the repository, with JDK 21.0.12, sbt 2.0.9, UV 0.12.17,
and CPython 3.14.7, the copy passed the ordinary suites of the
[workflow acceptance](workflow-acceptance.md#suites-without-services), without any service.
Inside `exo1_data_retrieval` and `exo2_data_ingestion`:

```bash
sbt --batch 'compile; testFull; shutdown'
```

From the root of the copy:

```bash
./exo3_sql_olap/tests/runner_test.sh
```

Inside `exo4_dashboard`, `exo5_ml_prediction_service`, and `exo6_orchestration`, with
`marimo check` in `exo4_dashboard` only and `uv lock --check` in `exo5_ml_prediction_service`
only:

```bash
uv sync --locked
uv run --locked pytest
uv run --locked flake8 .
uv run --locked marimo check notebooks/cleaned_exploration.py notebooks/toolchain_smoke.py
uv lock --check
```

| Module | Check | Measured |
|---|---|---|
| exo1 | `testFull` | 70 passed, 0 failed |
| exo2 | `testFull` | 180 passed, 0 failed |
| exo3 | `runner_test.sh` | `runner_test.sh: 12 cases passed` |
| exo4 | `pytest` | 308 passed, 32 live tests deselected |
| exo4 | `flake8`, `marimo check` | No output |
| exo5 | `pytest` | 533 passed, 4 live tests deselected |
| exo5 | `flake8`, `uv lock --check` | No output from `flake8`, lock file up to date |
| exo6 | `pytest` | 39 passed |
| exo6 | `flake8` | No output |

`scalafmt --check` did not run, since no Scala or sbt file changed after the M8.1 rerun on
`60b0eff`. Extraction on Windows and Linux was not tested.

On 20 December 2026, the final review repeated these suites, with the same versions, on a copy
of the tree of `chore/submission-readiness` outside the repository. The copy held the 346 files
that Git tracks on that branch, the reference snapshot included, and gave the counts of the
table.

## Delivery Steps

After the merge of the final pull request, before 06:00 on 21 December 2026:

1. Tag the merge commit of the final pull request, from branch `chore/submission-readiness`,
    rather than the head of `main`, so a later merge does not change the submitted state.
    `git log` prints the subject `Merge pull request #<number> from
    mcrayssac/chore/submission-readiness` before the tag is created:

    ```bash
    git fetch origin
    merge=$(gh pr view chore/submission-readiness --repo mcrayssac/ING3_IAA_GB_BD --json mergeCommit --jq .mergeCommit.oid)
    git log -1 --format='%H %s' "$merge"
    git tag -a submission -m "Submission of 21 December 2026" "$merge"
    git push origin submission
    ```

2. Build and check the ZIP as [Source ZIP](#source-zip) gives.
3. Extract the report from the tag, so that Teams and the email receive the copy held by the ZIP
    rather than a local file:

    ```bash
    git cat-file blob submission:docs/report/report.pdf > build/report.pdf
    shasum -a 256 build/report.pdf
    ```

4. On the Teams assignment, deposit `build/report.pdf` and `build/ING3_IAA_GB_BD.zip`.
5. Email the teacher, at the address of the [assignment](instructions/instructions.pdf), with
    `build/report.pdf` attached and the link
    <https://github.com/mcrayssac/ING3_IAA_GB_BD/tree/submission>.
6. Record the SHA-256 of the ZIP and of the report and the time of both deposits in the M8.3
    issue, and check the Teams item of the M8.3 pull request.
