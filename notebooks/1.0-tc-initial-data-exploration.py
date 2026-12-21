import marimo

__generated_with = "0.26.1"
app = marimo.App(width="full")


@app.cell
def _():
    import os

    import marimo as mo
    import pandas as pd
    import plotly.express as px
    from sqlalchemy import bindparam, create_engine, text
    from sqlalchemy.engine import URL

    return URL, bindparam, create_engine, mo, os, pd, px, text


@app.cell(hide_code=True)
def _(mo):
    mo.md("""
    # NYC Yellow Taxi — Analyse Exploratoire (EDA)
    *Data Engineering pour l'IA — Exercice 4 · Source : PostgreSQL (`nyc_dw`, modèle en flocon)*

    Ce notebook interroge directement le Data Warehouse alimenté par la branche 2 afin
    d'explorer les dynamiques temporelles, géographiques et tarifaires, vérifier la qualité
    des données et préparer la sélection de variables du modèle de prix (exercice 5).
    """)


@app.cell
def _(URL, create_engine, os):
    _url = URL.create(
        drivername="postgresql+psycopg2",
        username=os.getenv("POSTGRES_USER", "postgres"),
        password=os.getenv("POSTGRES_PASSWORD", "postgres"),
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=int(os.getenv("POSTGRES_PORT", "5432")),
        database=os.getenv("POSTGRES_DB", "nyc_dw"),
    )
    engine = create_engine(_url, pool_pre_ping=True)
    return (engine,)


@app.cell
def _(engine, mo, pd, text):
    def _load_metadata():
        _dates_sql = text(
            """
            SELECT
                (SELECT full_date FROM public.dim_date
                 WHERE date_key = (SELECT MIN(pickup_date_key) FROM public.fact_trip)) AS min_date,
                (SELECT full_date FROM public.dim_date
                 WHERE date_key = (SELECT MAX(pickup_date_key) FROM public.fact_trip)) AS max_date,
                (SELECT COUNT(*) FROM public.fact_trip) AS total_rows
            """
        )
        _boroughs_sql = text(
            """
            SELECT borough_name
            FROM public.dim_borough
            ORDER BY borough_name
            """
        )
        _payments_sql = text(
            """
            SELECT payment_type_name
            FROM public.dim_payment_type
            WHERE payment_type_id IN (1, 2, 3, 4)
            ORDER BY payment_type_id
            """
        )
        with engine.connect() as _conn:
            _dates_df = pd.read_sql(_dates_sql, _conn)
            _boroughs_df = pd.read_sql(_boroughs_sql, _conn)
            _payments_df = pd.read_sql(_payments_sql, _conn)

        return (
            _dates_df.loc[0, "min_date"],
            _dates_df.loc[0, "max_date"],
            int(_dates_df.loc[0, "total_rows"]),
            _boroughs_df["borough_name"].tolist(),
            _payments_df["payment_type_name"].tolist(),
        )

    _meta_error = None
    _meta_result = None
    try:
        _meta_result = _load_metadata()
    except Exception as _exc:
        _meta_error = str(_exc)

    mo.stop(
        _meta_error is not None,
        mo.callout(
            mo.md(
                f"**Connexion PostgreSQL impossible.** Vérifiez que `postgres_dw` est démarré "
                f"et que le port `5432` est accessible.\n\n`{_meta_error}`"
            ),
            kind="danger",
        ),
    )

    _min_raw, _max_raw, total_db_rows, all_boroughs, all_payments = _meta_result

    mo.stop(
        total_db_rows == 0 or _min_raw is None or _max_raw is None,
        mo.callout(
            mo.md(
                "La table `public.fact_trip` est vide. Lancez d'abord la **branche 2** "
                "de l'exercice 2 pour alimenter le Data Warehouse."
            ),
            kind="warn",
        ),
    )

    min_d = pd.to_datetime(_min_raw).date()
    max_d = pd.to_datetime(_max_raw).date()
    return all_boroughs, all_payments, max_d, min_d, total_db_rows


@app.cell
def _(all_boroughs, all_payments, max_d, min_d, mo, total_db_rows):
    date_picker = mo.ui.date_range(
        start=min_d,
        stop=max_d,
        value=(min_d, max_d),
        label="Période de prise en charge",
    )
    borough_filter = mo.ui.multiselect(
        options=all_boroughs,
        value=all_boroughs,
        label="Arrondissements de départ",
    )
    payment_filter = mo.ui.multiselect(
        options=all_payments,
        value=all_payments,
        label="Modes de paiement",
    )
    sample_slider = mo.ui.slider(
        start=2000,
        stop=40000,
        step=2000,
        value=10000,
        label="Échantillon EDA fine / ML (lignes max)",
    )

    _total_str = f"{total_db_rows:,}".replace(",", " ")
    mo.callout(
        mo.vstack(
            [
                mo.md(
                    f"**Filtres globaux** — `{_total_str}` courses disponibles en base "
                    f"(du `{min_d}` au `{max_d}`)"
                ),
                mo.hstack(
                    [date_picker, borough_filter, payment_filter, sample_slider],
                    justify="start",
                    gap=1.5,
                    wrap=True,
                ),
            ]
        ),
        kind="neutral",
    )
    return borough_filter, date_picker, payment_filter, sample_slider


