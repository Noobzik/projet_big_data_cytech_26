"""Tableau de bord Streamlit NYC Yellow Taxi — Exercice 4 (source : nyc_dw)."""

import pandas as pd
import plotly.express as px
import streamlit as st

from queries import (
    load_business_breakdowns,
    load_daily_trend,
    load_geo_zones,
    load_kpis,
    load_metadata,
    load_monthly_trend,
    load_od_matrix,
    load_quality_and_ops,
    load_time_patterns,
    load_top_routes,
)

st.set_page_config(
    page_title="NYC Yellow Taxi — Dashboard OLAP",
    layout="wide",
)


def fmt_int(value: float) -> str:
    """Formate un entier avec séparateur d'espace."""
    return f"{int(round(value)):,}".replace(",", " ")


def fmt_usd(value: float, decimals: int = 0) -> str:
    """Formate un montant en dollars."""
    return f"${value:,.{decimals}f}".replace(",", " ")


def main() -> None:
    st.title("NYC Yellow Taxi — Tableau de bord analytique")

    try:
        meta = load_metadata()
    except Exception as exc:
        st.error(
            "Connexion PostgreSQL impossible. Vérifiez que le conteneur `postgres_dw` "
            "est démarré et que le port `5432` est accessible."
        )
        st.code(str(exc))
        st.stop()

    total_db_rows = int(meta["total_rows"])
    if total_db_rows == 0 or meta["min_date"] is None or meta["max_date"] is None:
        st.warning(
            "La table `public.fact_trip` est vide. Lancez la branche 2 de l'exercice 2 "
            "pour charger le Data Warehouse avant d'ouvrir le tableau de bord."
        )
        st.stop()

    min_d = pd.to_datetime(meta["min_date"]).date()
    max_d = pd.to_datetime(meta["max_date"]).date()

    # --- Barre latérale : filtres globaux ---
    with st.sidebar:
        st.header("Filtres")
        st.caption(f"{fmt_int(total_db_rows)} courses en base ({min_d} → {max_d})")

        date_range = st.date_input(
            "Période de prise en charge",
            value=(min_d, max_d),
            min_value=min_d,
            max_value=max_d,
        )
        selected_boroughs = st.multiselect(
            "Arrondissements de départ",
            options=meta["boroughs"],
            default=meta["boroughs"],
        )
        selected_payments = st.multiselect(
            "Modes de paiement",
            options=meta["payments"],
            default=meta["payments"],
        )
        selected_ratecodes = st.multiselect(
            "Codes tarifaires",
            options=meta["ratecodes"],
            default=meta["ratecodes"],
        )

        st.divider()
        if st.button("Rafraîchir les données (vider le cache)", use_container_width=True):
            st.cache_data.clear()
            st.rerun()

    if not isinstance(date_range, (tuple, list)) or len(date_range) != 2:
        st.info("Sélectionnez une date de début et une date de fin dans la barre latérale.")
        st.stop()

    if not selected_boroughs or not selected_payments or not selected_ratecodes:
        st.warning(
            "Sélectionnez au moins un arrondissement, un mode de paiement et un code tarifaire."
        )
        st.stop()

    start_d, end_d = date_range
    start_key = int(start_d.strftime("%Y%m%d"))
    end_key = int(end_d.strftime("%Y%m%d"))
    boroughs_t = tuple(selected_boroughs)
    payments_t = tuple(selected_payments)
    ratecodes_t = tuple(selected_ratecodes)

    # --- Bandeau KPI ---
    kpis = load_kpis(start_key, end_key, boroughs_t, payments_t, ratecodes_t)
    total_trips = int(kpis["total_trips"])
    if total_trips == 0:
        st.info("Aucune course ne correspond aux filtres sélectionnés.")
        st.stop()

    tip_label = (
        f"{kpis['avg_tip_pct_card']:.1f} %"
        if "Credit card" in selected_payments
        else "N/A"
    )

    r1 = st.columns(4)
    r1[0].metric("Courses", fmt_int(total_trips))
    r1[1].metric("Revenu total", fmt_usd(kpis["total_revenue"], decimals=0))
    r1[2].metric("Prix moyen", fmt_usd(kpis["avg_total"], decimals=2))
    r1[3].metric(
        "Pourboire moyen (CB)",
        tip_label,
        help="Pourcentage moyen calculé sur fare_amount pour les paiements par carte.",
    )

    r2 = st.columns(4)
    r2[0].metric("Distance moyenne", f"{kpis['avg_distance']:.2f} mi")
    r2[1].metric("Durée moyenne", f"{kpis['avg_duration']:.1f} min")
    r2[2].metric("Vitesse moyenne", f"{kpis['avg_speed_mph']:.1f} mph")
    r2[3].metric("Passagers / course", f"{kpis['avg_passengers']:.2f}")

    st.divider()

    # --- Chargement des données analytiques ---
    daily_df = load_daily_trend(start_key, end_key, boroughs_t, payments_t, ratecodes_t)
    monthly_df = load_monthly_trend(start_key, end_key, boroughs_t, payments_t, ratecodes_t)
    time_df = load_time_patterns(start_key, end_key, boroughs_t, payments_t, ratecodes_t)
    zones_df = load_geo_zones(start_key, end_key, boroughs_t, payments_t, ratecodes_t)
    od_df = load_od_matrix(start_key, end_key, boroughs_t, payments_t, ratecodes_t)
    routes_df = load_top_routes(start_key, end_key, boroughs_t, payments_t, ratecodes_t)
    pay_df, rate_df, pass_df, comp_series = load_business_breakdowns(
        start_key, end_key, boroughs_t, payments_t, ratecodes_t
    )
    quality_row, vendor_df, flag_df = load_quality_and_ops(
        start_key, end_key, boroughs_t, payments_t, ratecodes_t
    )

    tab_time, tab_geo, tab_biz, tab_qual = st.tabs(
        [
            "Activité & Temps",
            "Géographie & Flux",
            "Paiements, Tarifs & Revenus",
            "Qualité & Opérations",
        ]
    )

    # === ONGLET 1 : ACTIVITÉ & TEMPS ===
    with tab_time:
        weekday_order = [
            "Lundi",
            "Mardi",
            "Mercredi",
            "Jeudi",
            "Vendredi",
            "Samedi",
            "Dimanche",
        ]
        period_order = ["Nuit", "Matin", "Après-midi", "Soir"]

        c1, c2 = st.columns(2)
        with c1:
            fig_daily_trips = px.line(
                daily_df,
                x="full_date",
                y="nb_courses",
                markers=True,
                title="Courses par jour",
                labels={"full_date": "Date", "nb_courses": "Courses"},
            )
            fig_daily_trips.update_layout(height=350, margin=dict(l=30, r=20, t=50, b=30))
            st.plotly_chart(fig_daily_trips, use_container_width=True)

        with c2:
            fig_daily_rev = px.bar(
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
            fig_daily_rev.update_layout(height=350, margin=dict(l=30, r=20, t=50, b=30))
            st.plotly_chart(fig_daily_rev, use_container_width=True)

        if not monthly_df.empty:
            monthly_plot = monthly_df.sort_values("month_key").copy()
            monthly_plot["periode"] = (
                monthly_plot["month_name"]
                + " "
                + monthly_plot["year_id"].astype(int).astype(str)
                + " ("
                + monthly_plot["quarter_label"]
                + ")"
            )
            fig_monthly = px.bar(
                monthly_plot,
                x="periode",
                y="chiffre_affaires",
                color="prix_moyen",
                text_auto=".3s",
                color_continuous_scale="Blues",
                title="Revenu agrégé par mois et trimestre (flocon calendrier)",
                labels={
                    "periode": "Mois (Trimestre)",
                    "chiffre_affaires": "Revenu ($)",
                    "prix_moyen": "Prix moy. ($)",
                },
            )
            fig_monthly.update_layout(height=340, margin=dict(l=30, r=20, t=50, b=30))
            st.plotly_chart(fig_monthly, use_container_width=True)

        hourly = (
            time_df.groupby(["hour_of_day", "period_name"], as_index=False)
            .agg(
                nb_courses=("nb_courses", "sum"),
                distance_totale=("distance_totale", "sum"),
                duree_totale=("duree_totale", "sum"),
            )
            .sort_values("hour_of_day")
        )
        hourly["vitesse_moy_mph"] = hourly["distance_totale"] / (
            hourly["duree_totale"].replace(0, float("nan")) / 60.0
        )

        c3, c4 = st.columns(2)
        with c3:
            fig_hourly = px.bar(
                hourly,
                x="hour_of_day",
                y="nb_courses",
                color="period_name",
                category_orders={"period_name": period_order},
                title="Distribution horaire des courses",
                labels={
                    "hour_of_day": "Heure",
                    "nb_courses": "Courses",
                    "period_name": "Tranche",
                },
            )
            fig_hourly.update_xaxes(dtick=2)
            fig_hourly.update_layout(height=350, margin=dict(l=30, r=20, t=50, b=30))
            st.plotly_chart(fig_hourly, use_container_width=True)

        with c4:
            wk = time_df.groupby(["is_weekend", "hour_of_day"], as_index=False).agg(
                nb_courses=("nb_courses", "sum")
            )
            wk["type_jour"] = wk["is_weekend"].map({True: "Week-end", False: "Semaine"})
            wk["part_pct"] = wk.groupby("type_jour")["nb_courses"].transform(
                lambda s: s / s.sum() * 100.0 if s.sum() > 0 else 0.0
            )
            fig_wk = px.line(
                wk.sort_values("hour_of_day"),
                x="hour_of_day",
                y="part_pct",
                color="type_jour",
                markers=True,
                title="Profil horaire normalisé : Semaine vs Week-end (%)",
                labels={
                    "hour_of_day": "Heure",
                    "part_pct": "Part de la journée (%)",
                    "type_jour": "Période",
                },
            )
            fig_wk.update_xaxes(dtick=2)
            fig_wk.update_layout(height=350, margin=dict(l=30, r=20, t=50, b=30))
            st.plotly_chart(fig_wk, use_container_width=True)

        c5, c6 = st.columns(2)
        with c5:
            heat_pivot = (
                time_df.pivot_table(
                    index="day_name",
                    columns="hour_of_day",
                    values="nb_courses",
                    aggfunc="sum",
                    fill_value=0,
                )
                .reindex(
                    index=[d for d in weekday_order if d in time_df["day_name"].unique()]
                )
                .reindex(columns=list(range(24)), fill_value=0)
            )
            fig_heat = px.imshow(
                heat_pivot,
                aspect="auto",
                color_continuous_scale="YlOrRd",
                title="Densité des courses (Jour × Heure)",
                labels={"x": "Heure", "y": "Jour", "color": "Courses"},
            )
            fig_heat.update_layout(height=350, margin=dict(l=30, r=20, t=50, b=30))
            st.plotly_chart(fig_heat, use_container_width=True)

        with c6:
            fig_speed = px.line(
                hourly,
                x="hour_of_day",
                y="vitesse_moy_mph",
                markers=True,
                title="Vitesse moyenne par heure (congestion, mph)",
                labels={"hour_of_day": "Heure", "vitesse_moy_mph": "Vitesse (mph)"},
            )
            fig_speed.update_xaxes(dtick=2)
            fig_speed.update_layout(height=350, margin=dict(l=30, r=20, t=50, b=30))
            st.plotly_chart(fig_speed, use_container_width=True)

        st.download_button(
            label="Exporter l'agrégat quotidien (CSV)",
            data=daily_df.to_csv(index=False).encode("utf-8"),
            file_name="nyc_taxi_daily_summary.csv",
            mime="text/csv",
        )

    # === ONGLET 2 : GÉOGRAPHIE & FLUX ===
    with tab_geo:
        borough_agg = (
            zones_df.groupby("borough_name", as_index=False)
            .agg(
                nb_courses=("nb_courses", "sum"),
                chiffre_affaires=("chiffre_affaires", "sum"),
            )
            .sort_values("nb_courses", ascending=False)
        )
        borough_agg["prix_moyen"] = borough_agg["chiffre_affaires"] / borough_agg[
            "nb_courses"
        ].replace(0, float("nan"))

        svc_agg = (
            zones_df.groupby("service_zone_name", as_index=False)
            .agg(nb_courses=("nb_courses", "sum"))
            .sort_values("nb_courses", ascending=False)
        )

        c1, c2 = st.columns(2)
        with c1:
            fig_borough = px.bar(
                borough_agg,
                x="borough_name",
                y="nb_courses",
                color="prix_moyen",
                color_continuous_scale="Blues",
                title="Courses par arrondissement de départ (couleur = prix moy. $)",
                labels={
                    "borough_name": "Arrondissement",
                    "nb_courses": "Courses",
                    "prix_moyen": "Prix moy. ($)",
                },
            )
            fig_borough.update_layout(height=360, margin=dict(l=30, r=20, t=50, b=30))
            st.plotly_chart(fig_borough, use_container_width=True)

        with c2:
            fig_svc = px.pie(
                svc_agg,
                names="service_zone_name",
                values="nb_courses",
                hole=0.45,
                title="Répartition par zone de service (dim_service_zone)",
            )
            fig_svc.update_layout(height=360, margin=dict(l=20, r=20, t=50, b=20))
            st.plotly_chart(fig_svc, use_container_width=True)

        c3, c4 = st.columns(2)
        with c3:
            top15 = zones_df.head(15).copy()
            top15["label"] = top15["zone_name"] + " (" + top15["borough_name"] + ")"
            top15 = top15.sort_values("nb_courses", ascending=True)
            fig_top15 = px.bar(
                top15,
                x="nb_courses",
                y="label",
                orientation="h",
                title="Top 15 des zones de prise en charge",
                labels={"nb_courses": "Courses", "label": "Zone"},
            )
            fig_top15.update_layout(height=420, margin=dict(l=30, r=20, t=50, b=30))
            st.plotly_chart(fig_top15, use_container_width=True)

        with c4:
            od_pivot = od_df.pivot_table(
                index="pu_borough",
                columns="do_borough",
                values="nb_courses",
                aggfunc="sum",
                fill_value=0,
            )
            fig_od = px.imshow(
                od_pivot,
                text_auto=True,
                aspect="auto",
                color_continuous_scale="Blues",
                title="Matrice Origine → Destination (arrondissements)",
                labels={"x": "Destination", "y": "Départ", "color": "Courses"},
            )
            fig_od.update_layout(height=420, margin=dict(l=30, r=20, t=50, b=30))
            st.plotly_chart(fig_od, use_container_width=True)

        st.subheader("Top 20 des trajets Zone → Zone")
        st.dataframe(routes_df, use_container_width=True, hide_index=True)

        st.subheader("Top 50 des zones de prise en charge")
        zones_tbl = zones_df.head(50).copy()
        denom = zones_tbl["nb_courses"].replace(0, float("nan"))
        zones_tbl["prix_moyen"] = (zones_tbl["chiffre_affaires"] / denom).round(2)
        zones_tbl["distance_moyenne"] = (zones_tbl["distance_totale"] / denom).round(2)
        zones_tbl["duree_moyenne"] = (zones_tbl["duree_totale"] / denom).round(1)
        zones_tbl = zones_tbl[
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
        st.dataframe(zones_tbl, use_container_width=True, hide_index=True)
        st.download_button(
            label="Exporter toutes les zones agrégées (CSV)",
            data=zones_df.to_csv(index=False).encode("utf-8"),
            file_name="nyc_taxi_zones_agg.csv",
            mime="text/csv",
        )

    # === ONGLET 3 : PAIEMENTS, TARIFS & REVENUS ===
    with tab_biz:
        pay = pay_df.copy()
        p_denom = pay["nb_courses"].replace(0, float("nan"))
        pay["prix_moyen"] = (pay["chiffre_affaires"] / p_denom).round(2)
        pay["pourboire_moyen"] = (pay["total_pourboires"] / p_denom).round(2)
        pay["taux_pourboire_pct"] = (pay["nb_avec_pourboire"] / p_denom * 100.0).round(1)

        rate = rate_df.copy()
        r_denom = rate["nb_courses"].replace(0, float("nan"))
        rate["prix_moyen"] = (rate["chiffre_affaires"] / r_denom).round(2)
        rate["distance_moyenne"] = (rate["distance_totale"] / r_denom).round(2)
        rate["duree_moyenne"] = (rate["duree_totale"] / r_denom).round(1)

        c1, c2 = st.columns(2)
        with c1:
            fig_pay = px.pie(
                pay,
                names="payment_type_name",
                values="nb_courses",
                hole=0.45,
                title="Répartition des modes de paiement",
            )
            fig_pay.update_layout(height=360, margin=dict(l=20, r=20, t=50, b=20))
            st.plotly_chart(fig_pay, use_container_width=True)

        with c2:
            fig_tip_rate = px.bar(
                pay,
                x="payment_type_name",
                y="taux_pourboire_pct",
                text_auto=".1f",
                title="Part des courses avec pourboire enregistré (%)",
                labels={
                    "payment_type_name": "Mode de paiement",
                    "taux_pourboire_pct": "Courses avec pourboire (%)",
                },
            )
            fig_tip_rate.update_layout(height=360, margin=dict(l=30, r=20, t=50, b=30))
            st.plotly_chart(fig_tip_rate, use_container_width=True)

        st.info(
            "Dans les fichiers NYC TLC, les pourboires réglés en espèces ne sont généralement "
            "pas saisis dans le compteur : un taux proche de 0 % sur Cash traduit donc une "
            "limite de collecte plutôt qu'une absence réelle de pourboire."
        )

        comp_map = [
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
        comp_df = pd.DataFrame(
            [
                {"composante": label, "montant_moyen": round(float(comp_series[col]), 2)}
                for col, label in comp_map
            ]
        ).sort_values("montant_moyen", ascending=True)

        c3, c4 = st.columns(2)
        with c3:
            fig_rate = px.bar(
                rate,
                x="ratecode_name",
                y="prix_moyen",
                color="distance_moyenne",
                text_auto=".2f",
                color_continuous_scale="Oranges",
                title="Prix moyen par code tarifaire (couleur = distance moy. mi)",
                labels={
                    "ratecode_name": "Tarif",
                    "prix_moyen": "Prix moy. ($)",
                    "distance_moyenne": "Distance moy. (mi)",
                },
            )
            fig_rate.update_layout(height=370, margin=dict(l=30, r=20, t=50, b=30))
            st.plotly_chart(fig_rate, use_container_width=True)

        with c4:
            fig_comp = px.bar(
                comp_df,
                x="montant_moyen",
                y="composante",
                orientation="h",
                text_auto=".2f",
                title="Décomposition moyenne du prix total ($)",
                labels={"montant_moyen": "Montant moyen ($)", "composante": "Composante"},
            )
            fig_comp.update_layout(height=370, margin=dict(l=30, r=20, t=50, b=30))
            st.plotly_chart(fig_comp, use_container_width=True)

        fig_pass = px.bar(
            pass_df,
            x="passenger_count",
            y="nb_courses",
            color="prix_moyen",
            color_continuous_scale="Purples",
            title="Volume de courses par nombre de passagers",
            labels={
                "passenger_count": "Passagers",
                "nb_courses": "Courses",
                "prix_moyen": "Prix moy. ($)",
            },
        )
        fig_pass.update_xaxes(dtick=1)
        fig_pass.update_layout(height=320, margin=dict(l=30, r=20, t=50, b=30))
        st.plotly_chart(fig_pass, use_container_width=True)

        t1, t2 = st.columns(2)
        with t1:
            st.subheader("Détail par mode de paiement")
            st.dataframe(pay, use_container_width=True, hide_index=True)
        with t2:
            st.subheader("Détail par code tarifaire")
            st.dataframe(rate, use_container_width=True, hide_index=True)

    # === ONGLET 4 : QUALITÉ & OPÉRATIONS ===
    with tab_qual:
        n_tot = max(1.0, float(quality_row["nb_total"]))
        pct = lambda v: f"{(float(v) / n_tot * 100.0):.2f} %"

        cb_tot = float(quality_row["nb_cb_total"])
        cash_tot = float(quality_row["nb_cash_total"])
        cb_tip_str = (
            f"{float(quality_row['nb_cb_tip']) / cb_tot * 100.0:.1f} %"
            if cb_tot > 0
            else "N/A"
        )
        cash_tip_str = (
            f"{float(quality_row['nb_cash_tip']) / cash_tot * 100.0:.1f} %"
            if cash_tot > 0
            else "N/A"
        )

        st.subheader("Audit qualité post-nettoyage")
        q1 = st.columns(4)
        q1[0].metric(
            "Écart total ≠ composantes",
            pct(quality_row["nb_ecart_total"]),
            f"{fmt_int(quality_row['nb_ecart_total'])} courses (> $0.05)",
            delta_color="off",
        )
        q1[1].metric(
            "Vitesse > 60 mph",
            pct(quality_row["nb_vitesse_gt_60"]),
            f"{fmt_int(quality_row['nb_vitesse_gt_60'])} courses",
            delta_color="off",
        )
        q1[2].metric(
            "Vitesse < 1 mph",
            pct(quality_row["nb_vitesse_lt_1"]),
            f"{fmt_int(quality_row['nb_vitesse_lt_1'])} courses",
            delta_color="off",
        )
        q1[3].metric(
            "Zone inconnue (264 / 265)",
            pct(quality_row["nb_zone_inconnue"]),
            f"{fmt_int(quality_row['nb_zone_inconnue'])} courses",
            delta_color="off",
        )

        q2 = st.columns(4)
        q2[0].metric("Intra-zone (PU = DO)", pct(quality_row["nb_intra_zone"]))
        q2[1].metric(
            "JFK (Ratecode 2) sans airport_fee",
            fmt_int(quality_row["nb_jfk_sans_fee"]),
        )
        q2[2].metric("CB avec pourboire > 0", cb_tip_str)
        q2[3].metric("Cash avec pourboire > 0", cash_tip_str)

        st.divider()
        o1, o2 = st.columns(2)
        with o1:
            fig_vendor = px.bar(
                vendor_df,
                x="vendor_short_name",
                y="nb_courses",
                color="prix_moyen",
                text_auto=True,
                title="Volume par fournisseur TPEP (dim_vendor)",
                labels={
                    "vendor_short_name": "Fournisseur",
                    "nb_courses": "Courses",
                    "prix_moyen": "Prix moy. ($)",
                },
            )
            fig_vendor.update_layout(height=340, margin=dict(l=30, r=20, t=50, b=30))
            st.plotly_chart(fig_vendor, use_container_width=True)
            st.dataframe(vendor_df, use_container_width=True, hide_index=True)

        with o2:
            st.subheader("Transmission hors ligne (store_and_fwd_flag)")
            fig_flag = px.pie(
                flag_df,
                names="flag_label",
                values="nb_courses",
                hole=0.45,
                title="Mode de transmission au compteur",
            )
            fig_flag.update_layout(height=340, margin=dict(l=20, r=20, t=50, b=20))
            st.plotly_chart(fig_flag, use_container_width=True)
            st.dataframe(flag_df, use_container_width=True, hide_index=True)


if __name__ == "__main__":
    main()