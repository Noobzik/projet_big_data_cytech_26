import marimo

__generated_with = "0.25.2"
app = marimo.App(width="medium")


@app.cell
def _():
    # Cellule 1 — les imports
    import os
    import marimo as mo
    import pandas as pd
    import plotly.express as px
    from sqlalchemy import create_engine, text

    return create_engine, mo, os, pd, px, text


@app.cell
def _(mo):
    # Cellule 2 — un titre en Markdown
    mo.md("""
    # Exercice 4 — Analyse des taxis jaunes de New York (septembre 2026)
    """)
    return


@app.cell
def _(create_engine, os):
    # Cellule 3 — la connexion à PostgreSQL 
    # Les valeurs par défaut sont celles de .env.example
    utilisateur = os.getenv("POSTGRES_USER", "taxi")
    mot_de_passe = os.getenv("POSTGRES_PASSWORD", "taxi_local")
    hote = os.getenv("POSTGRES_HOST", "localhost")
    port = os.getenv("POSTGRES_PORT", "5432")
    base = os.getenv("POSTGRES_DB", "taxi_dw")

    engine = create_engine(
        f"postgresql+psycopg://{utilisateur}:{mot_de_passe}@{hote}:{port}/{base}"
    )
    return (engine,)


@app.cell
def _(engine, pd, text):
    # Cellule 4 — notre "spark.sql" : on envoie du SQL, on récupère un tableau
    def requete(sql: str) -> pd.DataFrame:
        """Exécute une requête SQL sur l'entrepôt et renvoie un DataFrame."""
        with engine.connect() as connexion:
            return pd.read_sql(text(sql), connexion)

    return (requete,)


@app.cell
def _(requete):
    # Cellule 5 — test de connexion (l'équivalent d'un premier .show())
    chargements = requete("""
                          SELECT mois_source, nombre_courses, charge_le
                          FROM taxi.chargement_mensuel
                          """)
    chargements
    return


@app.cell
def _(mo):
    mo.md("""
    Nous remarquons que la connexion fonctionne bien, nous avons le mois et le nombre de courses qui s'affiche dans le tableau
    """)
    return


@app.cell
def _():
    MOIS = "2026-09-01"
    FILTRE = f"""
        f.mois_source = DATE '{MOIS}'
        AND f.date_depart >= DATE '{MOIS}'
        AND f.date_depart < DATE '{MOIS}' + INTERVAL '1 month'
    """
    return (FILTRE,)


@app.cell
def _(mo):
    mo.md("""
    ## 1. Vue d'ensemble — septembre 2026
    """)
    return


@app.cell
def _(FILTRE, mo, requete):
    _kpi = requete(f"""
        SELECT COUNT(*)                          AS nb_courses,
               SUM(f.montant_total)::float       AS chiffre_affaires,
               AVG(f.montant_total)::float       AS prix_moyen,
               AVG(f.duree_secondes)::float / 60 AS duree_moyenne_min,
               AVG(f.distance_miles)::float      AS distance_moyenne
        FROM taxi.fait_course f
        WHERE {FILTRE}
    """).iloc[0]

    mo.hstack([
        mo.stat(value=f"{_kpi.nb_courses:,}".replace(",", " "), label="Courses"),
        mo.stat(value=f"{_kpi.chiffre_affaires / 1e6:.1f} M$", label="Chiffre d'affaires"),
        mo.stat(value=f"{_kpi.prix_moyen:.2f} $", label="Prix moyen"),
        mo.stat(value=f"{_kpi.duree_moyenne_min:.1f} min", label="Durée moyenne"),
        mo.stat(value=f"{_kpi.distance_moyenne:.2f} miles", label="Distance moyenne"),
    ])
    return


@app.cell
def _(mo):
    mo.md("""
    Voici un résumé de notre base de données : nombre de courses,le chiffre d'affaires, le prix moyen de chaque course, la durée moyenne d'une course et la distance moyenne
    """)
    return


@app.cell
def _(mo):
    mo.md(f"""
    Pour l'instant, nos valeurs sont dans des ordres de grandeur possible pour une BDD de taxis
    """)
    return


@app.cell
def _(mo):
    mo.md("""
    ## 2. Activité dans le temps
    """)
    return


@app.cell
def _(FILTRE, px, requete):
    _df = requete(f"""
        SELECT f.date_depart AS jour, COUNT(*) AS nb_courses
        FROM taxi.fait_course f
        WHERE {FILTRE}
        GROUP BY f.date_depart
        ORDER BY jour
    """)
    px.line(_df, x="jour", y="nb_courses", markers=True,
            title="Nombre de courses par jour",
            labels={"jour": "Jour", "nb_courses": "Courses"})
    return


