"""Copy months of clean trips from the data lake (nyc-clean) to the local cache.

Example
-------
    uv run python scripts/prepare_data.py --months 2024-02 2024-03 2024-04
"""

import argparse

from taxi_fare import data


def parse_args():
    """Read the command line.

    Returns
    -------
    argparse.Namespace
        Parsed arguments.
    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--months", nargs="+", required=True, metavar="YYYY-MM",
                        help="months to copy")
    parser.add_argument("--refresh", action="store_true",
                        help="read the data lake again even if a month is already cached")
    return parser.parse_args()


def main():
    """Cache each month and print its number of trips."""
    args = parse_args()
    for month in args.months:
        year, month_number = data.parse_month(month)
        trips = data.load_month(year, month_number, refresh=args.refresh)
        print(f"{month}: {len(trips):>10,} trips -> {data.cache_path(year, month_number)}")


if __name__ == "__main__":
    main()
