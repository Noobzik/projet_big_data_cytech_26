"""Requêtes OLAP paramétrées sur le modèle en flocon nyc_dw."""

import pandas as pd
import streamlit as st

from db import run_query, to_numeric_cols

FILTER_EXPANDING = ("boroughs", "payments", "ratecodes")

BASE_JOINS_AND_WHERE = """
FROM public.fact_trip f
JOIN public.dim_zone z_pu ON f.pu_location_id = z_pu.location_id
JOIN public.dim_borough b_pu ON z_pu.borough_id = b_pu.borough_id
JOIN public.dim_payment_type pt ON f.payment_type_id = pt.payment_type_id
JOIN public.dim_ratecode r ON f.ratecode_id = r.ratecode_id
WHERE f.pickup_date_key BETWEEN :start_key AND :end_key
  AND b_pu.borough_name IN :boroughs
  AND pt.payment_type_name IN :payments
  AND r.ratecode_name IN :ratecodes
"""


def _filter_params(
    start_key: int,
    end_key: int,
    boroughs: tuple[str, ...],
    payments: tuple[str, ...],
    ratecodes: tuple[str, ...],
) -> dict[str, object]:
    return {
        "start_key": start_key,
        "end_key": end_key,
        "boroughs": boroughs,
        "payments": payments,
        "ratecodes": ratecodes,
    }


@st.cache_data(ttl=300)
def load_metadata() -> dict[str, object]:
    """Charge les bornes temporelles, le volume total et les valeurs de filtres."""
    dates_sql = """
        SELECT
            (SELECT full_date FROM public.dim_date
             WHERE date_key = (SELECT MIN(pickup_date_key) FROM public.fact_trip)) AS min_date,
            (SELECT full_date FROM public.dim_date
             WHERE date_key = (SELECT MAX(pickup_date_key) FROM public.fact_trip)) AS max_date,
            (SELECT COUNT(*) FROM public.fact_trip) AS total_rows
    """
    boroughs_sql = "SELECT borough_name FROM public.dim_borough ORDER BY borough_name"
    payments_sql = (
        "SELECT payment_type_name FROM public.dim_payment_type ORDER BY payment_type_id"
    )
    ratecodes_sql = (
        "SELECT ratecode_name FROM public.dim_ratecode ORDER BY ratecode_id"
    )

    dates_df = run_query(dates_sql)
    boroughs_df = run_query(boroughs_sql)
    payments_df = run_query(payments_sql)
    ratecodes_df = run_query(ratecodes_sql)

    return {
        "min_date": dates_df.loc[0, "min_date"],
        "max_date": dates_df.loc[0, "max_date"],
        "total_rows": int(dates_df.loc[0, "total_rows"]),
        "boroughs": boroughs_df["borough_name"].tolist(),
        "payments": payments_df["payment_type_name"].tolist(),
        "ratecodes": ratecodes_df["ratecode_name"].tolist(),
    }


@st.cache_data(ttl=300)
def load_kpis(
    start_key: int,
    end_key: int,
    boroughs: tuple[str, ...],
    payments: tuple[str, ...],
    ratecodes: tuple[str, ...],
) -> pd.Series:
    """Calcule les indicateurs clés globaux pour les filtres actifs."""
    sql = f"""
        SELECT
            COUNT(*) AS total_trips,
            COALESCE(SUM(f.total_amount), 0) AS total_revenue,
            COALESCE(AVG(f.total_amount), 0) AS avg_total,
            COALESCE(AVG(f.trip_distance), 0) AS avg_distance,
            COALESCE(AVG(f.trip_duration_minutes), 0) AS avg_duration,
            COALESCE(SUM(f.trip_distance) / NULLIF(SUM(f.trip_duration_minutes) / 60.0, 0), 0)
                AS avg_speed_mph,
            COALESCE(AVG(f.passenger_count), 0) AS avg_passengers,
            COALESCE(AVG(
                CASE WHEN pt.payment_type_id = 1 AND f.fare_amount > 0
                     THEN f.tip_amount / f.fare_amount * 100.0
                END
            ), 0) AS avg_tip_pct_card
        {BASE_JOINS_AND_WHERE}
    """
    df = run_query(
        sql,
        _filter_params(start_key, end_key, boroughs, payments, ratecodes),
        FILTER_EXPANDING,
    )
    cols = [
        "total_trips",
        "total_revenue",
        "avg_total",
        "avg_distance",
        "avg_duration",
        "avg_speed_mph",
        "avg_passengers",
        "avg_tip_pct_card",
    ]
    return to_numeric_cols(df, cols).iloc[0]


