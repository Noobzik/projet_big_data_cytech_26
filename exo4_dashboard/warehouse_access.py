"""Read the certified months of the warehouse.

Interface I7 of the architecture lets a reader query a month only when three
checks pass. Its ``summary.json`` exists, and the reader keeps it. In one
``REPEATABLE READ, READ ONLY`` transaction, a first query finds
``rows.accepted`` rows of the month in ``dw.fact_trip``, none of them
missing a required date key, and the queries of the month run next in the
same transaction. A trip requires a date key when ``dw.dim_date`` holds its
pickup date. A trip whose pickup date is outside the calendar has no date key
and is not counted. A month absent from the fact table counts 0 rows, so a
month whose summary accepts 0 rows is certified and an absent month with
accepted rows fails. After the transaction, the summary is read again and
must hold the same bytes, ``completedAt`` included.

``read`` applies the rule to every month of ``TAXI_MONTHS`` at once,
because the analytical queries of ``exo3_sql_olap/queries/`` read every row
of the fact table. The fact table must hold exactly the configured months.
The query files name the schema ``dw``, so ``read`` refuses them for another
schema. Each read opens one short connection whose session is read-only, runs
the check first, then the requested query files, ends the transaction with
``ROLLBACK``, and discards every result when a check fails. ``summary``
applies the checks of a read to the summary of one month, without a database
connection.

The query files are trusted inputs of the repository, and the checks guard
against a mistake in them, not against hostile SQL. PostgreSQL refuses to
prepare a file of several statements. The read-only transaction and session
make it refuse a statement that would change a warehouse table or the
schema, such as an ``INSERT``, a ``DELETE``, a ``TRUNCATE``, or a
``CREATE``. They do not refuse every statement with an effect: a ``COMMIT``
ends the transaction and a ``SET`` changes a setting. The check of the
command tag runs after PostgreSQL has executed the statement, so it rejects
the result of a statement other than ``SELECT``, runs no other statement,
and closes the connection, but does not prevent the execution.

A missing summary or query file raises ``FileNotFoundError``, another
failure of the data lake raises ``OSError``, a failed setting or check
raises ``WarehouseError``, and the database raises ``psycopg.Error``. No
message of this module holds the password.
"""

from contextlib import closing
from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import re

import psycopg
from psycopg import sql

import cleaned_months

QUERY_DIRECTORY = (Path(__file__).resolve().parent.parent
                   / "exo3_sql_olap" / "queries")
QUERY_NAME = re.compile(r"bq[0-9]{2}(_[a-z0-9]+)+\.sql")
PORT = re.compile(r"[1-9][0-9]{0,4}")
DEFAULT_MONTHS = "2026-05,2026-06,2026-07"
QUERY_SCHEMA = "dw"
APPLICATION_NAME = "nyc-taxi-dashboard"
CONNECT_TIMEOUT = 10
READ_ONLY_SESSION = "-c default_transaction_read_only=on"
BEGIN = "BEGIN ISOLATION LEVEL REPEATABLE READ, READ ONLY"
END = "ROLLBACK"
CERTIFICATION = sql.SQL("""SELECT source_month, count(trip_id) AS trips,
    count(*) FILTER (
        WHERE pickup_date_key IS NULL
            AND tpep_pickup_datetime::date IN (
                SELECT full_date FROM {schema}.dim_date)
    ) AS trips_without_date_key
FROM {schema}.fact_trip
GROUP BY source_month""")


class WarehouseError(ValueError):
    """Failed setting or check of a warehouse read, for the user.

    Its message names the setting or the check that failed, and the remedy
    when there is one. It holds no message of another library and names no
    host, user, password, endpoint, bucket, or key, so the dashboard can show
    it.
    """


@dataclass(frozen=True)
class Warehouse:
    """Connection settings, months, and data lake of the warehouse reads.

    Attributes
    ----------
    host, database, user : str
        PostgreSQL host, database, and user.
    port : int
        PostgreSQL port.
    password : str
        PostgreSQL password, left out of the representation.
    schema : str
        Schema of the warehouse tables. The query files require ``dw``.
    months : tuple of str
        Months written ``YYYY-MM`` that the fact table must hold.
    filesystem : pyarrow.fs.FileSystem
        Filesystem that holds the validation summaries.
    bucket : str
        Bucket of the data lake.
    """

    host: str
    port: int
    database: str
    user: str
    password: str = field(repr=False)
    schema: str
    months: tuple
    filesystem: object
    bucket: str


@dataclass(frozen=True)
class CertifiedMonth:
    """Check of one month, as the read found it.

    Attributes
    ----------
    month : str
        Month written ``YYYY-MM``.
    accepted : int
        ``rows.accepted`` of the validation summary.
    trips : int
        Rows of the month in the fact table.
    trips_without_date_key : int
        Rows of the month missing a required date key: the calendar holds
        their pickup date, and their ``pickup_date_key`` is NULL. A trip
        whose pickup date is outside the calendar is not counted.
    completed_at : str
        ``completedAt`` of the validation summary.
    """

    month: str
    accepted: int
    trips: int
    trips_without_date_key: int
    completed_at: str