@app.cell
def _(
    bindparam,
    borough_filter,
    date_picker,
    engine,
    mo,
    payment_filter,
    pd,
    text,
):
    _date_val = date_picker.value
    mo.stop(
        not _date_val or len(_date_val) != 2 or _date_val[0] is None or _date_val[1] is None,
        mo.callout("Sélectionnez une date de début et une date de fin valides.", kind="warn"),
    )

    _start_d, _end_d = _date_val
    selected_boroughs = list(borough_filter.value)
    selected_payments = list(payment_filter.value)

    mo.stop(
        not selected_boroughs or not selected_payments,
        mo.callout(
            "Sélectionnez au moins un arrondissement et un mode de paiement.",
            kind="warn",
        ),
    )

    start_key = int(_start_d.strftime("%Y%m%d"))
    end_key = int(_end_d.strftime("%Y%m%d"))

    def to_numeric_cols(df, cols):
        """Convertit les colonnes Decimal / NUMERIC PostgreSQL en float pandas."""
        _out = df.copy()
        for _c in cols:
            if _c in _out.columns:
                _out[_c] = pd.to_numeric(_out[_c], errors="coerce").fillna(0.0)
        return _out

    def query_filtered(sql_str, extra_params=None):
        """Exécute une requête SQL paramétrée en utilisant les filtres actifs."""
        _stmt = text(sql_str).bindparams(
            bindparam("boroughs", expanding=True),
            bindparam("payments", expanding=True),
        )
        _params = {
            "start_key": start_key,
            "end_key": end_key,
            "boroughs": selected_boroughs,
            "payments": selected_payments,
        }
        if extra_params:
            _params.update(extra_params)
        with engine.connect() as _conn:
            return pd.read_sql(_stmt, _conn, params=_params)

    return query_filtered, selected_payments, to_numeric_cols


@app.cell
def _(mo, query_filtered, selected_payments, to_numeric_cols):
    _kpi_sql = """
    SELECT
        COUNT(*) AS total_trips,
        COALESCE(SUM(f.total_amount), 0) AS total_revenue,
        COALESCE(AVG(f.total_amount), 0) AS avg_total,
        COALESCE(AVG(f.trip_distance), 0) AS avg_distance,
        COALESCE(AVG(f.trip_duration_minutes), 0) AS avg_duration,
        COALESCE(AVG(
            CASE WHEN f.trip_duration_minutes > 0
                 THEN f.trip_distance / (f.trip_duration_minutes / 60.0)
            END
        ), 0) AS avg_speed_mph,
        COALESCE(AVG(f.passenger_count), 0) AS avg_passengers,
        COALESCE(AVG(
            CASE WHEN pt.payment_type_id = 1 AND f.fare_amount > 0
                 THEN f.tip_amount / f.fare_amount * 100.0
            END
        ), 0) AS avg_tip_pct_card
    FROM public.fact_trip f
    JOIN public.dim_zone z_pu ON f.pu_location_id = z_pu.location_id
    JOIN public.dim_borough b_pu ON z_pu.borough_id = b_pu.borough_id
    JOIN public.dim_payment_type pt ON f.payment_type_id = pt.payment_type_id
    WHERE f.pickup_date_key BETWEEN :start_key AND :end_key
      AND b_pu.borough_name IN :boroughs
      AND pt.payment_type_name IN :payments
    """
    _kpi_df = to_numeric_cols(
        query_filtered(_kpi_sql),
        [
            "total_trips",
            "total_revenue",
            "avg_total",
            "avg_distance",
            "avg_duration",
            "avg_speed_mph",
            "avg_passengers",
            "avg_tip_pct_card",
        ],
    )
    kpi_row = _kpi_df.iloc[0]
    total_trips = int(kpi_row["total_trips"])

    mo.stop(
        total_trips == 0,
        mo.callout("Aucune course ne correspond aux filtres sélectionnés.", kind="info"),
    )

    _tip_str = (
        f"{kpi_row['avg_tip_pct_card']:.1f} %"
        if "Credit card" in selected_payments
        else "N/A"
    )
    _trips_str = f"{total_trips:,}".replace(",", " ")
    _rev_str = f"${kpi_row['total_revenue']:,.0f}".replace(",", " ")

    mo.vstack(
        [
            mo.hstack(
                [
                    mo.stat(value=_trips_str, label="Courses", bordered=True),
                    mo.stat(value=_rev_str, label="Revenu total", bordered=True),
                    mo.stat(value=f"${kpi_row['avg_total']:.2f}", label="Prix moyen", bordered=True),
                    mo.stat(
                        value=_tip_str,
                        label="Pourboire moyen (CB)",
                        caption="% du fare_amount",
                        bordered=True,
                    ),
                ],
                widths="equal",
                gap=0.75,
            ),
            mo.hstack(
                [
                    mo.stat(value=f"{kpi_row['avg_distance']:.2f} mi", label="Distance moyenne", bordered=True),
                    mo.stat(value=f"{kpi_row['avg_duration']:.1f} min", label="Durée moyenne", bordered=True),
                    mo.stat(value=f"{kpi_row['avg_speed_mph']:.1f} mph", label="Vitesse moyenne", bordered=True),
                    mo.stat(value=f"{kpi_row['avg_passengers']:.2f}", label="Passagers / course", bordered=True),
                ],
                widths="equal",
                gap=0.75,
            ),
        ],
        gap=0.75,
    )
    return (total_trips,)


@app.cell
def _(query_filtered, to_numeric_cols):
    _daily_sql = """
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
    WHERE f.pickup_date_key BETWEEN :start_key AND :end_key
      AND b_pu.borough_name IN :boroughs
      AND pt.payment_type_name IN :payments
    GROUP BY d.full_date, d.is_weekend
    ORDER BY d.full_date
    """
    daily_df = to_numeric_cols(
        query_filtered(_daily_sql),
        ["nb_courses", "chiffre_affaires", "prix_moyen"],
    )

    _time_sql = """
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
    WHERE f.pickup_date_key BETWEEN :start_key AND :end_key
      AND b_pu.borough_name IN :boroughs
      AND pt.payment_type_name IN :payments
    GROUP BY d.day_of_week, d.day_name, d.is_weekend, t.hour_of_day, dp.period_name
    ORDER BY d.day_of_week, t.hour_of_day
    """
    time_patterns_df = to_numeric_cols(
        query_filtered(_time_sql),
        ["day_of_week", "hour_of_day", "nb_courses", "chiffre_affaires", "distance_totale", "duree_totale"],
    )
    return daily_df, time_patterns_df