@st.cache_data(ttl=300)
def load_daily_trend(
    start_key: int,
    end_key: int,
    boroughs: tuple[str, ...],
    payments: tuple[str, ...],
    ratecodes: tuple[str, ...],
) -> pd.DataFrame:
    """Agrège les courses et le chiffre d'affaires par jour."""
    sql = f"""
        SELECT
            d.full_date,
            d.is_weekend,
            COUNT(*) AS nb_courses,
            SUM(f.total_amount) AS chiffre_affaires,
            AVG(f.total_amount) AS prix_moyen
        FROM public.fact_trip f
        JOIN public.dim_date d ON f.pickup_date_key = d.date_key
        JOIN public.dim_zone z_pu ON f.pu_location_id = z_pu.location_id
        JOIN public.dim_borough b_pu ON z_pu.borough_id = b_pu.borough_id
        JOIN public.dim_payment_type pt ON f.payment_type_id = pt.payment_type_id
        JOIN public.dim_ratecode r ON f.ratecode_id = r.ratecode_id
        WHERE f.pickup_date_key BETWEEN :start_key AND :end_key
          AND b_pu.borough_name IN :boroughs
          AND pt.payment_type_name IN :payments
          AND r.ratecode_name IN :ratecodes
        GROUP BY d.full_date, d.is_weekend
        ORDER BY d.full_date
    """
    df = run_query(
        sql,
        _filter_params(start_key, end_key, boroughs, payments, ratecodes),
        FILTER_EXPANDING,
    )
    df = to_numeric_cols(df, ["nb_courses", "chiffre_affaires", "prix_moyen"])
    if not df.empty:
        df["full_date"] = pd.to_datetime(df["full_date"])
    return df


@st.cache_data(ttl=300)
def load_monthly_trend(
    start_key: int,
    end_key: int,
    boroughs: tuple[str, ...],
    payments: tuple[str, ...],
    ratecodes: tuple[str, ...],
) -> pd.DataFrame:
    """Agrège les courses par mois/trimestre/année via le flocon calendrier."""
    sql = f"""
        SELECT
            y.year_id,
            q.quarter_label,
            mo.month_key,
            mo.month_name,
            COUNT(*) AS nb_courses,
            SUM(f.total_amount) AS chiffre_affaires,
            AVG(f.total_amount) AS prix_moyen
        FROM public.fact_trip f
        JOIN public.dim_date d ON f.pickup_date_key = d.date_key
        JOIN public.dim_month mo ON d.month_key = mo.month_key
        JOIN public.dim_quarter q ON mo.quarter_key = q.quarter_key
        JOIN public.dim_year y ON q.year_id = y.year_id
        JOIN public.dim_zone z_pu ON f.pu_location_id = z_pu.location_id
        JOIN public.dim_borough b_pu ON z_pu.borough_id = b_pu.borough_id
        JOIN public.dim_payment_type pt ON f.payment_type_id = pt.payment_type_id
        JOIN public.dim_ratecode r ON f.ratecode_id = r.ratecode_id
        WHERE f.pickup_date_key BETWEEN :start_key AND :end_key
          AND b_pu.borough_name IN :boroughs
          AND pt.payment_type_name IN :payments
          AND r.ratecode_name IN :ratecodes
        GROUP BY y.year_id, q.quarter_label, mo.month_key, mo.month_name
        ORDER BY mo.month_key
    """
    df = run_query(
        sql,
        _filter_params(start_key, end_key, boroughs, payments, ratecodes),
        FILTER_EXPANDING,
    )
    return to_numeric_cols(
        df, ["year_id", "month_key", "nb_courses", "chiffre_affaires", "prix_moyen"]
    )


