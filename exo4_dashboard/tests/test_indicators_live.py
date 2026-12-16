"""Compare the dashboard indicators with the reference values of M5.1.

The tests read the running warehouse once, with the twelve query files, and
need the settings of ``.env`` in the environment. A value equal to a
returned column is compared with that column: counts and amounts exactly,
fractions at four decimals, and means at two, through ``Decimal.quantize``.
A derived value is checked through the operation that the catalog states.
"""

from datetime import date
from decimal import Decimal

import pytest

import indicators
import warehouse_access

pytestmark = pytest.mark.live
CENT = Decimal("0.01")
FRACTION = Decimal("0.0001")
TRIPS = 11458193


def cents(value):
    """Return a mean or an amount rounded to two decimals."""
    return Decimal(value).quantize(CENT)


def fraction(value):
    """Return a fraction rounded to four decimals."""
    return Decimal(value).quantize(FRACTION)


@pytest.fixture(scope="module")
def results():
    """Read the twelve query files once, in one certified snapshot."""
    reading = warehouse_access.read(warehouse_access.from_environment(),
                                    indicators.QUERY_FILES)
    indicators.check(reading.results, tuple(
        month.month for month in reading.months if month.accepted))
    return reading.results


def keyed(rows, *names):
    """Return the rows by the values of some columns."""
    return {tuple(row[name] for name in names) if len(names) > 1
            else row[names[0]]: row for row in rows}


def test_k01_trips_per_pickup_day(results):
    days = indicators.select(results, "K01", "day")
    assert len(days) == 92 and all(row["trips"] > 0 for row in days)
    assert sum(row["trips"] for row in days) == 11458125
    quiet = min(days, key=lambda row: row["trips"])
    busy = max(days, key=lambda row: row["trips"])
    assert (quiet["full_date"], quiet["trips"]) == (date(2026, 5, 25), 78453)
    assert (busy["full_date"], busy["trips"]) == (date(2026, 5, 14), 163437)
    assert quiet["full_date"].strftime("%A") == "Monday"
    assert busy["full_date"].strftime("%A") == "Thursday"
    assert indicators.count(results, "K01", "without_date_key") == 68


def test_k02_trips_per_pickup_month(results):
    months = indicators.select(results, "K02", "month")
    assert [(row["year_month"], row["trips"]) for row in months] == [
        ("2026-05", 4090823), ("2026-06", 3837239), ("2026-07", 3530063)]
    assert indicators.count(results, "K02", "without_date_key") == 68


def test_k03_mean_trips_per_weekday_and_hour(results):
    cells = indicators.select(results, "K03", "weekday_hour")
    assert len(cells) == 168 and all(row["trips"] > 0 for row in cells)
    found = keyed(cells, "day_name", "pickup_hour")
    thursday = found["Thursday", 18]
    assert (thursday["trips"], thursday["days"]) == (130045, 13)
    assert cents(thursday["trips_per_day"]) == Decimal("10003.46")
    tuesday = found["Tuesday", 3]
    assert (tuesday["trips"], tuesday["days"]) == (4095, 13)
    assert cents(tuesday["trips_per_day"]) == Decimal("315.00")
    assert {(row["day_name"], row["days"]) for row in cells} == {
        (day, 14 if day == "Friday" else 13) for day in (
            "Monday", "Tuesday", "Wednesday", "Thursday", "Friday",
            "Saturday", "Sunday")}
    assert indicators.count(results, "K03", "without_date_key") == 68
    assert indicators.count(results, "K03", "outside_source_months") == 0


@pytest.mark.parametrize("grouping, zones, busiest, trips, half", [
    ("pickup_zone", 259, 237, 516042, 17),
    ("dropoff_zone", 260, 236, 462934, 20)])
def test_k04_geographic_zones(results, grouping, zones, busiest, trips,
                              half):
    rows = indicators.select(results, "K04", grouping)
    assert sum(row["trips"] for row in rows) == TRIPS
    geographic = sorted((row for row in rows if row["is_geographic"]),
                        key=lambda row: -row["trips"])
    assert len(geographic) == zones
    assert (geographic[0]["location_id"], geographic[0]["trips"]) == (
        busiest, trips)
    assert fraction(geographic[0]["trips_share"]) == fraction(
        Decimal(trips) / TRIPS)
    total = sum(row["trips"] for row in geographic)
    held = 0
    for count, row in enumerate(geographic, start=1):
        held += row["trips"]
        if 2 * held >= total:
            break
    assert count == half