@app.cell
def _(query_filtered, to_numeric_cols):
    _zones_sql = """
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
    WHERE f.pickup_date_key BETWEEN :start_key AND :end_key
      AND b_pu.borough_name IN :boroughs
      AND pt.payment_type_name IN :payments
    GROUP BY z_pu.zone_name, b_pu.borough_name, sz.service_zone_name
    ORDER BY nb_courses DESC
    """
    zones_df = to_numeric_cols(
        query_filtered(_zones_sql),
        ["nb_courses", "chiffre_affaires", "distance_totale", "duree_totale"],
    )

    _od_sql = """
    SELECT
        b_pu.borough_name AS pu_borough,
        b_do.borough_name AS do_borough,
        COUNT(*) AS nb_courses,
        AVG(f.total_amount) AS prix_moyen,
        AVG(f.trip_distance) AS distance_moyenne
    FROM public.fact_trip f
    JOIN public.dim_zone z_pu ON f.pu_location_id = z_pu.location_id
    JOIN public.dim_borough b_pu ON z_pu.borough_id = b_pu.borough_id
    JOIN public.dim_zone z_do ON f.do_location_id = z_do.location_id
    JOIN public.dim_borough b_do ON z_do.borough_id = b_do.borough_id
    JOIN public.dim_payment_type pt ON f.payment_type_id = pt.payment_type_id
    WHERE f.pickup_date_key BETWEEN :start_key AND :end_key
      AND b_pu.borough_name IN :boroughs
      AND pt.payment_type_name IN :payments
    GROUP BY b_pu.borough_name, b_do.borough_name
    ORDER BY nb_courses DESC
    """
    od_df = to_numeric_cols(
        query_filtered(_od_sql),
        ["nb_courses", "prix_moyen", "distance_moyenne"],
    )
    return od_df, zones_df


@app.cell
def _(query_filtered, to_numeric_cols):
    _pay_sql = """
    SELECT
        pt.payment_type_name,
        COUNT(*) AS nb_courses,
        SUM(f.total_amount) AS chiffre_affaires,
        SUM(f.tip_amount) AS total_pourboires,
        SUM(CASE WHEN f.tip_amount > 0 THEN 1 ELSE 0 END) AS nb_avec_pourboire
    FROM public.fact_trip f
    JOIN public.dim_zone z_pu ON f.pu_location_id = z_pu.location_id
    JOIN public.dim_borough b_pu ON z_pu.borough_id = b_pu.borough_id
    JOIN public.dim_payment_type pt ON f.payment_type_id = pt.payment_type_id
    WHERE f.pickup_date_key BETWEEN :start_key AND :end_key
      AND b_pu.borough_name IN :boroughs
      AND pt.payment_type_name IN :payments
    GROUP BY pt.payment_type_name
    ORDER BY nb_courses DESC
    """
    pay_df = to_numeric_cols(
        query_filtered(_pay_sql),
        ["nb_courses", "chiffre_affaires", "total_pourboires", "nb_avec_pourboire"],
    )

    _rate_sql = """
    SELECT
        r.ratecode_name,
        COUNT(*) AS nb_courses,
        SUM(f.total_amount) AS chiffre_affaires,
        SUM(f.trip_distance) AS distance_totale,
        SUM(f.trip_duration_minutes) AS duree_totale
    FROM public.fact_trip f
    JOIN public.dim_ratecode r ON f.ratecode_id = r.ratecode_id
    JOIN public.dim_zone z_pu ON f.pu_location_id = z_pu.location_id
    JOIN public.dim_borough b_pu ON z_pu.borough_id = b_pu.borough_id
    JOIN public.dim_payment_type pt ON f.payment_type_id = pt.payment_type_id
    WHERE f.pickup_date_key BETWEEN :start_key AND :end_key
      AND b_pu.borough_name IN :boroughs
      AND pt.payment_type_name IN :payments
    GROUP BY r.ratecode_name
    ORDER BY nb_courses DESC
    """
    rate_df = to_numeric_cols(
        query_filtered(_rate_sql),
        ["nb_courses", "chiffre_affaires", "distance_totale", "duree_totale"],
    )

    _pass_sql = """
    SELECT
        f.passenger_count,
        COUNT(*) AS nb_courses,
        AVG(f.total_amount) AS prix_moyen,
        AVG(f.trip_distance) AS distance_moyenne
    FROM public.fact_trip f
    JOIN public.dim_zone z_pu ON f.pu_location_id = z_pu.location_id
    JOIN public.dim_borough b_pu ON z_pu.borough_id = b_pu.borough_id
    JOIN public.dim_payment_type pt ON f.payment_type_id = pt.payment_type_id
    WHERE f.pickup_date_key BETWEEN :start_key AND :end_key
      AND b_pu.borough_name IN :boroughs
      AND pt.payment_type_name IN :payments
    GROUP BY f.passenger_count
    ORDER BY f.passenger_count
    """
    passenger_df = to_numeric_cols(
        query_filtered(_pass_sql),
        ["passenger_count", "nb_courses", "prix_moyen", "distance_moyenne"],
    )
    return passenger_df, pay_df, rate_df