@dataclass(frozen=True)
class QueryResult:
    """Rows that one query file returned.

    Attributes
    ----------
    columns : tuple of str
        Column names, in the order of the query.
    rows : list of tuple
        Rows as the driver returned them, with ``numeric`` values as
        ``decimal.Decimal`` and dates as ``datetime.date``.
    """

    columns: tuple
    rows: list


@dataclass(frozen=True)
class Reading:
    """Result of a certified read.

    Attributes
    ----------
    months : tuple of CertifiedMonth
        Check of each configured month, in the order of ``TAXI_MONTHS``.
    results : dict of str to QueryResult
        Result of each requested query file, by file name.
    """

    months: tuple
    results: dict


def from_environment(environ=None):
    """Build the warehouse settings from the environment.

    Parameters
    ----------
    environ : mapping of str to str, optional
        Variables to read. The process environment is used when omitted.
        ``PG_HOST`` defaults to ``localhost``, ``PG_PORT`` to ``5432``,
        ``PG_DATABASE`` and ``PG_USER`` to ``nyc_taxi``, ``PG_SCHEMA`` to
        ``dw``, and ``TAXI_MONTHS`` to ``2026-05,2026-06,2026-07``.
        ``PG_PASSWORD`` has no default. The S3 variables are read by
        ``cleaned_months.from_environment``. No ``.env`` file is loaded.

    Returns
    -------
    Warehouse
        Settings of the reads.

    Raises
    ------
    WarehouseError
        If ``PG_PORT`` is not an integer between 1 and 65535, if
        ``PG_PASSWORD`` is missing or blank, if ``TAXI_MONTHS`` is not a
        comma-separated list of distinct months written ``YYYY-MM``, or if
        ``S3_ENDPOINT`` is not an http or https URL with a host. The message
        never repeats the value, which the URL parser can quote.
    """
    environ = os.environ if environ is None else environ
    port = environ.get("PG_PORT", "5432")
    if not PORT.fullmatch(port) or int(port) > 65535:
        raise WarehouseError(
            "PG_PORT must be an integer between 1 and 65535")
    password = environ.get("PG_PASSWORD", "")
    if not password.strip():
        raise WarehouseError("PG_PASSWORD must be set. The dashboard does "
                             "not load .env")
    months = tuple(m.strip() for m in
                   environ.get("TAXI_MONTHS", DEFAULT_MONTHS).split(","))
    if not all(cleaned_months.MONTH_PATTERN.fullmatch(m) for m in months):
        raise WarehouseError("TAXI_MONTHS must list months written "
                             "YYYY-MM, separated by commas")
    if len(set(months)) != len(months):
        raise WarehouseError("TAXI_MONTHS must not list a month twice")
    try:
        filesystem, bucket = cleaned_months.from_environment(environ)
    except ValueError as error:
        raise WarehouseError("S3_ENDPOINT must be an http or https URL with "
                             "a host") from error
    return Warehouse(
        host=environ.get("PG_HOST", "localhost"),
        port=int(port),
        database=environ.get("PG_DATABASE", "nyc_taxi"),
        user=environ.get("PG_USER", "nyc_taxi"),
        password=password,
        schema=environ.get("PG_SCHEMA", "dw"),
        months=months,
        filesystem=filesystem,
        bucket=bucket,
    )


def summary(warehouse, month):
    """Read the validation summary of one month with the checks of ``read``.

    Parameters
    ----------
    warehouse : Warehouse
        Settings returned by ``from_environment``.
    month : str
        Month written ``YYYY-MM``.

    Returns
    -------
    tuple
        ``(accepted, completed_at)``, the ``rows.accepted`` integer and the
        ``completedAt`` text of the summary, read without a database
        connection.

    Raises
    ------
    FileNotFoundError
        If the summary does not exist.
    OSError
        If PyArrow cannot read the summary.
    WarehouseError
        If the summary is incomplete or describes another month.
    """
    return _summary(month, _summary_bytes(warehouse, month))