def test_k05_boroughs(results):
    pickup = keyed(indicators.select(results, "K05", "pickup_borough"),
                   "borough_name")
    dropoff = keyed(indicators.select(results, "K05", "dropoff_borough"),
                    "borough_name")
    assert {name: (pickup[name]["trips"], dropoff[name]["trips"])
            for name in ("EWR", "Unknown", "N/A")} == {
        "EWR": (1631, 22567), "Unknown": (12737, 12134),
        "N/A": (6518, 58492)}
    for grouping in ("pickup_borough", "dropoff_borough",
                     "pickup_service_zone", "dropoff_service_zone"):
        assert sum(row["trips"] for row in indicators.select(
            results, "K05", grouping)) == TRIPS


def test_k06_zones_that_are_not_geographic(results):
    shown = {}
    for grouping in ("pickup_zone", "dropoff_zone"):
        for row in indicators.select(results, "K06", grouping):
            if row["is_geographic"] is not True:
                shown.setdefault(row["location_id"], []).append(row["trips"])
    assert shown == {264: [12737, 12134], 265: [6518, 58492]}


def test_k07_zone_flows(results):
    flows = indicators.select(results, "K07", "zone_flow")
    assert len(flows) == 46008
    apart = [row for row in flows if not row["is_geographic"]]
    assert (len(flows) - len(apart), len(apart)) == (45268, 740)
    assert sum(row["trips"] for row in apart) == 80086
    first = flows[0]
    assert (first["pu_location_id"], first["do_location_id"],
            first["trips"]) == (237, 236, 73211)
    assert cents(first["trip_distance_mean"]) == Decimal("1.02")
    assert fraction(first["trip_distance_coverage"]) == Decimal("1.0000")
    assert first["above_review_marker_trips"] == 0
    assert fraction(Decimal(sum(row["trips"] for row in flows[:10]))
                    / TRIPS) == Decimal("0.0355")
    assert [row["trips"] for row in flows] == sorted(
        (row["trips"] for row in flows), reverse=True)


def test_k08_borough_flows(results):
    flows = indicators.select(results, "K08", "borough_flow")
    found = keyed(flows, "pu_borough_name", "do_borough_name")
    assert found["EWR", "EWR"]["trips"] == 1527
    assert found["Manhattan", "Manhattan"]["trips"] == 9286347
    assert sum(row["trips"] for row in flows) == TRIPS
    assert sum(row["trips"] for row in indicators.select(
        results, "K07", "zone_flow")) == TRIPS


def test_k09_airport_trips_and_fees(results):
    roles = indicators.select(results, "K09", "airport_role")
    assert {(row["zone_name"], row["role"]): (
        row["trips"], row["airport_fee_sum"],
        fraction(row["airport_fee_coverage"])) for row in roles} == {
        ("JFK Airport", "pickup"): (449301, Decimal("844460.25"),
                                    Decimal("0.9981")),
        ("LaGuardia Airport", "pickup"): (295854, Decimal("599860.00"),
                                          Decimal("0.9933")),
        ("Newark Airport", "pickup"): (1631, Decimal("4.00"),
                                       Decimal("0.9963")),
        ("JFK Airport", "dropoff"): (104620, Decimal("39791.00"),
                                     Decimal("0.8790")),
        ("LaGuardia Airport", "dropoff"): (112844, Decimal("31858.25"),
                                           Decimal("0.8548")),
        ("Newark Airport", "dropoff"): (22567, Decimal("5640.00"),
                                        Decimal("0.9345"))}
    (total,) = indicators.select(results, "K09", "total")
    assert (total["trips"], total["airport_fee_sum"],
            fraction(total["airport_fee_coverage"])) == (
        945874, Decimal("1456003.25"), Decimal("0.9649"))
    assert cents(total["total_amount_mean"]) == Decimal("77.41")
    assert total["role"] is None
    assert sum(row["trips"] for row in roles) == 986817 == (
        total["trips"] + 40943)
    assert all(row["airport_fee_incomplete"] for row in roles + [total])


