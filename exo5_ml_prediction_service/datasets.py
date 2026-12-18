"""Assign the trips of the certified cleaned months to the datasets.

The prediction specification assigns each trip to a dataset by its local
pickup date, never by ``source_month``. May 2026 pickups train, June 2026
pickups validate, and July 2026 pickups test. A read opens one certified
partition through ``cleaned_months`` and keeps only the six columns that
the datasets need. It then sets aside, each under its own reason, the rows
whose pickup time is unusable, the pickups outside May to July 2026, and the
pickups of a dataset month that the read does not assign. Within an assigned
month, a NULL ``total_amount`` and a negative ``total_amount`` exclude the
trip, and a zero total is kept. The rows read must equal the rows assigned
plus the rows set aside, or the read fails.

Every eligible trip falls in one group. The three categories are internal,
inbound, and outbound trips. A trip outside them is refused for its zones,
under the first reason of ``REFUSALS`` that applies, and stays eligible.
``zone_state`` and ``zone_group`` hold this rule, and inference applies the
same functions to a request.
"""

from dataclasses import dataclass, fields, replace

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc

import cleaned_months

MONTHS = ("2026-05", "2026-06", "2026-07")
TRAINING, VALIDATION, TEST = MONTHS
COLUMNS = ["tpep_pickup_datetime", "PULocationID", "DOLocationID",
           "passenger_count", "total_amount", "quality_flags"]
UNUSABLE_PICKUP = ("ambiguous_local_time:tpep_pickup_datetime",
                   "nonexistent_local_time:tpep_pickup_datetime")
UNMATCHED = "unrecognized_zone:{field}"
UNKNOWN_ZONE = 264
OUTSIDE_NYC = 265
# Keys of the TLC zone lookup. 1 through 263 are geographic zones, 264 is
# Unknown, and 265 is Outside of NYC.
ZONE_KEYS = range(1, OUTSIDE_NYC + 1)
CATEGORIES = ("internal", "inbound", "outbound")
DIRECTIONS = ("inbound", "outbound")
REFUSALS = ("missing_zone_key", "unmatched_zone_key", "zone_264",
            "zone_265_both_ends")
GROUPS = CATEGORIES + REFUSALS


@dataclass(frozen=True)
class Trips:
    """Eligible trips of one dataset, one array entry per trip.

    Attributes
    ----------
    pickup_zone, destination_zone : numpy.ndarray of int64
        ``PULocationID`` and ``DOLocationID``, -1 when the key is missing.
    hour : numpy.ndarray of int64
        Local pickup hour, from 0 to 23.
    weekday : numpy.ndarray of int64
        Local pickup weekday, from 0 for Monday to 6 for Sunday.
    date : numpy.ndarray of int64
        Local pickup date, in days since 1970-01-01.
    passengers : numpy.ndarray of float64
        Passenger count, NaN when it is unknown.
    total : numpy.ndarray of float64
        Observed ``total_amount``, the target.
    group : numpy.ndarray of int64
        Index in ``GROUPS`` of the category or of the refusal reason.
    """

    pickup_zone: np.ndarray
    destination_zone: np.ndarray
    hour: np.ndarray
    weekday: np.ndarray
    date: np.ndarray
    passengers: np.ndarray
    total: np.ndarray
    group: np.ndarray

    def __len__(self):
        return len(self.total)

    def select(self, mask):
        """Return the trips that a boolean mask or an index array selects.

        Parameters
        ----------
        mask : numpy.ndarray
            Boolean mask or integer indices over the trips.

        Returns
        -------
        Trips
            The selected trips, in their order.
        """
        return Trips(**{f.name: getattr(self, f.name)[mask]
                        for f in fields(self)})

    def of(self, *names):
        """Return the trips of the named groups.

        Parameters
        ----------
        *names : str
            Names of ``GROUPS``.

        Returns
        -------
        Trips
            The trips whose group is one of the names.
        """
        return self.select(np.isin(self.group,
                                   [GROUPS.index(n) for n in names]))

    def withheld(self):
        """Return the same trips with every passenger count unknown.

        Returns
        -------
        Trips
            A copy whose passenger counts are all NaN.
        """
        return replace(self, passengers=np.full(len(self), np.nan))

    def counts(self):
        """Count the trips of each group.

        Returns
        -------
        dict of str to int
            Trips by name of ``GROUPS``.
        """
        found = np.bincount(self.group, minlength=len(GROUPS))
        return {name: int(n) for name, n in zip(GROUPS, found)}

    @staticmethod
    def concatenate(parts):
        """Join the trips of several reads, in their order.

        Parameters
        ----------
        parts : sequence of Trips
            Trips to join. At least one is required.

        Returns
        -------
        Trips
            All the trips of the parts.
        """
        return Trips(**{f.name: np.concatenate([getattr(p, f.name)
                                                for p in parts])
                        for f in fields(Trips)})