@app.cell
def _(FILTRE, px, requete):
    _df = requete(f"""
        SELECT f.heure_depart AS heure, COUNT(*) AS nb_courses
        FROM taxi.fait_course f
        WHERE {FILTRE}
        GROUP BY f.heure_depart
        ORDER BY heure
    """)
    px.bar(_df, x="heure", y="nb_courses",
           title="Courses par heure de départ",
           labels={"heure": "Heure", "nb_courses": "Courses"})
    return


@app.cell
def _(FILTRE, px, requete):
    _jours = {1: "Lundi", 2: "Mardi", 3: "Mercredi", 4: "Jeudi",
              5: "Vendredi", 6: "Samedi", 7: "Dimanche"}
    _df = requete(f"""
        SELECT j.jour_semaine, f.heure_depart AS heure, COUNT(*) AS nb_courses
        FROM taxi.fait_course f
        JOIN taxi.dim_jour j ON j.jour = f.date_depart
        WHERE {FILTRE}
        GROUP BY j.jour_semaine, f.heure_depart
    """)
    _tableau = (_df.pivot(index="jour_semaine", columns="heure", values="nb_courses")
                   .rename(index=_jours))
    px.imshow(_tableau, aspect="auto", color_continuous_scale="Blues",
              labels={"x": "Heure de départ", "y": "", "color": "Courses"},
              title="Intensité de l'activité : jour de la semaine × heure")
    return


@app.cell
def _(mo):
    mo.md("""
    Dans la catégorie 2, nous avons 3 graphiques : 1 pour illustrer le nombre de courses par jour sur un mois. Cela nous permet de remarquer les cycles semaine/week-end. Pour le 2e, nous voyons la répartition des courses sur une journée. Nous remarquons une demande plus forte en fin d'après-midi. Et finalement, le 3e, pour voir l'intensité de l'activité par jours sur une semaine avec des détails par heures. On voit ainsi le changement d'activité semaine/week-end et l'intensité des fin d'après-midi / début de soirée.
    """) 
    return


@app.cell
def _(mo):
    mo.md("""
    ## 3. Géographie
    """)
    return


@app.cell
def _(FILTRE, mo, px, requete):
    _df = requete(f"""
        SELECT a.nom                       AS arrondissement,
               COUNT(*)                    AS nb_courses,
               SUM(f.montant_total)::float AS chiffre_affaires,
               AVG(f.montant_total)::float AS prix_moyen
        FROM taxi.fait_course f
        JOIN taxi.dim_zone z           ON z.zone_id = f.zone_depart_id
        JOIN taxi.dim_arrondissement a ON a.arrondissement_id = z.arrondissement_id
        WHERE {FILTRE}
        GROUP BY a.nom
        ORDER BY nb_courses DESC
    """)
    _df["part_pct"] = (100 * _df["nb_courses"] / _df["nb_courses"].sum()).round(1)

    _fig = px.bar(_df, x="nb_courses", y="arrondissement", orientation="h", text="part_pct",
                  title="Courses par arrondissement de départ (texte : % du total)",
                  labels={"nb_courses": "Courses", "arrondissement": ""})
    _fig.update_yaxes(categoryorder="total ascending")
    mo.vstack([_fig, _df.round(2)])
    return


@app.cell
def _(FILTRE, px, requete):
    _df = requete(f"""
        SELECT z.nom AS zone, a.nom AS arrondissement, COUNT(*) AS nb_courses
        FROM taxi.fait_course f
        JOIN taxi.dim_zone z           ON z.zone_id = f.zone_depart_id
        JOIN taxi.dim_arrondissement a ON a.arrondissement_id = z.arrondissement_id
        WHERE {FILTRE}
        GROUP BY z.zone_id, z.nom, a.nom
        ORDER BY nb_courses DESC
        LIMIT 10
    """)
    _fig = px.bar(_df, x="nb_courses", y="zone", color="arrondissement", orientation="h",
                  title="Les 10 zones de départ les plus fréquentées",
                  labels={"nb_courses": "Courses", "zone": ""})
    _fig.update_yaxes(categoryorder="total ascending")
    _fig
    return