def test_k10_rate_codes_of_the_airport_trips(results):
    found = keyed(indicators.select(results, "K10", "airport_role_ratecode"),
                  "zone_name", "role", "ratecode_name")
    assert found["JFK Airport", "pickup", "Standard rate"]["trips"] == 212926
    assert found["JFK Airport", "pickup", "JFK"]["trips"] == 203575
    assert found["JFK Airport", "pickup", "(missing)"]["trips"] == 867
    assert found["LaGuardia Airport", "pickup", "Standard rate"][
        "trips"] == 273940
    assert found["Newark Airport", "dropoff", "Newark"]["trips"] == 15316


def test_k11_amounts_per_pickup_month(results):
    months = indicators.select(results, "K11", "month")
    assert [row["total_amount_sum"] for row in months] == [
        Decimal("124709160.83"), Decimal("117093650.68"),
        Decimal("106054738.04")]
    (dateless,) = [row for row in indicators.select(
        results, "K11", "without_date_key")]
    assert dateless["trips"] == 68
    assert all(dateless[f"{amount}_sum"] is None
               for amount in indicators.AMOUNTS)
    hours = indicators.select(results, "K12", "pickup_hour")
    total = sum(row["total_amount_sum"] for row in hours)
    assert total - sum(row["total_amount_sum"] for row in months) == (
        Decimal("2283.56"))
    assert {amount: sum(row[f"{amount}_sum"] for row in hours)
            for amount in ("fare_amount", "total_amount",
                           "congestion_surcharge", "airport_fee")} == {
        "fare_amount": Decimal("244759031.55"),
        "total_amount": Decimal("347859833.11"),
        "congestion_surcharge": Decimal("19216937.15"),
        "airport_fee": Decimal("1498180.00")}


def test_k12_amounts_per_hour_and_borough(results):
    hours = indicators.select(results, "K12", "pickup_hour")
    boroughs = indicators.select(results, "K12", "pickup_borough")
    assert len(hours) == 24
    for rows in (hours, boroughs):
        assert sum(row["total_amount_sum"] for row in rows) == Decimal(
            "347859833.11")
    assert indicators.count(results, "K12", "without_pickup_hour") == 0


def test_k13_payment_types(results):
    rows = indicators.select(results, "K13", "payment_type")
    assert {row["payment_type"]: (
        row["trips"], fraction(row["trips_share"]), row["total_amount_sum"],
        fraction(row["total_amount_coverage"])) for row in rows} == {
        0: (2938598, Decimal("0.2565"), Decimal("94767851.47"),
            Decimal("1.0000")),
        1: (7342917, Decimal("0.6408"), Decimal("224288579.50"),
            Decimal("1.0000")),
        2: (1076359, Decimal("0.0939"), Decimal("27977805.44"),
            Decimal("1.0000")),
        3: (34082, Decimal("0.0030"), Decimal("488058.16"),
            Decimal("1.0000")),
        4: (66235, Decimal("0.0058"), Decimal("337538.54"),
            Decimal("1.0000")),
        5: (2, Decimal("0.0000"), Decimal("0.00"), Decimal("1.0000"))}
    assert not {"(missing)", "(unrecognized)"} & {
        row["payment_type_name"] for row in rows}


def test_k14_payment_type_shares_per_month(results):
    found = keyed(indicators.select(results, "K14", "payment_type_month"),
                  "payment_type", "year_month")
    months = ("2026-05", "2026-06", "2026-07")
    assert [fraction(found[0, month]["trips_share"]) for month in months] == [
        Decimal("0.2335"), Decimal("0.2641"), Decimal("0.2747")]
    assert [fraction(found[1, month]["trips_share"]) for month in months] == [
        Decimal("0.6668"), Decimal("0.6340"), Decimal("0.6182")]
    assert found[0, "2026-05"]["payment_type_name"] == "Flex Fare trip"


def test_k15_card_tips(results):
    hours = indicators.select(results, "K15", "pickup_hour")
    card = sum(row["card_trips"] for row in hours)
    usable = sum(row["usable_trips"] for row in hours)
    assert (card, usable) == (7342917, 7341148)
    assert fraction(Decimal(usable) / card) == Decimal("0.9998")
    fewest = min(hours, key=lambda row: row["card_trips"])
    most = max(hours, key=lambda row: row["card_trips"])
    assert (fewest["pickup_hour"], fewest["card_trips"]) == (4, 34913)
    assert (most["pickup_hour"], most["card_trips"]) == (18, 532518)
    assert sum(row["card_trips"] for row in indicators.select(
        results, "K15", "pickup_borough")) == 7342917
    assert indicators.count(results, "K15", "without_pickup_hour") == 0