@app.cell
def _(query_filtered, to_numeric_cols):
    _quality_sql = """
    SELECT
        COUNT(*) AS nb_total,
        SUM(
            CASE WHEN ABS(
                f.total_amount - (
                    f.fare_amount + f.extra + f.mta_tax + f.tip_amount + f.tolls_amount
                    + f.improvement_surcharge + f.congestion_surcharge
                    + f.airport_fee + f.cbd_congestion_fee
                )
            ) > 0.05 THEN 1 ELSE 0 END
        ) AS nb_ecart_total,
        SUM(
            CASE WHEN f.trip_duration_minutes > 0
                  AND (f.trip_distance / (f.trip_duration_minutes / 60.0)) > 60
                 THEN 1 ELSE 0 END
        ) AS nb_vitesse_gt_60,
        SUM(
            CASE WHEN f.trip_duration_minutes > 0
                  AND (f.trip_distance / (f.trip_duration_minutes / 60.0)) < 1
                 THEN 1 ELSE 0 END
        ) AS nb_vitesse_lt_1,
        SUM(CASE WHEN f.pu_location_id IN (264, 265) OR f.do_location_id IN (264, 265)
                 THEN 1 ELSE 0 END) AS nb_zone_inconnue,
        SUM(CASE WHEN f.pu_location_id = f.do_location_id THEN 1 ELSE 0 END) AS nb_intra_zone,
        SUM(CASE WHEN f.ratecode_id = 2 AND f.airport_fee = 0 THEN 1 ELSE 0 END) AS nb_jfk_sans_fee,
        SUM(CASE WHEN pt.payment_type_id = 1 THEN 1 ELSE 0 END) AS nb_cb_total,
        SUM(CASE WHEN pt.payment_type_id = 1 AND f.tip_amount > 0 THEN 1 ELSE 0 END) AS nb_cb_tip,
        SUM(CASE WHEN pt.payment_type_id = 2 THEN 1 ELSE 0 END) AS nb_cash_total,
        SUM(CASE WHEN pt.payment_type_id = 2 AND f.tip_amount > 0 THEN 1 ELSE 0 END) AS nb_cash_tip
    FROM public.fact_trip f
    JOIN public.dim_zone z_pu ON f.pu_location_id = z_pu.location_id
    JOIN public.dim_borough b_pu ON z_pu.borough_id = b_pu.borough_id
    JOIN public.dim_payment_type pt ON f.payment_type_id = pt.payment_type_id
    WHERE f.pickup_date_key BETWEEN :start_key AND :end_key
      AND b_pu.borough_name IN :boroughs
      AND pt.payment_type_name IN :payments
    """
    _q_df = to_numeric_cols(
        query_filtered(_quality_sql),
        [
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
        ],
    )
    quality_row = _q_df.iloc[0]

    _vendor_sql = """
    SELECT
        v.vendor_short_name,
        v.vendor_name,
        COUNT(*) AS nb_courses,
        AVG(f.total_amount) AS prix_moyen,
        AVG(f.trip_distance) AS distance_moyenne
    FROM public.fact_trip f
    JOIN public.dim_vendor v ON f.vendor_id = v.vendor_id
    JOIN public.dim_zone z_pu ON f.pu_location_id = z_pu.location_id
    JOIN public.dim_borough b_pu ON z_pu.borough_id = b_pu.borough_id
    JOIN public.dim_payment_type pt ON f.payment_type_id = pt.payment_type_id
    WHERE f.pickup_date_key BETWEEN :start_key AND :end_key
      AND b_pu.borough_name IN :boroughs
      AND pt.payment_type_name IN :payments
    GROUP BY v.vendor_short_name, v.vendor_name
    ORDER BY nb_courses DESC
    """
    vendor_df = to_numeric_cols(
        query_filtered(_vendor_sql),
        ["nb_courses", "prix_moyen", "distance_moyenne"],
    )

    _flag_sql = """
    SELECT
        sf.flag_code,
        sf.flag_label,
        COUNT(*) AS nb_courses
    FROM public.fact_trip f
    JOIN public.dim_store_flag sf ON f.store_and_fwd_flag = sf.flag_code
    JOIN public.dim_zone z_pu ON f.pu_location_id = z_pu.location_id
    JOIN public.dim_borough b_pu ON z_pu.borough_id = b_pu.borough_id
    JOIN public.dim_payment_type pt ON f.payment_type_id = pt.payment_type_id
    WHERE f.pickup_date_key BETWEEN :start_key AND :end_key
      AND b_pu.borough_name IN :boroughs
      AND pt.payment_type_name IN :payments
    GROUP BY sf.flag_code, sf.flag_label
    ORDER BY nb_courses DESC
    """
    flag_df = to_numeric_cols(query_filtered(_flag_sql), ["nb_courses"])
    return flag_df, quality_row, vendor_df