@st.cache_data(ttl=300)
def load_time_patterns(
    start_key: int,
    end_key: int,
    boroughs: tuple[str, ...],
    payments: tuple[str, ...],
    ratecodes: tuple[str, ...],
) -> pd.DataFrame:
    """Agrège l'activité par jour de semaine, heure et tranche de journée."""
    sql = f"""
        SELECT
            d.day_of_week,
            d.day_name,
            d.is_weekend,
            t.hour_of_day,
            dp.period_name,
            COUNT(*) AS nb_courses,
            SUM(f.total_amount) AS chiffre_affaires,
            SUM(f.trip_distance) AS distance_totale,
            SUM(f.trip_duration_minutes) AS duree_totale
        FROM public.fact_trip f
        JOIN public.dim_date d ON f.pickup_date_key = d.date_key
        JOIN public.dim_time t ON f.pickup_time_key = t.time_key
        JOIN public.dim_day_period dp ON t.day_period_id = dp.day_period_id
        JOIN public.dim_zone z_pu ON f.pu_location_id = z_pu.location_id
        JOIN public.dim_borough b_pu ON z_pu.borough_id = b_pu.borough_id
        JOIN public.dim_payment_type pt ON f.payment_type_id = pt.payment_type_id
        JOIN public.dim_ratecode r ON f.ratecode_id = r.ratecode_id
        WHERE f.pickup_date_key BETWEEN :start_key AND :end_key
          AND b_pu.borough_name IN :boroughs
          AND pt.payment_type_name IN :payments
          AND r.ratecode_name IN :ratecodes
        GROUP BY d.day_of_week, d.day_name, d.is_weekend, t.hour_of_day, dp.period_name
        ORDER BY d.day_of_week, t.hour_of_day
    """
    df = run_query(
        sql,
        _filter_params(start_key, end_key, boroughs, payments, ratecodes),
        FILTER_EXPANDING,
    )
    return to_numeric_cols(
        df,
        [
            "day_of_week",
            "hour_of_day",
            "nb_courses",
            "chiffre_affaires",
            "distance_totale",
            "duree_totale",
        ],
    )


@st.cache_data(ttl=300)
def load_geo_zones(
    start_key: int,
    end_key: int,
    boroughs: tuple[str, ...],
    payments: tuple[str, ...],
    ratecodes: tuple[str, ...],
) -> pd.DataFrame:
    """Agrège le volume et les montants par zone de départ et zone de service."""
    sql = f"""
        SELECT
            z_pu.zone_name,
            b_pu.borough_name,
            sz.service_zone_name,
            COUNT(*) AS nb_courses,
            SUM(f.total_amount) AS chiffre_affaires,
            SUM(f.trip_distance) AS distance_totale,
            SUM(f.trip_duration_minutes) AS duree_totale
        FROM public.fact_trip f
        JOIN public.dim_zone z_pu ON f.pu_location_id = z_pu.location_id
        JOIN public.dim_borough b_pu ON z_pu.borough_id = b_pu.borough_id
        JOIN public.dim_service_zone sz ON z_pu.service_zone_id = sz.service_zone_id
        JOIN public.dim_payment_type pt ON f.payment_type_id = pt.payment_type_id
        JOIN public.dim_ratecode r ON f.ratecode_id = r.ratecode_id
        WHERE f.pickup_date_key BETWEEN :start_key AND :end_key
          AND b_pu.borough_name IN :boroughs
          AND pt.payment_type_name IN :payments
          AND r.ratecode_name IN :ratecodes
        GROUP BY z_pu.zone_name, b_pu.borough_name, sz.service_zone_name
        ORDER BY nb_courses DESC
    """
    df = run_query(
        sql,
        _filter_params(start_key, end_key, boroughs, payments, ratecodes),
        FILTER_EXPANDING,
    )
    return to_numeric_cols(
        df, ["nb_courses", "chiffre_affaires", "distance_totale", "duree_totale"]
    )


