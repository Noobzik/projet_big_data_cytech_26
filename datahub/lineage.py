"""Ajoute dans DataHub la lignée nyc_raw -> nyc_clean -> fact_trip.

DataHub catalogue les fichiers et les tables, mais il ne voit pas le job
Spark. Ce script déclare donc les liens à la main, pour les mois déjà
présents dans le lac.
"""

import argparse
import sys

from datahub.emitter.mcp import MetadataChangeProposalWrapper
from datahub.emitter.rest_emitter import DatahubRestEmitter
from datahub.metadata.schema_classes import (
    DatasetLineageTypeClass,
    UpstreamClass,
    UpstreamLineageClass,
)

GMS = "http://localhost:18080"
DEFAULT_MONTHS = ("2025-01", "2025-02", "2026-10")


def dataset_urn(platform, name):
    return "urn:li:dataset:(urn:li:dataPlatform:{},{},PROD)".format(platform, name)


def raw_urn(month):
    return dataset_urn("s3", "datalake/nyc_raw/yellow_tripdata_{}.parquet".format(month))


def clean_urn(month):
    return dataset_urn(
        "s3", "datalake/nyc_clean/yellow_tripdata_{}.parquet".format(month)
    )


def fact_urn():
    return dataset_urn("postgres", "nyc_dwh.public.fact_trip")


def emit_lineage(emitter, downstream, upstreams):
    emitter.emit(
        MetadataChangeProposalWrapper(
            entityUrn=downstream,
            aspect=UpstreamLineageClass(
                upstreams=[
                    UpstreamClass(
                        dataset=upstream,
                        type=DatasetLineageTypeClass.TRANSFORMED,
                    )
                    for upstream in upstreams
                ]
            ),
        )
    )


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--months",
        nargs="+",
        default=list(DEFAULT_MONTHS),
        help="mois déjà présents dans nyc_raw et nyc_clean",
    )
    parser.add_argument("--gms", default=GMS, help="URL du service DataHub")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    emitter = DatahubRestEmitter(args.gms)
    for month in args.months:
        emit_lineage(emitter, clean_urn(month), [raw_urn(month)])
        print("{} : nyc_raw -> nyc_clean".format(month))
    emit_lineage(emitter, fact_urn(), [clean_urn(month) for month in args.months])
    print("nyc_clean -> fact_trip")
    return 0


if __name__ == "__main__":
    sys.exit(main())