@app.cell
def _(FILTRE, px, requete):
    _df = requete(f"""
        SELECT ad.nom AS depart, aa.nom AS arrivee, COUNT(*) AS nb_courses
        FROM taxi.fait_course f
        JOIN taxi.dim_zone zd           ON zd.zone_id = f.zone_depart_id
        JOIN taxi.dim_arrondissement ad ON ad.arrondissement_id = zd.arrondissement_id
        JOIN taxi.dim_zone za           ON za.zone_id = f.zone_arrivee_id
        JOIN taxi.dim_arrondissement aa ON aa.arrondissement_id = za.arrondissement_id
        WHERE {FILTRE}
          AND ad.arrondissement_id NOT IN (0, 5, 8)
          AND aa.arrondissement_id NOT IN (0, 5, 8)
        GROUP BY ad.nom, aa.nom
    """)
    _tableau = _df.pivot(index="depart", columns="arrivee", values="nb_courses").fillna(0)
    # Pourcentage par ligne : depuis chaque arrondissement, où vont les courses ?
    _tableau = (_tableau.div(_tableau.sum(axis=1), axis=0) * 100).round(1)
    px.imshow(_tableau, text_auto=True, aspect="auto", color_continuous_scale="Blues",
              labels={"x": "Arrondissement d'arrivée", "y": "Arrondissement de départ", "color": "%"},
              title="Destination des courses selon l'arrondissement de départ (% par ligne)")
    return


@app.cell
def _(FILTRE, mo, px, requete):
    _df = requete(f"""
        SELECT 'Depuis l''aéroport' AS sens, z.nom AS aeroport, COUNT(*) AS nb_courses,
               AVG(f.montant_total)::float          AS prix_moyen,
               AVG(f.duree_secondes)::float / 60    AS duree_moyenne_min,
               AVG(f.distance_miles)::float         AS distance_moyenne
        FROM taxi.fait_course f
        JOIN taxi.dim_zone z    ON z.zone_id = f.zone_depart_id
        JOIN taxi.dim_service s ON s.service_id = z.service_id
        WHERE {FILTRE} AND s.libelle IN ('Airports', 'EWR')
        GROUP BY z.nom

        UNION ALL

        SELECT 'Vers l''aéroport', z.nom, COUNT(*),
               AVG(f.montant_total)::float,
               AVG(f.duree_secondes)::float / 60,
               AVG(f.distance_miles)::float
        FROM taxi.fait_course f
        JOIN taxi.dim_zone z    ON z.zone_id = f.zone_arrivee_id
        JOIN taxi.dim_service s ON s.service_id = z.service_id
        WHERE {FILTRE} AND s.libelle IN ('Airports', 'EWR')
        GROUP BY z.nom
    """)
    _fig = px.bar(_df, x="aeroport", y="nb_courses", color="sens", barmode="group",
                  hover_data=["prix_moyen", "duree_moyenne_min", "distance_moyenne"],
                  title="Courses depuis et vers les aéroports",
                  labels={"aeroport": "", "nb_courses": "Courses", "sens": ""})
    mo.vstack([_fig, _df.round(2)])
    return


@app.cell
def _(mo):
    mo.md("""
    Pour la partie Géographie, nous avons 4 graphiques pour représenter la répartition des trajets par arrondissement et ensuite voir les aéroports. Le premier graphique nous montre que l'écrasante majorité des départs se font à Manhattan (87%).Mais nous remarquons que Queens, avec une quantité bien plus faible, se démarque du reste avec un prix moyen de trajet plus élevé qu'à Manhattan (27 $ vs 68 $). Dans le deuxième graphique, nous approfondissons cette observation pour voir pourquoi cette différence de prix. On remarque que c'est l'aéroport JFK qui rapporte énormément pour les taxis du Queens. Sur le troisième graphique, nous observons si les personnes quittent leur quartier. Nous remarquons que la majorité des trajets pour Manhattan reste dans le même quartier. Finalement, sur le dernier graphique , nous nous focalisons sur les allers-retours des aéroports et, sans surprise, c'est l'aéroport JFK qui a le plus de trajets, mais beaucoup plus de départs que d'arrivées (Ce qui est normal).
    """) 
    return


@app.cell
def _(mo):
    mo.md("""
    ## 4. Prix et paiement
    """)
    return