@st.cache_data(ttl=300)
def load_od_matrix(
    start_key: int,
    end_key: int,
    boroughs: tuple[str, ...],
    payments: tuple[str, ...],
    ratecodes: tuple[str, ...],
) -> pd.DataFrame:
    """Agrège les flux Origine -> Destination entre arrondissements."""
    sql = f"""
        SELECT
            b_pu.borough_name AS pu_borough,
            b_do.borough_name AS do_borough,
            COUNT(*) AS nb_courses,
            AVG(f.total_amount) AS prix_moyen
        FROM public.fact_trip f
        JOIN public.dim_zone z_pu ON f.pu_location_id = z_pu.location_id
        JOIN public.dim_borough b_pu ON z_pu.borough_id = b_pu.borough_id
        JOIN public.dim_zone z_do ON f.do_location_id = z_do.location_id
        JOIN public.dim_borough b_do ON z_do.borough_id = b_do.borough_id
        JOIN public.dim_payment_type pt ON f.payment_type_id = pt.payment_type_id
        JOIN public.dim_ratecode r ON f.ratecode_id = r.ratecode_id
        WHERE f.pickup_date_key BETWEEN :start_key AND :end_key
          AND b_pu.borough_name IN :boroughs
          AND pt.payment_type_name IN :payments
          AND r.ratecode_name IN :ratecodes
        GROUP BY b_pu.borough_name, b_do.borough_name
        ORDER BY nb_courses DESC
    """
    df = run_query(
        sql,
        _filter_params(start_key, end_key, boroughs, payments, ratecodes),
        FILTER_EXPANDING,
    )
    return to_numeric_cols(df, ["nb_courses", "prix_moyen"])


@st.cache_data(ttl=300)
def load_top_routes(
    start_key: int,
    end_key: int,
    boroughs: tuple[str, ...],
    payments: tuple[str, ...],
    ratecodes: tuple[str, ...],
) -> pd.DataFrame:
    """Retourne les 20 trajets Zone -> Zone les plus fréquents."""
    sql = f"""
        SELECT
            z_pu.zone_name || ' (' || b_pu.borough_name || ')' AS depart,
            z_do.zone_name || ' (' || b_do.borough_name || ')' AS arrivee,
            COUNT(*) AS nb_courses,
            ROUND(AVG(f.total_amount), 2) AS prix_moyen,
            ROUND(AVG(f.trip_distance), 2) AS distance_moyenne,
            ROUND(AVG(f.trip_duration_minutes), 1) AS duree_moyenne
        FROM public.fact_trip f
        JOIN public.dim_zone z_pu ON f.pu_location_id = z_pu.location_id
        JOIN public.dim_borough b_pu ON z_pu.borough_id = b_pu.borough_id
        JOIN public.dim_zone z_do ON f.do_location_id = z_do.location_id
        JOIN public.dim_borough b_do ON z_do.borough_id = b_do.borough_id
        JOIN public.dim_payment_type pt ON f.payment_type_id = pt.payment_type_id
        JOIN public.dim_ratecode r ON f.ratecode_id = r.ratecode_id
        WHERE f.pickup_date_key BETWEEN :start_key AND :end_key
          AND b_pu.borough_name IN :boroughs
          AND pt.payment_type_name IN :payments
          AND r.ratecode_name IN :ratecodes
        GROUP BY z_pu.zone_name, b_pu.borough_name, z_do.zone_name, b_do.borough_name
        ORDER BY nb_courses DESC
        LIMIT 20
    """
    df = run_query(
        sql,
        _filter_params(start_key, end_key, boroughs, payments, ratecodes),
        FILTER_EXPANDING,
    )
    return to_numeric_cols(
        df, ["nb_courses", "prix_moyen", "distance_moyenne", "duree_moyenne"]
    )