def month_code(month):
    """Return a ``YYYY-MM`` month as the integer ``YYYYMM``.

    Parameters
    ----------
    month : str
        Month written ``YYYY-MM``.

    Returns
    -------
    int
        Year times 100 plus month.
    """
    return int(month[:4]) * 100 + int(month[5:])


def split(table, partition, months):
    """Assign the rows of one partition read and count the rows set aside.

    Parameters
    ----------
    table : pyarrow.Table
        Rows of the partition, with the columns of ``COLUMNS``.
    partition : str
        Partition that was read, written ``YYYY-MM``.
    months : sequence of str
        Dataset months that this read assigns. The pickups of the other
        months of ``MONTHS`` are set aside and counted.

    Returns
    -------
    counts : dict
        Rows read, rows set aside by reason, pickups by month, and, for each
        assigned month, the excluded and the eligible trips.
    trips : dict of str to Trips
        Eligible trips of each assigned month.

    Raises
    ------
    ValueError
        If the rows read differ from the rows assigned plus the rows set
        aside.
    """
    rows = table.num_rows
    pickup = table.column("tpep_pickup_datetime").combine_chunks()
    flags = table.column("quality_flags").combine_chunks()
    unusable = (_numpy(pickup.is_null())
                | _flagged(flags, UNUSABLE_PICKUP[0], rows)
                | _flagged(flags, UNUSABLE_PICKUP[1], rows))
    usable = ~unusable
    code = _numpy(pc.add(pc.multiply(pc.year(pickup), 100),
                         pc.month(pickup)), 0)
    of_month = {m: usable & (code == month_code(m)) for m in MONTHS}
    outside = usable & ~np.isin(code, [month_code(m) for m in MONTHS])
    total = table.column("total_amount").combine_chunks()
    missing_total = _numpy(total.is_null())
    amount = _numpy(pc.cast(total, pa.float64()), 0.0)
    negative = ~missing_total & (amount < 0)
    counts = {
        "partition": partition,
        "rowsRead": rows,
        "unusablePickup": int(unusable.sum()),
        "outsideMayToJuly": int(outside.sum()),
        "pickups": {m: int(of_month[m].sum()) for m in MONTHS},
        "setAside": {m: int(of_month[m].sum())
                     for m in MONTHS if m not in months},
        "datasets": {},
    }
    if rows != (counts["unusablePickup"] + counts["outsideMayToJuly"]
                + sum(counts["pickups"].values())):
        raise ValueError(f"the rows read of {partition} do not reconcile")
    columns = _columns(table, pickup, flags, amount)
    trips = {}
    for month in months:
        eligible = of_month[month] & ~missing_total & ~negative
        excluded = {
            "nullTotal": int((of_month[month] & missing_total).sum()),
            "negativeTotal": int((of_month[month] & negative).sum()),
            "eligible": int(eligible.sum()),
        }
        if sum(excluded.values()) != counts["pickups"][month]:
            raise ValueError(
                f"the {month} pickups of {partition} do not reconcile")
        counts["datasets"][month] = excluded
        trips[month] = Trips(**{name: values[eligible]
                                for name, values in columns.items()})
    return counts, trips


def read(partitions, months, filesystem, bucket):
    """Read certified partitions and assign their trips to the datasets.

    Parameters
    ----------
    partitions : sequence of str
        Partitions to open, in order, written ``YYYY-MM``.
    months : sequence of str
        Dataset months that these reads assign.
    filesystem : pyarrow.fs.FileSystem
        Filesystem that holds the bucket.
    bucket : str
        Bucket of the data lake.

    Returns
    -------
    receipts : dict of str to dict
        Publication receipt of each partition, as
        ``cleaned_months.certified`` returns it.
    reads : list of dict
        Counts of each partition read, as ``split`` returns them.
    trips : dict of str to Trips
        Eligible trips of each assigned month, across the partitions.

    Raises
    ------
    FileNotFoundError
        If a marker of a partition does not exist.
    ValueError
        If a reader check fails, if a receipt changed during a read, or if
        a read does not reconcile.
    """
    receipts, reads, parts = {}, [], {month: [] for month in months}
    for partition in partitions:
        receipt = cleaned_months.certified(partition, filesystem, bucket)
        table = cleaned_months.read_month(partition, filesystem, bucket,
                                          columns=COLUMNS)
        if cleaned_months.certified(partition, filesystem, bucket) != receipt:
            raise ValueError(f"{partition} changed while it was read")
        counts, trips = split(table, partition, months)
        receipts[partition] = receipt
        reads.append(counts)
        for month in months:
            parts[month].append(trips[month])
    return receipts, reads, {month: Trips.concatenate(parts[month])
                             for month in months}


