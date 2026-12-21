CREATE DATABASE nyc_taxi_source;
CREATE DATABASE nyc_taxi_dw;

-- Base source : table alimentée par Spark
\connect nyc_taxi_source

CREATE SCHEMA IF NOT EXISTS source;

CREATE TABLE IF NOT EXISTS source.yellow_tripdata (
    vendor_id bigint,
    tpep_pickup_datetime timestamp,
    tpep_dropoff_datetime timestamp,
    passenger_count double precision,
    trip_distance double precision,
    ratecode_id double precision,
    store_and_fwd_flag varchar(1),
    pu_location_id bigint,
    do_location_id bigint,
    payment_type bigint,
    fare_amount double precision,
    extra double precision,
    mta_tax double precision,
    tip_amount double precision,
    tolls_amount double precision,
    improvement_surcharge double precision,
    total_amount double precision,
    congestion_surcharge double precision,
    airport_fee double precision,
    cbd_congestion_fee double precision
);

\connect nyc_taxi_dw