@st.cache_data(ttl=300)
def load_business_breakdowns(
    start_key: int,
    end_key: int,
    boroughs: tuple[str, ...],
    payments: tuple[str, ...],
    ratecodes: tuple[str, ...],
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.Series]:
    """Charge les ventilations paiements, tarifs, passagers et composantes du prix."""
    params = _filter_params(start_key, end_key, boroughs, payments, ratecodes)

    pay_sql = f"""
        SELECT
            pt.payment_type_name,
            COUNT(*) AS nb_courses,
            SUM(f.total_amount) AS chiffre_affaires,
            SUM(f.tip_amount) AS total_pourboires,
            SUM(CASE WHEN f.tip_amount > 0 THEN 1 ELSE 0 END) AS nb_avec_pourboire
        {BASE_JOINS_AND_WHERE}
        GROUP BY pt.payment_type_name
        ORDER BY nb_courses DESC
    """
    rate_sql = f"""
        SELECT
            r.ratecode_name,
            COUNT(*) AS nb_courses,
            SUM(f.total_amount) AS chiffre_affaires,
            SUM(f.trip_distance) AS distance_totale,
            SUM(f.trip_duration_minutes) AS duree_totale
        {BASE_JOINS_AND_WHERE}
        GROUP BY r.ratecode_name
        ORDER BY nb_courses DESC
    """
    pass_sql = f"""
        SELECT
            f.passenger_count,
            COUNT(*) AS nb_courses,
            AVG(f.total_amount) AS prix_moyen
        {BASE_JOINS_AND_WHERE}
        GROUP BY f.passenger_count
        ORDER BY f.passenger_count
    """
    comp_sql = f"""
        SELECT
            COALESCE(AVG(f.fare_amount), 0) AS fare_amount,
            COALESCE(AVG(f.tip_amount), 0) AS tip_amount,
            COALESCE(AVG(f.congestion_surcharge), 0) AS congestion_surcharge,
            COALESCE(AVG(f.tolls_amount), 0) AS tolls_amount,
            COALESCE(AVG(f.extra), 0) AS extra,
            COALESCE(AVG(f.improvement_surcharge), 0) AS improvement_surcharge,
            COALESCE(AVG(f.mta_tax), 0) AS mta_tax,
            COALESCE(AVG(f.airport_fee), 0) AS airport_fee,
            COALESCE(AVG(f.cbd_congestion_fee), 0) AS cbd_congestion_fee
        {BASE_JOINS_AND_WHERE}
    """

    pay_df = to_numeric_cols(
        run_query(pay_sql, params, FILTER_EXPANDING),
        ["nb_courses", "chiffre_affaires", "total_pourboires", "nb_avec_pourboire"],
    )
    rate_df = to_numeric_cols(
        run_query(rate_sql, params, FILTER_EXPANDING),
        ["nb_courses", "chiffre_affaires", "distance_totale", "duree_totale"],
    )
    pass_df = to_numeric_cols(
        run_query(pass_sql, params, FILTER_EXPANDING),
        ["passenger_count", "nb_courses", "prix_moyen"],
    )
    comp_cols = [
        "fare_amount",
        "tip_amount",
        "congestion_surcharge",
        "tolls_amount",
        "extra",
        "improvement_surcharge",
        "mta_tax",
        "airport_fee",
        "cbd_congestion_fee",
    ]
    comp_series = to_numeric_cols(
        run_query(comp_sql, params, FILTER_EXPANDING), comp_cols
    ).iloc[0]

    return pay_df, rate_df, pass_df, comp_series