@app.cell
def _(FILTRE, mo, px, requete):
    _df = requete(f"""
        SELECT LEAST(FLOOR(f.montant_total / 5) * 5, 100)::int AS tranche,
               COUNT(*) AS nb_courses
        FROM taxi.fait_course f
        WHERE {FILTRE} AND f.montant_total >= 0
        GROUP BY tranche
        ORDER BY tranche
    """)
    _negatifs = requete(f"""
        SELECT COUNT(*) AS n FROM taxi.fait_course f
        WHERE {FILTRE} AND f.montant_total < 0
    """).iloc[0]["n"]

    _df["tranche"] = _df["tranche"].map(lambda t: "100 $ et +" if t == 100 else f"{t}–{t + 5} $")
    mo.vstack([
        px.bar(_df, x="tranche", y="nb_courses",
               title="Distribution du prix total des courses",
               labels={"tranche": "Prix total", "nb_courses": "Courses"}),
        mo.md(f"*{_negatifs} courses ont un montant négatif (remboursements, annulations) : "
              "elles sont conservées dans l'entrepôt mais exclues de ce graphique.*"),
    ])
    return


@app.cell
def _(FILTRE, mo, px, requete):
    _df = requete(f"""
        SELECT AVG(f.montant_compteur)::float                       AS "Compteur",
               AVG(COALESCE(f.supplement, 0))::float                AS "Suppléments",
               AVG(COALESCE(f.taxe_mta, 0))::float                  AS "Taxe MTA",
               AVG(COALESCE(f.supplement_amelioration, 0))::float   AS "Supplément amélioration",
               AVG(COALESCE(f.supplement_congestion, 0))::float     AS "Supplément congestion",
               AVG(COALESCE(f.frais_congestion_cbd, 0))::float      AS "Frais congestion CBD",
               AVG(COALESCE(f.frais_aeroport, 0))::float            AS "Frais aéroport",
               AVG(COALESCE(f.peages, 0))::float                    AS "Péages",
               AVG(COALESCE(f.pourboire, 0))::float                 AS "Pourboire",
               AVG(f.montant_total)::float                          AS "Total",
               COUNT(*)                                             AS nb_courses
        FROM taxi.fait_course f
        WHERE {FILTRE}
          AND NOT ('composante_tarifaire_absente' = ANY(f.indicateurs_qualite))
    """)
    _total = _df.loc[0, "Total"]
    _nb = _df.loc[0, "nb_courses"]
    _composantes = _df.drop(columns=["Total", "nb_courses"]).T.reset_index()
    _composantes.columns = ["composante", "montant_moyen"]

    _fig = px.bar(_composantes, x="montant_moyen", y="composante", orientation="h",
                  text=_composantes["montant_moyen"].round(2),
                  title=f"Composition du prix moyen d'une course ({_total:.2f} $)",
                  labels={"montant_moyen": "Montant moyen ($)", "composante": ""})
    _fig.update_yaxes(categoryorder="total ascending")

    mo.vstack([
        _fig,
        mo.md(f"*Calculé sur les {_nb} courses dont toutes les composantes du prix sont renseignées "
              "(les courses portant l'indicateur `composante_tarifaire_absente` sont exclues, cf. section 5).*"),
    ])
    return


@app.cell
def _(FILTRE, mo, px, requete):
    _df = requete(f"""
        SELECT p.libelle                                                     AS paiement,
               COUNT(*)                                                      AS nb_courses,
               AVG(f.montant_total)::float                                   AS prix_moyen,
               AVG(f.pourboire)::float                                       AS pourboire_moyen,
               (100 * AVG(f.pourboire / NULLIF(f.montant_total, 0)))::float  AS pourboire_pct
        FROM taxi.fait_course f
        JOIN taxi.dim_paiement p USING (paiement_id)
        WHERE {FILTRE}
        GROUP BY p.paiement_id, p.libelle
        ORDER BY nb_courses DESC
    """)
    mo.vstack([
        mo.hstack([
            px.pie(_df, names="paiement", values="nb_courses", title="Répartition des modes de paiement"),
            px.bar(_df, x="paiement", y="pourboire_pct",
                   title="Pourboire moyen (% du prix total)",
                   labels={"paiement": "", "pourboire_pct": "Pourboire (%)"}),
        ]),
        _df.round(2),
    ])
    return


@app.cell
def _(FILTRE, px, requete):
    _df = requete(f"""
        SELECT LEAST(FLOOR(f.distance_miles), 30)::int  AS distance_miles,
               COUNT(*)                                 AS nb_courses,
               AVG(f.montant_total)::float              AS prix_moyen,
               AVG(f.duree_secondes)::float / 60        AS duree_moyenne_min
        FROM taxi.fait_course f
        WHERE {FILTRE} AND f.montant_total >= 0
        GROUP BY 1
        ORDER BY 1
    """)
    px.line(_df, x="distance_miles", y="prix_moyen", markers=True,
            hover_data=["nb_courses", "duree_moyenne_min"],
            title="Prix moyen selon la distance (tranches d'un mile, 30 = 30 miles et plus)",
            labels={"distance_miles": "Distance (miles)", "prix_moyen": "Prix moyen ($)"})
    return