def test_k16_vendors(results):
    vendors = indicators.select(results, "K16", "vendor")
    assert {row["vendor_id"]: (
        row["trips"], row["total_amount_sum"],
        fraction(row["store_and_fwd_flag_coverage"]), row["flagged_trips"])
        for row in vendors} == {
        1: (2014294, Decimal("57788028.09"), Decimal("0.8372"), 0),
        2: (9276780, Decimal("285400527.03"), Decimal("0.7212"), 270),
        6: (23805, Decimal("752642.26"), Decimal("0.0000"), 1),
        7: (143314, Decimal("3918635.73"), Decimal("1.0000"), 0)}
    assert sum(row["trips"] for row in vendors) == TRIPS
    assert sum(row["total_amount_sum"] for row in vendors) == Decimal(
        "347859833.11")
    assert sum(row["flagged_trips"] for row in vendors) == 271
    forward = {(row["vendor_id"], row["store_and_fwd_name"]): row["trips"]
               for row in indicators.select(results, "K16",
                                            "vendor_store_and_fwd")}
    assert forward == {
        (1, "store and forward trip"): 8989,
        (1, "not a store and forward trip"): 1677314,
        (1, "(missing)"): 327991,
        (2, "store and forward trip"): 6813,
        (2, "not a store and forward trip"): 6683165,
        (2, "(missing)"): 2586802,
        (6, "(missing)"): 23805,
        (7, "store and forward trip"): 432,
        (7, "not a store and forward trip"): 142882}


def test_k17_vendor_trips_per_month(results):
    found = {(row["vendor_id"], row["year_month"]): row["trips"]
             for row in indicators.select(results, "K17", "vendor_month")}
    assert found == {
        (1, "2026-05"): 805221, (1, "2026-06"): 613145,
        (1, "2026-07"): 595928, (2, "2026-05"): 3226209,
        (2, "2026-06"): 3165894, (2, "2026-07"): 2884609,
        (6, "2026-05"): 7643, (6, "2026-06"): 8676, (6, "2026-07"): 7486,
        (7, "2026-05"): 51750, (7, "2026-06"): 49524,
        (7, "2026-07"): 42040}


def test_k18_rate_codes(results):
    rows = indicators.select(results, "K18")
    assert {row["ratecode_name"]: (
        row["ratecode_id"], row["trips"], cents(row["fare_amount_mean"]),
        cents(row["trip_distance_mean"]),
        fraction(row["fare_amount_coverage"]),
        fraction(row["trip_distance_coverage"])) for row in rows} == {
        "Standard rate": (1, 7881389, Decimal("16.70"), Decimal("2.60"),
                          Decimal("1.0000"), Decimal("1.0000")),
        "JFK": (2, 274121, Decimal("68.29"), Decimal("17.16"),
                Decimal("1.0000"), Decimal("1.0000")),
        "Newark": (3, 35304, Decimal("71.55"), Decimal("12.55"),
                   Decimal("1.0000"), Decimal("1.0000")),
        "Nassau or Westchester": (4, 26370, Decimal("111.95"),
                                  Decimal("21.17"), Decimal("1.0000"),
                                  Decimal("1.0000")),
        "Negotiated fare": (5, 106665, Decimal("72.39"), Decimal("4.65"),
                            Decimal("1.0000"), Decimal("1.0000")),
        "Group ride": (6, 3, Decimal("4.66"), Decimal("0.00"),
                       Decimal("1.0000"), Decimal("1.0000")),
        "Null/unknown": (99, 195743, Decimal("30.34"), Decimal("7.09"),
                         Decimal("1.0000"), Decimal("1.0000")),
        "(missing)": (None, 2938598, Decimal("25.63"), Decimal("10.79"),
                      Decimal("1.0000"), Decimal("1.0000"))}
    above = keyed(rows, "ratecode_name")
    assert sum(row["above_review_marker_trips"] for row in rows) == 192
    assert above["(missing)"]["above_review_marker_trips"] == 183