@st.cache_data(ttl=300)
def load_quality_and_ops(
    start_key: int,
    end_key: int,
    boroughs: tuple[str, ...],
    payments: tuple[str, ...],
    ratecodes: tuple[str, ...],
) -> tuple[pd.Series, pd.DataFrame, pd.DataFrame]:
    """Charge l'audit qualité métier, les fournisseurs TPEP et le flag hors ligne."""
    params = _filter_params(start_key, end_key, boroughs, payments, ratecodes)

    quality_sql = f"""
        SELECT
            COUNT(*) AS nb_total,
            SUM(
                CASE WHEN ABS(
                    f.total_amount - (
                        f.fare_amount + f.extra + f.mta_tax + f.tip_amount
                        + f.tolls_amount + f.improvement_surcharge
                        + f.congestion_surcharge + f.airport_fee
                        + f.cbd_congestion_fee
                    )
                ) > 0.05 THEN 1 ELSE 0 END
            ) AS nb_ecart_total,
            SUM(
                CASE WHEN (f.trip_distance / NULLIF(f.trip_duration_minutes / 60.0, 0)) > 60
                     THEN 1 ELSE 0 END
            ) AS nb_vitesse_gt_60,
            SUM(
                CASE WHEN (f.trip_distance / NULLIF(f.trip_duration_minutes / 60.0, 0)) < 1
                     THEN 1 ELSE 0 END
            ) AS nb_vitesse_lt_1,
            SUM(
                CASE WHEN f.pu_location_id IN (264, 265) OR f.do_location_id IN (264, 265)
                     THEN 1 ELSE 0 END
            ) AS nb_zone_inconnue,
            SUM(CASE WHEN f.pu_location_id = f.do_location_id THEN 1 ELSE 0 END)
                AS nb_intra_zone,
            SUM(CASE WHEN f.ratecode_id = 2 AND f.airport_fee = 0 THEN 1 ELSE 0 END)
                AS nb_jfk_sans_fee,
            SUM(CASE WHEN pt.payment_type_id = 1 THEN 1 ELSE 0 END) AS nb_cb_total,
            SUM(CASE WHEN pt.payment_type_id = 1 AND f.tip_amount > 0 THEN 1 ELSE 0 END)
                AS nb_cb_tip,
            SUM(CASE WHEN pt.payment_type_id = 2 THEN 1 ELSE 0 END) AS nb_cash_total,
            SUM(CASE WHEN pt.payment_type_id = 2 AND f.tip_amount > 0 THEN 1 ELSE 0 END)
                AS nb_cash_tip
        {BASE_JOINS_AND_WHERE}
    """
    vendor_sql = f"""
        SELECT
            v.vendor_short_name,
            v.vendor_name,
            COUNT(*) AS nb_courses,
            ROUND(AVG(f.total_amount), 2) AS prix_moyen,
            ROUND(AVG(f.trip_distance), 2) AS distance_moyenne
        FROM public.fact_trip f
        JOIN public.dim_vendor v ON f.vendor_id = v.vendor_id
        JOIN public.dim_zone z_pu ON f.pu_location_id = z_pu.location_id
        JOIN public.dim_borough b_pu ON z_pu.borough_id = b_pu.borough_id
        JOIN public.dim_payment_type pt ON f.payment_type_id = pt.payment_type_id
        JOIN public.dim_ratecode r ON f.ratecode_id = r.ratecode_id
        WHERE f.pickup_date_key BETWEEN :start_key AND :end_key
          AND b_pu.borough_name IN :boroughs
          AND pt.payment_type_name IN :payments
          AND r.ratecode_name IN :ratecodes
        GROUP BY v.vendor_short_name, v.vendor_name
        ORDER BY nb_courses DESC
    """
    flag_sql = f"""
        SELECT
            sf.flag_code,
            sf.flag_label,
            COUNT(*) AS nb_courses
        FROM public.fact_trip f
        JOIN public.dim_store_flag sf ON f.store_and_fwd_flag = sf.flag_code
        JOIN public.dim_zone z_pu ON f.pu_location_id = z_pu.location_id
        JOIN public.dim_borough b_pu ON z_pu.borough_id = b_pu.borough_id
        JOIN public.dim_payment_type pt ON f.payment_type_id = pt.payment_type_id
        JOIN public.dim_ratecode r ON f.ratecode_id = r.ratecode_id
        WHERE f.pickup_date_key BETWEEN :start_key AND :end_key
          AND b_pu.borough_name IN :boroughs
          AND pt.payment_type_name IN :payments
          AND r.ratecode_name IN :ratecodes
        GROUP BY sf.flag_code, sf.flag_label
        ORDER BY nb_courses DESC
    """

    q_cols = [
        "nb_total",
        "nb_ecart_total",
        "nb_vitesse_gt_60",
        "nb_vitesse_lt_1",
        "nb_zone_inconnue",
        "nb_intra_zone",
        "nb_jfk_sans_fee",
        "nb_cb_total",
        "nb_cb_tip",
        "nb_cash_total",
        "nb_cash_tip",
    ]
    quality_row = to_numeric_cols(
        run_query(quality_sql, params, FILTER_EXPANDING), q_cols
    ).iloc[0]
    vendor_df = to_numeric_cols(
        run_query(vendor_sql, params, FILTER_EXPANDING),
        ["nb_courses", "prix_moyen", "distance_moyenne"],
    )
    flag_df = to_numeric_cols(
        run_query(flag_sql, params, FILTER_EXPANDING), ["nb_courses"]
    )
    return quality_row, vendor_df, flag_df