@app.cell
def _(FILTRE, requete):
    _df = requete(f"""
        SELECT t.libelle                    AS tarif,
               COUNT(*)                     AS nb_courses,
               AVG(f.montant_total)::float  AS prix_moyen,
               AVG(f.distance_miles)::float AS distance_moyenne
        FROM taxi.fait_course f
        JOIN taxi.dim_tarif t USING (tarif_id)
        WHERE {FILTRE}
        GROUP BY t.tarif_id, t.libelle
        ORDER BY nb_courses DESC
    """)
    _df.round(2)
    return


@app.cell
def _(mo):
    mo.md("""
    Pour la partie Prix et paiement, nous avons 5 graphiques pour comprendre combien coûte une course, de quoi
    est composé ce prix et comment les clients paient. Le premier graphique montre la distribution des prix :
    la majorité des courses coûtent entre 15 et 20 $, avec une longue traîne de courses plus chères au-delà
    de 100 $. Dans le deuxième graphique, nous décomposons le prix moyen d'une course (environ 30 $) : le compteur
    représente les deux tiers du prix (20 $), suivi du pourboire (3,9 $) et des suppléments de congestion
    (environ 2,8 $). Le troisième graphique porte sur les modes de paiement : la carte bancaire est largement
    majoritaire (60 % des courses), et les clients qui paient par carte laissent en moyenne 14 % de pourboire.
    Le pourboire des paiements en espèces est à 0 %, mais c'est parce que ces pourboires ne sont pas enregistrés
    dans les données, pas parce que les clients ne donnent rien. Dans le quatrième graphique, nous regardons le prix
    selon la distance : le prix augmente presque en ligne droite avec la distance jusqu'à environ 25 miles, ce qui
    fait de la distance une variable très utile pour prédire le prix à l'exercice 5. Finalement, le tableau des tarifs
    montre que les forfaits se démarquent nettement, avec par exemple environ 93 $ pour JFK et 138 $ pour Nassau ou
    Westchester.
    """)
    return


@app.cell
def _(mo):
    mo.md("""
    ## 5. Qualité des données

    Les anomalies ne sont pas supprimées lors de l'ingestion (exercice 2) : elles sont
    signalées dans la colonne `indicateurs_qualite`. Une course peut en porter plusieurs.
    """)
    return


@app.cell
def _(FILTRE, mo, requete):
    _df = requete(f"""
        SELECT COUNT(*)                                                 AS nb_courses,
               COUNT(*) FILTER (WHERE cardinality(f.indicateurs_qualite) = 0) AS nb_sans_anomalie
        FROM taxi.fait_course f
        WHERE {FILTRE}
    """).iloc[0]
    _pct = 100 * _df["nb_sans_anomalie"] / _df["nb_courses"]
    mo.hstack([
        mo.stat(value=f"{_pct:.1f} %", label="Courses sans aucune anomalie",
                caption=f"{_df['nb_sans_anomalie']} sur {_df['nb_courses']}"),
        mo.stat(value=f"{100 - _pct:.1f} %", label="Courses avec au moins un indicateur"),
    ])
    return


@app.cell
def _(FILTRE, mo, px, requete):
    _df = requete(f"""
        SELECT q.indicateur, COUNT(*) AS nb_courses
        FROM taxi.fait_course f
        CROSS JOIN LATERAL UNNEST(f.indicateurs_qualite) AS q(indicateur)
        WHERE {FILTRE}
        GROUP BY q.indicateur
        ORDER BY nb_courses DESC
    """)
    _total = requete(f"SELECT COUNT(*) AS n FROM taxi.fait_course f WHERE {FILTRE}").iloc[0]["n"]
    _df["pct_courses"] = (100 * _df["nb_courses"] / _total).round(2)

    _fig = px.bar(_df, x="pct_courses", y="indicateur", orientation="h", text="pct_courses",
                  title="Part des courses concernées par chaque indicateur de qualité (%)",
                  labels={"pct_courses": "% des courses", "indicateur": ""})
    _fig.update_yaxes(categoryorder="total ascending")
    mo.vstack([_fig, _df])
    return