def inputs(receipt):
    """Return the inputs of a publication receipt that the report records.

    Parameters
    ----------
    receipt : dict
        Publication receipt, as ``cleaned_months.certified`` returns it.

    Returns
    -------
    dict
        ``contractVersion``, ``source.sha256`` as ``sourceSha256``, and
        ``reference.lookupSha256`` as ``lookupSha256``.
    """
    return {"contractVersion": receipt["contractVersion"],
            "sourceSha256": receipt["source"]["sha256"],
            "lookupSha256": receipt["reference"]["lookupSha256"]}


def summary(reads, trips):
    """Sum the counts of the assigned months across the reads.

    Parameters
    ----------
    reads : list of dict
        Counts of the partition reads, as ``split`` returns them.
    trips : dict of str to Trips
        Eligible trips of each month, across the reads that assign it.

    Returns
    -------
    dict of str to dict
        For each month, its pickups and its exclusions in the reads that
        assign it, its eligible trips, and its eligible trips by group.
    """
    found = {}
    for month, eligible in trips.items():
        assigned = [r for r in reads if month in r["datasets"]]
        found[month] = {
            "pickups": sum(r["pickups"][month] for r in assigned),
            "nullTotal": sum(r["datasets"][month]["nullTotal"]
                             for r in assigned),
            "negativeTotal": sum(r["datasets"][month]["negativeTotal"]
                                 for r in assigned),
            "eligible": len(eligible),
            "groups": eligible.counts(),
        }
    return found


def zone_state(values, missing, unmatched):
    """Describe one end of each trip by the state of its zone key.

    Parameters
    ----------
    values : numpy.ndarray of int64
        Zone keys. A missing or unmatched key may hold any value.
    missing : numpy.ndarray of bool
        Whether the key is missing.
    unmatched : numpy.ndarray of bool
        Whether a supplied key matches no zone of the lookup.

    Returns
    -------
    dict of str to numpy.ndarray of bool
        ``missing``, ``unmatched``, ``identified`` for a geographic zone,
        ``outside`` for 265, and ``unknown`` for 264. A missing or
        unmatched key is never identified, outside, or unknown.
    """
    known = ~missing & ~unmatched
    return {
        "missing": missing,
        "unmatched": unmatched,
        "identified": known & (values != UNKNOWN_ZONE)
        & (values != OUTSIDE_NYC),
        "outside": known & (values == OUTSIDE_NYC),
        "unknown": known & (values == UNKNOWN_ZONE),
    }


def zone_group(origin, destination):
    """Return the group of each trip from the states of its two ends.

    The categories come first. A trip outside them takes the first reason
    of ``REFUSALS`` that applies.

    Parameters
    ----------
    origin, destination : dict of str to numpy.ndarray of bool
        States of the pickup and destination zones, as ``zone_state``
        returns them.

    Returns
    -------
    numpy.ndarray of int64
        Index in ``GROUPS`` of the category or of the refusal reason.

    Raises
    ------
    ValueError
        If a trip falls in no group.
    """
    conditions = [
        origin["identified"] & destination["identified"],
        origin["outside"] & destination["identified"],
        origin["identified"] & destination["outside"],
        origin["missing"] | destination["missing"],
        origin["unmatched"] | destination["unmatched"],
        origin["unknown"] | destination["unknown"],
        origin["outside"] & destination["outside"],
    ]
    group = np.select(conditions, range(len(GROUPS)), -1)
    if (group < 0).any():
        raise ValueError("a trip falls in no group")
    return group.astype(np.int64)


def _numpy(array, fill=None):
    if fill is not None:
        array = pc.fill_null(array, fill)
    return array.to_numpy(zero_copy_only=False)


def _flagged(flags, flag, rows):
    hits = pc.filter(pc.list_parent_indices(flags),
                     pc.equal(pc.list_flatten(flags), flag))
    mask = np.zeros(rows, dtype=bool)
    mask[_numpy(hits)] = True
    return mask


def _zones(table, flags, field):
    keys = table.column(field).combine_chunks()
    values = _numpy(pc.cast(keys, pa.int64()), -1)
    # In the cleaned rows, the flag of the contract marks an unmatched key.
    unmatched = _flagged(flags, UNMATCHED.format(field=field), len(keys))
    return {"values": values,
            **zone_state(values, _numpy(keys.is_null()), unmatched)}


def _columns(table, pickup, flags, amount):
    origin = _zones(table, flags, "PULocationID")
    destination = _zones(table, flags, "DOLocationID")
    group = zone_group(origin, destination)
    days = pc.cast(pc.cast(pickup, pa.date32()), pa.int32())
    passengers = pc.cast(table.column("passenger_count").combine_chunks(),
                         pa.float64())
    return {
        "pickup_zone": origin["values"],
        "destination_zone": destination["values"],
        "hour": _numpy(pc.cast(pc.hour(pickup), pa.int64()), 0),
        "weekday": _numpy(pc.cast(pc.day_of_week(pickup), pa.int64()), 0),
        "date": _numpy(pc.cast(days, pa.int64()), 0),
        "passengers": _numpy(passengers, np.nan),
        "total": amount,
        "group": group,
    }