@app.cell
def _(query_filtered, sample_slider, to_numeric_cols, total_trips):
    _sample_limit = int(sample_slider.value)
    _stride = max(1, total_trips // _sample_limit)

    # Échantillonnage rapide par pas régulier sur trip_id (évite un ORDER BY RANDOM() coûteux)
    _sample_sql = """
    SELECT
        f.trip_id,
        d.day_of_week,
        d.is_weekend,
        t.hour_of_day,
        dp.period_name,
        r.ratecode_name,
        pt.payment_type_name,
        b_pu.borough_name AS pu_borough,
        b_do.borough_name AS do_borough,
        f.passenger_count,
        f.trip_distance,
        f.trip_duration_minutes,
        f.fare_amount,
        f.extra,
        f.mta_tax,
        f.tip_amount,
        f.tolls_amount,
        f.improvement_surcharge,
        f.congestion_surcharge,
        f.airport_fee,
        f.cbd_congestion_fee,
        f.total_amount
    FROM public.fact_trip f
    JOIN public.dim_date d ON f.pickup_date_key = d.date_key
    JOIN public.dim_time t ON f.pickup_time_key = t.time_key
    JOIN public.dim_day_period dp ON t.day_period_id = dp.day_period_id
    JOIN public.dim_ratecode r ON f.ratecode_id = r.ratecode_id
    JOIN public.dim_payment_type pt ON f.payment_type_id = pt.payment_type_id
    JOIN public.dim_zone z_pu ON f.pu_location_id = z_pu.location_id
    JOIN public.dim_borough b_pu ON z_pu.borough_id = b_pu.borough_id
    JOIN public.dim_zone z_do ON f.do_location_id = z_do.location_id
    JOIN public.dim_borough b_do ON z_do.borough_id = b_do.borough_id
    WHERE f.pickup_date_key BETWEEN :start_key AND :end_key
      AND b_pu.borough_name IN :boroughs
      AND pt.payment_type_name IN :payments
      AND ((:stride = 1) OR (f.trip_id % :stride) = 0)
    LIMIT :sample_limit
    """
    sample_df = to_numeric_cols(
        query_filtered(_sample_sql, {"stride": _stride, "sample_limit": _sample_limit}),
        [
            "day_of_week",
            "hour_of_day",
            "passenger_count",
            "trip_distance",
            "trip_duration_minutes",
            "fare_amount",
            "extra",
            "mta_tax",
            "tip_amount",
            "tolls_amount",
            "improvement_surcharge",
            "congestion_surcharge",
            "airport_fee",
            "cbd_congestion_fee",
            "total_amount",
        ],
    )
    if not sample_df.empty:
        sample_df["speed_mph"] = (
            sample_df["trip_distance"] / (sample_df["trip_duration_minutes"] / 60.0)
        ).where(sample_df["trip_duration_minutes"] > 0)
        sample_df["price_per_mile"] = (
            sample_df["total_amount"] / sample_df["trip_distance"]
        ).where(sample_df["trip_distance"] > 0)
    return (sample_df,)


@app.cell
def _(daily_df, mo, px, time_patterns_df):
    _weekday_order = ["Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi", "Samedi", "Dimanche"]
    _period_order = ["Nuit", "Matin", "Après-midi", "Soir"]

    _fig_daily_trips = px.line(
        daily_df,
        x="full_date",
        y="nb_courses",
        markers=True,
        title="Courses par jour",
        labels={"full_date": "Date", "nb_courses": "Courses"},
    )
    _fig_daily_trips.update_layout(height=360, margin=dict(l=40, r=20, t=50, b=40))

    _fig_daily_rev = px.bar(
        daily_df,
        x="full_date",
        y="chiffre_affaires",
        color="prix_moyen",
        color_continuous_scale="Teal",
        title="Chiffre d'affaires quotidien ($)",
        labels={
            "full_date": "Date",
            "chiffre_affaires": "Revenu ($)",
            "prix_moyen": "Prix moy. ($)",
        },
    )
    _fig_daily_rev.update_layout(height=360, margin=dict(l=40, r=20, t=50, b=40))

    _hourly = (
        time_patterns_df.groupby(["hour_of_day", "period_name"], as_index=False)
        .agg(
            nb_courses=("nb_courses", "sum"),
            distance_totale=("distance_totale", "sum"),
            duree_totale=("duree_totale", "sum"),
        )
        .sort_values("hour_of_day")
    )
    _hourly["vitesse_moy_mph"] = _hourly["distance_totale"] / (_hourly["duree_totale"] / 60.0)

    _fig_hourly = px.bar(
        _hourly,
        x="hour_of_day",
        y="nb_courses",
        color="period_name",
        category_orders={"period_name": _period_order},
        title="Distribution horaire des courses",
        labels={
            "hour_of_day": "Heure",
            "nb_courses": "Courses",
            "period_name": "Tranche",
        },
    )
    _fig_hourly.update_xaxes(dtick=2)
    _fig_hourly.update_layout(height=360, margin=dict(l=40, r=20, t=50, b=40))

    _wk = (
        time_patterns_df.groupby(["is_weekend", "hour_of_day"], as_index=False)
        .agg(nb_courses=("nb_courses", "sum"))
    )
    _wk["type_jour"] = _wk["is_weekend"].map({True: "Week-end", False: "Semaine"})
    _wk["part_pct"] = _wk.groupby("type_jour")["nb_courses"].transform(
        lambda _s: _s / _s.sum() * 100.0 if _s.sum() > 0 else 0.0
    )
    _fig_wk = px.line(
        _wk.sort_values("hour_of_day"),
        x="hour_of_day",
        y="part_pct",
        color="type_jour",
        markers=True,
        title="Profil horaire comparé : Semaine vs Week-end (% des courses)",
        labels={
            "hour_of_day": "Heure",
            "part_pct": "Part de la journée (%)",
            "type_jour": "Période",
        },
    )
    _fig_wk.update_xaxes(dtick=2)
    _fig_wk.update_layout(height=360, margin=dict(l=40, r=20, t=50, b=40))

    _heat_pivot = (
        time_patterns_df.pivot_table(
            index="day_name",
            columns="hour_of_day",
            values="nb_courses",
            aggfunc="sum",
            fill_value=0,
        )
        .reindex(index=[_d for _d in _weekday_order if _d in time_patterns_df["day_name"].unique()])
        .reindex(columns=list(range(24)), fill_value=0)
    )
    _fig_heat = px.imshow(
        _heat_pivot,
        aspect="auto",
        color_continuous_scale="YlOrRd",
        title="Densité des courses (Jour × Heure)",
        labels={"x": "Heure", "y": "Jour", "color": "Courses"},
    )
    _fig_heat.update_layout(height=360, margin=dict(l=40, r=20, t=50, b=40))

    _fig_speed = px.line(
        _hourly,
        x="hour_of_day",
        y="vitesse_moy_mph",
        markers=True,
        title="Vitesse moyenne par heure (congestion urbaine, mph)",
        labels={"hour_of_day": "Heure", "vitesse_moy_mph": "Vitesse (mph)"},
    )
    _fig_speed.update_xaxes(dtick=2)
    _fig_speed.update_layout(height=360, margin=dict(l=40, r=20, t=50, b=40))

    tab_temporal = mo.vstack(
        [
            mo.hstack([_fig_daily_trips, _fig_daily_rev], widths="equal", gap=1.0),
            mo.hstack([_fig_hourly, _fig_wk], widths="equal", gap=1.0),
            mo.hstack([_fig_heat, _fig_speed], widths="equal", gap=1.0),
        ],
        gap=1.0,
    )
    return (tab_temporal,)


@app.cell
def _(mo, od_df, px, zones_df):
    _borough_agg = (
        zones_df.groupby("borough_name", as_index=False)
        .agg(
            nb_courses=("nb_courses", "sum"),
            chiffre_affaires=("chiffre_affaires", "sum"),
        )
        .sort_values("nb_courses", ascending=False)
    )
    _borough_agg["prix_moyen"] = _borough_agg["chiffre_affaires"] / _borough_agg["nb_courses"]

    _fig_borough = px.bar(
        _borough_agg,
        x="borough_name",
        y="nb_courses",
        color="prix_moyen",
        color_continuous_scale="Blues",
        title="Volume par arrondissement de départ (couleur = prix moy. $)",
        labels={
            "borough_name": "Arrondissement",
            "nb_courses": "Courses",
            "prix_moyen": "Prix moy. ($)",
        },
    )
    _fig_borough.update_layout(height=380, margin=dict(l=40, r=20, t=50, b=40))

    _top15 = zones_df.head(15).copy()
    _top15["label"] = _top15["zone_name"] + " (" + _top15["borough_name"] + ")"
    _top15 = _top15.sort_values("nb_courses", ascending=True)
    _fig_top15 = px.bar(
        _top15,
        x="nb_courses",
        y="label",
        orientation="h",
        title="Top 15 des zones de prise en charge",
        labels={"nb_courses": "Courses", "label": "Zone"},
    )
    _fig_top15.update_layout(height=420, margin=dict(l=40, r=20, t=50, b=40))

    _od_pivot = od_df.pivot_table(
        index="pu_borough",
        columns="do_borough",
        values="nb_courses",
        aggfunc="sum",
        fill_value=0,
    )
    _fig_od = px.imshow(
        _od_pivot,
        text_auto=True,
        aspect="auto",
        color_continuous_scale="Blues",
        title="Matrice Origine → Destination (nb de courses entre arrondissements)",
        labels={"x": "Destination", "y": "Départ", "color": "Courses"},
    )
    _fig_od.update_layout(height=420, margin=dict(l=40, r=20, t=50, b=40))

    _zones_table_df = zones_df.head(50).copy()
    _zones_table_df["prix_moyen"] = (
        _zones_table_df["chiffre_affaires"] / _zones_table_df["nb_courses"]
    ).round(2)
    _zones_table_df["distance_moyenne"] = (
        _zones_table_df["distance_totale"] / _zones_table_df["nb_courses"]
    ).round(2)
    _zones_table_df["duree_moyenne"] = (
        _zones_table_df["duree_totale"] / _zones_table_df["nb_courses"]
    ).round(1)
    _zones_table_df = _zones_table_df[
        [
            "zone_name",
            "borough_name",
            "service_zone_name",
            "nb_courses",
            "chiffre_affaires",
            "prix_moyen",
            "distance_moyenne",
            "duree_moyenne",
        ]
    ]

    tab_geo = mo.vstack(
        [
            mo.hstack([_fig_borough, _fig_top15], widths="equal", gap=1.0),
            _fig_od,
            mo.md("### Top 50 des zones de prise en charge"),
            mo.ui.table(_zones_table_df, page_size=12, selection=None),
        ],
        gap=1.0,
    )
    return (tab_geo,)


@app.cell
def _(mo, passenger_df, pay_df, px, rate_df):
    _pay = pay_df.copy()
    _pay["pourboire_moyen"] = (_pay["total_pourboires"] / _pay["nb_courses"]).round(2)
    _pay["prix_moyen"] = (_pay["chiffre_affaires"] / _pay["nb_courses"]).round(2)
    _pay["taux_pourboire_pct"] = (_pay["nb_avec_pourboire"] / _pay["nb_courses"] * 100.0).round(1)

    _fig_pay_pie = px.pie(
        _pay,
        names="payment_type_name",
        values="nb_courses",
        hole=0.45,
        title="Répartition des modes de paiement",
    )
    _fig_pay_pie.update_layout(height=360, margin=dict(l=20, r=20, t=50, b=20))

    _fig_tip_rate = px.bar(
        _pay,
        x="payment_type_name",
        y="taux_pourboire_pct",
        text_auto=".1f",
        title="Part des courses avec pourboire enregistré (%)",
        labels={
            "payment_type_name": "Mode de paiement",
            "taux_pourboire_pct": "Courses avec pourboire (%)",
        },
    )
    _fig_tip_rate.update_layout(height=360, margin=dict(l=40, r=20, t=50, b=40))

    _rate = rate_df.copy()
    _rate["prix_moyen"] = (_rate["chiffre_affaires"] / _rate["nb_courses"]).round(2)
    _rate["distance_moyenne"] = (_rate["distance_totale"] / _rate["nb_courses"]).round(2)
    _rate["duree_moyenne"] = (_rate["duree_totale"] / _rate["nb_courses"]).round(1)

    _fig_rate = px.bar(
        _rate,
        x="ratecode_name",
        y="prix_moyen",
        color="distance_moyenne",
        text_auto=".2f",
        color_continuous_scale="Oranges",
        title="Prix moyen par code tarifaire (couleur = distance moy. mi)",
        labels={
            "ratecode_name": "Tarif",
            "prix_moyen": "Prix moyen ($)",
            "distance_moyenne": "Distance moy. (mi)",
        },
    )
    _fig_rate.update_layout(height=360, margin=dict(l=40, r=20, t=50, b=40))

    _fig_pass = px.bar(
        passenger_df,
        x="passenger_count",
        y="nb_courses",
        color="prix_moyen",
        color_continuous_scale="Purples",
        title="Courses par nombre de passagers",
        labels={
            "passenger_count": "Passagers",
            "nb_courses": "Courses",
            "prix_moyen": "Prix moy. ($)",
        },
    )
    _fig_pass.update_xaxes(dtick=1)
    _fig_pass.update_layout(height=360, margin=dict(l=40, r=20, t=50, b=40))

    tab_business = mo.vstack(
        [
            mo.hstack([_fig_pay_pie, _fig_tip_rate], widths="equal", gap=1.0),
            mo.callout(
                mo.md(
                    "Dans les données NYC TLC, les pourboires réglés en espèces ne sont généralement "
                    "pas saisis dans le compteur : le taux proche de `0 %` sur *Cash* reflète une "
                    "limite de collecte et non une absence réelle de pourboire."
                ),
                kind="info",
            ),
            mo.hstack([_fig_rate, _fig_pass], widths="equal", gap=1.0),
            mo.hstack(
                [
                    mo.vstack([mo.md("### Détail par mode de paiement"), mo.ui.table(_pay, selection=None)]),
                    mo.vstack([mo.md("### Détail par code tarifaire"), mo.ui.table(_rate, selection=None)]),
                ],
                widths="equal",
                gap=1.0,
            ),
        ],
        gap=1.0,
    )
    return (tab_business,)


@app.cell
def _(mo, pd, px, sample_df):
    if sample_df.empty:
        tab_ml = mo.callout("Échantillon vide pour les filtres sélectionnés.", kind="warn")
    else:
        _q99_dist = float(sample_df["trip_distance"].quantile(0.99))
        _q99_total = float(sample_df["total_amount"].quantile(0.99))
        _zoom_df = sample_df[
            (sample_df["trip_distance"] <= _q99_dist) & (sample_df["total_amount"] <= _q99_total)
        ]
        _excluded = len(sample_df) - len(_zoom_df)
        _scatter_df = _zoom_df.sample(n=min(len(_zoom_df), 4000), random_state=42)

        _fig_scatter = px.scatter(
            _scatter_df,
            x="trip_distance",
            y="total_amount",
            color="ratecode_name",
            opacity=0.5,
            hover_data=["trip_duration_minutes", "pu_borough", "do_borough", "payment_type_name"],
            title=(
                f"Distance vs Prix total (zoom ≤ P99, {len(_scatter_df):,} pts affichés, "
                f"{_excluded} extrêmes masqués)"
            ),
            labels={"trip_distance": "Distance (miles)", "total_amount": "Prix total ($)"},
        )
        _fig_scatter.update_layout(height=400, margin=dict(l=40, r=20, t=50, b=40))

        _mean_price = float(sample_df["total_amount"].mean())
        _median_price = float(sample_df["total_amount"].median())
        _fig_hist = px.histogram(
            _zoom_df,
            x="total_amount",
            nbins=50,
            title="Distribution du prix total (≤ P99)",
            labels={"total_amount": "Prix total ($)", "count": "Courses"},
        )
        _fig_hist.add_vline(
            x=_median_price,
            line_dash="dash",
            line_color="orange",
            annotation_text=f"Médiane : ${_median_price:.2f}",
        )
        _fig_hist.add_vline(
            x=_mean_price,
            line_dash="dot",
            line_color="red",
            annotation_text=f"Moyenne : ${_mean_price:.2f}",
        )
        _fig_hist.update_layout(height=400, margin=dict(l=40, r=20, t=50, b=40))

        _corr_candidates = [
            "passenger_count",
            "trip_distance",
            "trip_duration_minutes",
            "speed_mph",
            "hour_of_day",
            "fare_amount",
            "extra",
            "mta_tax",
            "tip_amount",
            "tolls_amount",
            "congestion_surcharge",
            "airport_fee",
            "cbd_congestion_fee",
            "total_amount",
        ]
        _corr_cols = [_c for _c in _corr_candidates if _c in sample_df.columns and sample_df[_c].nunique() > 1]
        _corr_matrix = sample_df[_corr_cols].corr(numeric_only=True).round(2)
        _fig_corr = px.imshow(
            _corr_matrix,
            text_auto=True,
            color_continuous_scale="RdBu_r",
            zmin=-1,
            zmax=1,
            aspect="auto",
            title="Matrice de corrélation (Pearson, sur l'échantillon)",
        )
        _fig_corr.update_layout(height=500, margin=dict(l=40, r=20, t=50, b=40))

        _comp_map = [
            ("fare_amount", "Tarif de base (fare)"),
            ("tip_amount", "Pourboire (tip)"),
            ("congestion_surcharge", "Congestion surcharge"),
            ("tolls_amount", "Péages (tolls)"),
            ("extra", "Suppléments (extra)"),
            ("improvement_surcharge", "Improvement surcharge"),
            ("mta_tax", "MTA tax"),
            ("airport_fee", "Airport fee"),
            ("cbd_congestion_fee", "CBD congestion fee"),
        ]
        _comp_df = pd.DataFrame(
            [
                {"composante": _label, "montant_moyen": float(sample_df[_col].mean())}
                for _col, _label in _comp_map
                if _col in sample_df.columns
            ]
        ).sort_values("montant_moyen", ascending=True)
        _fig_comp = px.bar(
            _comp_df,
            x="montant_moyen",
            y="composante",
            orientation="h",
            text_auto=".2f",
            title="Décomposition moyenne du prix total ($)",
            labels={"montant_moyen": "Montant moyen ($)", "composante": "Composante"},
        )
        _fig_comp.update_layout(height=500, margin=dict(l=40, r=20, t=50, b=40))

        _desc_cols = [
            "passenger_count",
            "trip_distance",
            "trip_duration_minutes",
            "speed_mph",
            "price_per_mile",
            "fare_amount",
            "tip_amount",
            "total_amount",
        ]
        _desc_df = sample_df[_desc_cols].describe(percentiles=[0.05, 0.25, 0.5, 0.75, 0.95, 0.99]).round(2).reset_index()

        tab_ml = mo.vstack(
            [
                mo.callout(
                    mo.md(
                        "**Alerte fuite de données (*data leakage*) pour l'exercice 5 :** "
                        "`fare_amount`, `tip_amount`, `tolls_amount`, `extra`, `mta_tax`, "
                        "`improvement_surcharge`, `congestion_surcharge`, `airport_fee` et "
                        "`cbd_congestion_fee` s'additionnent pour former `total_amount`. "
                        "Ne les utilisez **pas** comme features si la cible à prédire est `total_amount` ; "
                        "privilégiez des variables connues avant la fin du trajet (distance estimée, "
                        "zones départ/arrivée, heure, jour, passagers, code tarifaire)."
                    ),
                    kind="warn",
                ),
                mo.hstack([_fig_scatter, _fig_hist], widths="equal", gap=1.0),
                mo.hstack([_fig_corr, _fig_comp], widths="equal", gap=1.0),
                mo.md(f"### Statistiques descriptives (échantillon de `{len(sample_df):,}` lignes)"),
                mo.ui.table(_desc_df, selection=None),
            ],
            gap=1.0,
        )
    return (tab_ml,)


@app.cell
def _(flag_df, mo, px, quality_row, vendor_df):
    _n = max(1.0, float(quality_row["nb_total"]))
    _pct = lambda _v: f"{(float(_v) / _n * 100.0):.2f} %"

    _cb_total = float(quality_row["nb_cb_total"])
    _cash_total = float(quality_row["nb_cash_total"])
    _cb_tip_pct = f"{float(quality_row['nb_cb_tip']) / _cb_total * 100.0:.1f} %" if _cb_total > 0 else "N/A"
    _cash_tip_pct = f"{float(quality_row['nb_cash_tip']) / _cash_total * 100.0:.1f} %" if _cash_total > 0 else "N/A"

    _fig_vendor = px.bar(
        vendor_df,
        x="vendor_short_name",
        y="nb_courses",
        color="prix_moyen",
        text_auto=True,
        title="Volume de courses par fournisseur TPEP",
        labels={
            "vendor_short_name": "Fournisseur",
            "nb_courses": "Courses",
            "prix_moyen": "Prix moy. ($)",
        },
    )
    _fig_vendor.update_layout(height=340, margin=dict(l=40, r=20, t=50, b=40))

    tab_quality = mo.vstack(
        [
            mo.md(
                """
                ### Contrôles qualité post-nettoyage (sur l'ensemble des courses filtrées)
                Ces indicateurs aident à repérer les cas limites restant après la branche 1
                (ex. vitesses extrêmes, courses hors zones connues, incohérences de saisie TLC).
                """
            ),
            mo.hstack(
                [
                    mo.stat(
                        value=_pct(quality_row["nb_ecart_total"]),
                        label="Écart total ≠ somme composantes",
                        caption=f"{int(quality_row['nb_ecart_total']):,} courses (> $0.05)",
                        bordered=True,
                    ),
                    mo.stat(
                        value=_pct(quality_row["nb_vitesse_gt_60"]),
                        label="Vitesse > 60 mph",
                        caption=f"{int(quality_row['nb_vitesse_gt_60']):,} courses",
                        bordered=True,
                    ),
                    mo.stat(
                        value=_pct(quality_row["nb_vitesse_lt_1"]),
                        label="Vitesse < 1 mph",
                        caption=f"{int(quality_row['nb_vitesse_lt_1']):,} courses",
                        bordered=True,
                    ),
                    mo.stat(
                        value=_pct(quality_row["nb_zone_inconnue"]),
                        label="Zone inconnue / hors NYC (264/265)",
                        caption=f"{int(quality_row['nb_zone_inconnue']):,} courses",
                        bordered=True,
                    ),
                ],
                widths="equal",
                gap=0.75,
            ),
            mo.hstack(
                [
                    mo.stat(
                        value=_pct(quality_row["nb_intra_zone"]),
                        label="Courses intra-zone (PU = DO)",
                        caption=f"{int(quality_row['nb_intra_zone']):,} courses",
                        bordered=True,
                    ),
                    mo.stat(
                        value=f"{int(quality_row['nb_jfk_sans_fee']):,}",
                        label="JFK (Ratecode 2) sans airport_fee",
                        bordered=True,
                    ),
                    mo.stat(value=_cb_tip_pct, label="CB avec pourboire > 0", bordered=True),
                    mo.stat(value=_cash_tip_pct, label="Cash avec pourboire > 0", bordered=True),
                ],
                widths="equal",
                gap=0.75,
            ),
            mo.callout(
                mo.md(
                    "Un écart entre `total_amount` et la somme de toutes les composantes peut "
                    "provenir de conventions historiques NYC TLC (par exemple un chevauchement "
                    "entre `extra` et certains frais selon les mois ou versions de schéma)."
                ),
                kind="info",
            ),
            mo.hstack(
                [
                    _fig_vendor,
                    mo.vstack(
                        [
                            mo.md("### Indicateur `store_and_fwd_flag`"),
                            mo.ui.table(flag_df, selection=None),
                            mo.md("### Détail fournisseurs"),
                            mo.ui.table(vendor_df.round(2), selection=None),
                        ]
                    ),
                ],
                widths="equal",
                gap=1.0,
            ),
        ],
        gap=1.0,
    )
    return (tab_quality,)


@app.cell
def _(
    mo,
    sample_df,
    tab_business,
    tab_geo,
    tab_ml,
    tab_quality,
    tab_temporal,
    zones_df,
):
    _tabs = mo.ui.tabs(
        {
            "Tendances temporelles": tab_temporal,
            "Géographie & Flux O/D": tab_geo,
            "Paiements & Tarifs": tab_business,
            "EDA & Préparation ML": tab_ml,
            "Audit qualité": tab_quality,
        }
    )

    _dl_zones = mo.download(
        data=zones_df.to_csv(index=False).encode("utf-8"),
        filename="nyc_taxi_zones_agg.csv",
        mimetype="text/csv",
        label="Exporter l'agrégat des zones (CSV)",
    )
    _dl_sample = mo.download(
        data=sample_df.to_csv(index=False).encode("utf-8"),
        filename="nyc_taxi_eda_sample.csv",
        mimetype="text/csv",
        label="Exporter l'échantillon EDA (CSV)",
    )

    mo.vstack(
        [
            _tabs,
            mo.md("---"),
            mo.hstack([_dl_zones, _dl_sample], justify="start", gap=1.0),
        ],
        gap=1.0,
    )


if __name__ == "__main__":
    app.run()