@app.cell
def _(FILTRE, requete):
    _df = requete(f"""
        SELECT p.libelle AS paiement,
               COUNT(*)  AS nb_courses,
               COUNT(*) FILTER (WHERE 'tarif_absent' = ANY(f.indicateurs_qualite)) AS nb_tarif_absent
        FROM taxi.fait_course f
        JOIN taxi.dim_paiement p USING (paiement_id)
        WHERE {FILTRE}
        GROUP BY p.paiement_id, p.libelle
        ORDER BY nb_courses DESC
    """)
    _df["pct_tarif_absent"] = (100 * _df["nb_tarif_absent"] / _df["nb_courses"]).round(1)
    _df
    return


@app.cell
def _(FILTRE, mo, requete):
    _df = requete(f"""
        SELECT 'Distance (miles)' AS mesure,
               MIN(f.distance_miles)::float AS min,
               PERCENTILE_CONT(0.25) WITHIN GROUP (ORDER BY f.distance_miles) AS q1,
               PERCENTILE_CONT(0.50) WITHIN GROUP (ORDER BY f.distance_miles) AS mediane,
               PERCENTILE_CONT(0.75) WITHIN GROUP (ORDER BY f.distance_miles) AS q3,
               PERCENTILE_CONT(0.99) WITHIN GROUP (ORDER BY f.distance_miles) AS p99,
               MAX(f.distance_miles)::float AS max
        FROM taxi.fait_course f WHERE {FILTRE}
        UNION ALL
        SELECT 'Durée (minutes)',
               MIN(f.duree_secondes)::float / 60,
               PERCENTILE_CONT(0.25) WITHIN GROUP (ORDER BY f.duree_secondes) / 60,
               PERCENTILE_CONT(0.50) WITHIN GROUP (ORDER BY f.duree_secondes) / 60,
               PERCENTILE_CONT(0.75) WITHIN GROUP (ORDER BY f.duree_secondes) / 60,
               PERCENTILE_CONT(0.99) WITHIN GROUP (ORDER BY f.duree_secondes) / 60,
               MAX(f.duree_secondes)::float / 60
        FROM taxi.fait_course f WHERE {FILTRE}
        UNION ALL
        SELECT 'Prix total ($)',
               MIN(f.montant_total)::float,
               PERCENTILE_CONT(0.25) WITHIN GROUP (ORDER BY f.montant_total),
               PERCENTILE_CONT(0.50) WITHIN GROUP (ORDER BY f.montant_total),
               PERCENTILE_CONT(0.75) WITHIN GROUP (ORDER BY f.montant_total),
               PERCENTILE_CONT(0.99) WITHIN GROUP (ORDER BY f.montant_total),
               MAX(f.montant_total)::float
        FROM taxi.fait_course f WHERE {FILTRE}
    """)
    mo.vstack([
        mo.md("Le 99e centile (**p99**) indique la valeur sous laquelle se trouvent 99 % des courses : "
              "un **max** très loin du p99 révèle des valeurs aberrantes."),
        _df.round(2),
    ])
    return


@app.cell
def _(mo):
    mo.md("""
    Pour la partie Qualité des données, nous avons regardé les anomalies signalées lors de l'ingestion de
    l'exercice 2. Les courses problématiques n'ont pas été supprimées : elles sont marquées dans la colonne
    indicateurs_qualite. Le premier indicateur montre que seule une minorité de courses n'a aucune anomalie,
    principalement parce que la source de réservation est absente pour 69 % des courses. Dans le deuxième
    graphique, nous observons que plusieurs indicateurs ont exactement le même nombre de courses (environ 31 %) :
    tarif absent, passagers absents et détail du prix absent. Le tableau suivant explique pourquoi : 100 % de ces
    courses sont des courses « Flex Fare ». Il ne s'agit donc pas d'erreurs aléatoires, mais d'un type de course
    particulier pour lequel ces informations ne sont pas remontées. Nous remarquons aussi des cas plus rares mais
    réels : 3,8 % des courses ont une distance nulle et 0,4 % un montant négatif (remboursements). Finalement,
    les statistiques descriptives montrent des valeurs extrêmes aberrantes : une distance maximale de 232 645 miles,
    une durée de plus de 5 jours ou un prix de plus de 10 000 $, alors que 99 % des courses font moins de 20 miles,
    70 minutes et 107 $. Ces valeurs devront être filtrées avant d'entraîner le modèle de l'exercice 5.
    """)
    return


if __name__ == "__main__":
    app.run()