def test_k19_distributions(results):
    months = indicators.select(results, "K19", "month")
    assert [(row["year_month"], cents(row["trip_distance_mean"]),
             cents(row["trip_distance_median"]),
             row["trip_distance_zero_trips"]) for row in months] == [
        ("2026-05", Decimal("4.95"), Decimal("1.87"), 113031),
        ("2026-06", Decimal("5.20"), Decimal("1.82"), 128104),
        ("2026-07", Decimal("5.55"), Decimal("1.90"), 128322)]
    assert [(cents(row["speed_mph_mean"]), cents(row["speed_mph_median"]))
            for row in months] == [
        (Decimal("16.15"), Decimal("8.80")),
        (Decimal("18.17"), Decimal("8.95")),
        (Decimal("19.54"), Decimal("9.32"))]
    boroughs = indicators.select(results, "K19", "pickup_borough")
    weights = [Decimal(row["speed_mph_coverage"]) * row["trips"]
               for row in boroughs]
    assert cents(sum(Decimal(row["speed_mph_mean"]) * weight
                     for row, weight in zip(boroughs, weights))
                 / sum(weights)) == Decimal("17.87")
    assert (sum(row["trip_distance_zero_trips"] for row in boroughs),
            sum(row["passenger_count_zero_trips"] for row in boroughs),
            sum(row["above_review_marker_trips"] for row in boroughs)) == (
        369459, 31551, 192)


def test_k20_flags_per_source_file(results):
    files = indicators.select(results, "K20", "source_month")
    assert [(row["source_month"], row["trips"], row["flagged_trips"],
             row["pickup_without_date_key_trips"]) for row in files] == [
        ("2026-05", 4090836, 78, 13), ("2026-06", 3837248, 85, 16),
        ("2026-07", 3530109, 108, 39)]
    flags = {(row["quality_flag"], row["source_month"]):
             row["flag_occurrences"]
             for row in indicators.select(results, "K20",
                                          "source_month_flag")}
    marker = "above_review_marker:trip_distance"
    assert [flags[marker, month] for month in (
        "2026-05", "2026-06", "2026-07")] == [64, 67, 61]
    assert [flags.get(("dropoff_before_pickup", month)) for month in (
        "2026-05", "2026-06", "2026-07")] == [None, 1, 1]
    assert [flags["pickup_outside_source_month", month] for month in (
        "2026-05", "2026-06", "2026-07")] == [14, 17, 46]


def test_k21_coverage_per_source_file_and_payment_code(results):
    rows = indicators.select(results, "K21", "source_month_payment_type")
    found = keyed(rows, "source_month", "payment_type")
    fields = ("passenger_count", "ratecode_id", "store_and_fwd_flag",
              "congestion_surcharge", "airport_fee")
    for (month, code), row in found.items():
        expected = Decimal("0.0000") if code == 0 else Decimal("1.0000")
        assert [fraction(row[f"{field}_coverage"]) for field in fields] == [
            expected] * len(fields), (month, code)
    assert {month for month, code in found if code == 5} == {"2026-06"}
    for (month, code), row in found.items():
        coverage = row["request_source_coverage"]
        if month == "2026-05":
            assert coverage is None
        else:
            assert fraction(coverage) == (
                Decimal("0.9997") if code == 0 else Decimal("0.0000"))
    for month in ("2026-06", "2026-07"):
        coverage = found[month, 0]["trip_duration_seconds_coverage"]
        assert coverage < 1 and fraction(coverage) == Decimal("1.0000")
        assert indicators.fraction(coverage) == indicators.HIDDEN


def test_k22_request_source_codes(results):
    found = {(row["source_month"], row["request_source"]): row["trips"]
             for row in indicators.select(results, "K22",
                                          "source_month_request_source")}
    assert found == {
        ("2026-06", "A"): 76711, ("2026-07", "A"): 223309,
        ("2026-06", "CC"): 664, ("2026-07", "CC"): 642,
        ("2026-06", "EH0004"): 8107, ("2026-07", "EH0004"): 6409,
        ("2026-07", "EH0010"): 9,
        ("2026-06", "HV0003"): 927698, ("2026-07", "HV0003"): 739048,
        ("2026-06", None): 2824068, ("2026-07", None): 2560692}


def test_the_views_build_on_the_live_results(results):
    for key in indicators.INDICATORS:
        shown = indicators.view(results, key,
                                months=("2026-05", "2026-06", "2026-07"))
        for chart in shown.charts:
            marks = [tuple(row[name] for name in chart.keys)
                     for row in chart.rows]
            assert len(marks) == len(set(marks)), key
    k07 = indicators.view(results, "K07")
    assert k07.charts == () and len(k07.tables[0].rows) == 10