def read(warehouse, queries=(), directory=QUERY_DIRECTORY):
    """Certify every configured month and run query files in one snapshot.

    Parameters
    ----------
    warehouse : Warehouse
        Settings returned by ``from_environment``.
    queries : iterable of str, optional
        Names of the query files to run, each written ``bqNN_<topic>.sql``.
        They are trusted files of the repository, written for the schema
        ``dw``. Only the months are certified when omitted.
    directory : path-like, optional
        Directory of the query files. Defaults to ``exo3_sql_olap/queries/``
        of the repository, whatever the working directory.

    Returns
    -------
    Reading
        Check of each month and result of each query file.

    Raises
    ------
    FileNotFoundError
        If a validation summary or a query file does not exist.
    OSError
        If PyArrow cannot read a validation summary, for example when the
        endpoint is unreachable or refuses the credentials. Its message can
        name the endpoint, the bucket, and the key.
    WarehouseError
        If a query name is invalid or repeated, if query files are requested
        while the schema is not ``dw``, if a summary is incomplete or
        describes another month, if the fact table holds a month that
        ``TAXI_MONTHS`` does not list, if a month holds other rows than the
        accepted rows of its summary, an absent month holding 0, or rows
        missing a required date key, if a query file ran a statement other
        than one ``SELECT``, which PostgreSQL has already executed, or if a
        summary changed during the read.
    psycopg.Error
        If the connection or a statement fails. PostgreSQL refuses a query
        file of several statements, and a statement that would change a
        warehouse table or the schema, which the read-only transaction
        forbids.
    """
    queries = tuple(queries)
    for name in queries:
        if not isinstance(name, str) or not QUERY_NAME.fullmatch(name):
            raise WarehouseError(
                f"a query file is named bqNN_<topic>.sql, not {name!r}")
    if len(set(queries)) != len(queries):
        raise WarehouseError("a query file is requested twice")
    if queries and warehouse.schema != QUERY_SCHEMA:
        raise WarehouseError(
            f"the query files name the schema {QUERY_SCHEMA}, so they run "
            f"only when PG_SCHEMA is {QUERY_SCHEMA}")
    texts = {name: (Path(directory) / name).read_text(encoding="utf-8")
             for name in queries}
    stored = {month: _summary_bytes(warehouse, month)
              for month in warehouse.months}
    summaries = {month: _summary(month, data)
                 for month, data in stored.items()}
    with (closing(_connect(warehouse)) as connection,
          connection.cursor() as cursor):
        cursor.execute(BEGIN)
        cursor.execute(
            CERTIFICATION.format(schema=sql.Identifier(warehouse.schema)))
        counts = {row[0]: row[1:] for row in cursor.fetchall()}
        months = _certify(warehouse, summaries, counts)
        results = {}
        for name, text in texts.items():
            cursor.execute(text, prepare=True)
            if (cursor.description is None
                    or not (cursor.statusmessage or "").startswith("SELECT ")):
                raise WarehouseError(f"{name} is not one SELECT statement")
            results[name] = QueryResult(
                tuple(column.name for column in cursor.description),
                cursor.fetchall())
        cursor.execute(END)
    for month, data in stored.items():
        if _summary_bytes(warehouse, month) != data:
            raise WarehouseError(
                f"the validation summary of {month} changed during the "
                "read, so the results are discarded")
    return Reading(months, results)


def _connect(warehouse):
    return psycopg.connect(
        host=warehouse.host,
        port=warehouse.port,
        dbname=warehouse.database,
        user=warehouse.user,
        password=warehouse.password,
        connect_timeout=CONNECT_TIMEOUT,
        application_name=APPLICATION_NAME,
        options=READ_ONLY_SESSION,
        autocommit=True,
    )


def _summary_bytes(warehouse, month):
    key = cleaned_months.SUMMARY_KEY.format(month=month)
    path = f"{warehouse.bucket}/{key}"
    with warehouse.filesystem.open_input_stream(path) as stream:
        return stream.read()


def _summary(month, data):
    try:
        summary = json.loads(data)
        source_month = summary["sourceMonth"]
        accepted = summary["rows"]["accepted"]
        completed_at = summary["completedAt"]
    except (KeyError, TypeError, ValueError) as error:
        raise WarehouseError(
            f"the validation summary of {month} is incomplete") from error
    if (isinstance(accepted, bool) or not isinstance(accepted, int)
            or not isinstance(completed_at, str)):
        raise WarehouseError(
            f"the validation summary of {month} is incomplete")
    if source_month != month:
        raise WarehouseError(
            f"the validation summary of {month} describes another month")
    return accepted, completed_at


def _certify(warehouse, summaries, counts):
    fact = f"{warehouse.schema}.fact_trip"
    extra = sorted(set(counts) - set(warehouse.months))
    if extra:
        raise WarehouseError(
            f"{fact} holds rows of {', '.join(extra)}, which TAXI_MONTHS "
            "does not list. The queries read every row of the table, so "
            "list every loaded month in TAXI_MONTHS")
    checks = []
    for month in warehouse.months:
        accepted, completed_at = summaries[month]
        trips, without_date_key = counts.get(month, (0, 0))
        if trips != accepted:
            raise WarehouseError(
                f"{fact} holds {trips} rows of {month}, not the {accepted} "
                "accepted rows of its summary. Replay the month with "
                "--load-warehouse")
        if without_date_key:
            raise WarehouseError(
                f"{without_date_key} rows of {month} lack the key of a date "
                f"that {warehouse.schema}.dim_date holds. Replay the month "
                "with --load-warehouse")
        checks.append(CertifiedMonth(month, accepted, trips,
                                     without_date_key, completed_at))
    return tuple(checks)
