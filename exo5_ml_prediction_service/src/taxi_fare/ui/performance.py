"""Page Performance du modèle : métriques, protocole et analyse d'erreurs."""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from sklearn.inspection import permutation_importance

import nyc_ui as ui
from nyc_ui import theme as t
from taxi_fare.config import Settings
from taxi_fare.data import TARGET, load_clean_trips, validate_training_data
from taxi_fare.features import CATEGORICAL_FEATURES, build_features
from taxi_fare.ui.common import FEATURE_LABELS, model_or_stop, month_short

SAMPLE_ROWS = 200_000
IMPORTANCE_ROWS = 20_000
SEED = 42
DIST_BINS = [0, 1, 2, 3, 5, 10, 20, 200]
DIST_LABELS = ["< 1", "1–2", "2–3", "3–5", "5–10", "10–20", "20 +"]


@st.cache_data(show_spinner="Évaluation sur un échantillon du mois de test…")
def evaluate_sample(months):
    """Prédit un échantillon aléatoire du (des) mois de test.

    Les données sont lues dans RustFS (``nyc_clean/``) et filtrées comme
    à l'entraînement (``validate_training_data``).

    Parameters
    ----------
    months : tuple of str
        Mois de test (``AAAA-MM``).

    Returns
    -------
    tuple
        ``(échantillon, importances)`` : DataFrame avec ``distance``,
        ``actual``, ``pred`` ; DataFrame des importances par permutation
        (hausse du RMSE quand la variable est mélangée).
    """
    bundle = model_or_stop()
    df = validate_training_data(load_clean_trips(Settings(), list(months)))
    df = df.sample(min(SAMPLE_ROWS, len(df)), random_state=SEED)
    x = build_features(df)[bundle["features"]]
    sample = pd.DataFrame(
        {
            "distance": df["trip_distance"].to_numpy(),
            "actual": df[TARGET].to_numpy(),
            "pred": bundle["model"].predict(x),
        }
    )
    sub = x.iloc[:IMPORTANCE_ROWS]
    imp = permutation_importance(
        bundle["model"],
        sub,
        df[TARGET].iloc[:IMPORTANCE_ROWS],
        scoring="neg_root_mean_squared_error",
        n_repeats=3,
        random_state=SEED,
    )
    importance = pd.DataFrame(
        {"feature": sub.columns, "rmse_gain": imp.importances_mean}
    ).sort_values("rmse_gain", ascending=False)
    return sample, importance


def fig_scatter(sample):
    """Densité prix prédit / prix réel, avec la diagonale idéale.

    Parameters
    ----------
    sample : pandas.DataFrame
        Sortie de :func:`evaluate_sample`.

    Returns
    -------
    plotly.graph_objects.Figure
        Carte de densité.
    """
    cap = 150
    s = sample[(sample.actual <= cap) & (sample.pred <= cap)]
    fig = go.Figure(
        go.Histogram2d(
            x=s.actual,
            y=s.pred,
            xbins=dict(start=0, end=cap, size=2.5),
            ybins=dict(start=0, end=cap, size=2.5),
            colorscale=[
                [0, "rgba(247,246,242,0)"],
                [0.001, "#FBE6A2"],
                [0.05, "#FFC72C"],
                [0.3, "#C98F0E"],
                [1, "#171717"],
            ],
            zmin=0,
            colorbar=dict(title=dict(text="Courses", side="top")),
            hovertemplate="Réel %{x} $ · prédit %{y} $<br>"
            "<b>%{z} courses</b><extra></extra>",
        )
    )
    fig.add_scatter(
        x=[0, cap],
        y=[0, cap],
        mode="lines",
        line=dict(color=t.G500, width=1, dash="dot"),
        hoverinfo="skip",
        showlegend=False,
    )
    fig.update_layout(height=330, separators=", ")
    fig.update_xaxes(title="Prix réel ($)", range=[0, cap], showgrid=True,
                     gridcolor=t.G50)
    fig.update_yaxes(title="Prix prédit ($)", range=[0, cap])
    return fig


def fig_residuals(sample):
    """Distribution des erreurs (prédit − réel).

    Parameters
    ----------
    sample : pandas.DataFrame
        Sortie de :func:`evaluate_sample`.

    Returns
    -------
    plotly.graph_objects.Figure
        Histogramme.
    """
    err = (sample.pred - sample.actual).clip(-30, 30)
    fig = go.Figure(
        go.Histogram(
            x=err,
            xbins=dict(start=-30, end=30, size=1),
            marker=dict(color=t.INK),
            hovertemplate="Erreur %{x} $<br><b>%{y:,.0f} courses</b>"
            "<extra></extra>",
        )
    )
    fig.add_vline(x=0, line=dict(color=t.TAXI, width=2))
    fig.update_layout(height=330, bargap=0.08, separators=", ")
    fig.update_xaxes(title="Erreur (prédit − réel, $)")
    fig.update_yaxes(tickformat="~s")
    return fig


def page():
    """Page Performance du modèle."""
    bundle = model_or_stop()
    m = bundle["metrics"]
    mod, base = m["model"], m["baseline_mean"]
    model = bundle["model"]
    test = month_short(m["test_months"][0])
    train = ", ".join(month_short(x) for x in m["train_months"])

    ui.page_header(
        "Machine Learning · Performance",
        "Performance du modèle",
        "Comment le modèle de prix a été entraîné, évalué et ce que valent "
        "ses prédictions sur un mois qu'il n'a jamais vu.",
        [
            ("Algorithme", "HistGradientBoosting"),
            ("Validation", "temporelle"),
            ("Mois de test", test),
        ],
    )
    gain = 1 - mod["rmse"] / base["rmse"]
    ui.kpi_strip(
        [
            dict(label="RMSE", value=ui.num(mod["rmse"], 2), unit="$",
                 hero=True, icon="target",
                 sub="objectif du sujet : moins de 10 $", trend="up"),
            dict(label="MAE", value=ui.num(mod["mae"], 2), unit="$",
                 sub="erreur moyenne par course"),
            dict(label="R²", value=ui.num(mod["r2"], 3),
                 sub="part de la variance du prix expliquée"),
            dict(label="Référence naïve", value=ui.num(base["rmse"], 2),
                 unit="$", sub="RMSE en prédisant le prix moyen"),
            dict(label="Gain vs référence", value=ui.pct(-gain, 1),
                 sub="sur le RMSE", trend="up"),
        ],
        cols="1.3fr repeat(4, minmax(0, 1fr))",
    )

    c1, c2, c3 = st.columns([1, 1.15, 1], gap="medium")
    with c1, ui.card("pf-proto"):
        ui.card_title("Protocole", tag="validation temporelle")
        rows = [
            ("Entraînement", f"{train} · {ui.num(m['train_rows'])} courses"),
            ("Test", f"{test} · {ui.num(m['test_rows'])} courses"),
            ("Source", "RustFS <code>nyc_clean/</code> (branche 1)"),
            ("Cible", "<code>total_amount</code>, prix total payé"),
            ("Durée d'entraînement", f"{ui.num(m['training_seconds'], 1)} s"),
        ]
        ui.raw(
            "".join(
                '<div style="display:flex;justify-content:space-between;'
                'gap:1rem;padding:.5rem 0;border-top:1px solid #EFEDE7;'
                'font-size:.84rem"><span style="color:#8A877F">'
                f"{k}</span><span style='text-align:right'>{v}</span></div>"
                for k, v in rows
            )
        )
        ui.takeaway(
            "Le modèle est évalué sur le mois <b>suivant</b> l'entraînement, "
            "comme en production : pas de fuite d'information du futur."
        )
    with c2, ui.card("pf-feat"):
        ui.card_title(
            "Variables explicatives",
            f"{len(m['features'])} variables · la durée est exclue (connue "
            "seulement à l'arrivée)",
        )
        chips = "".join(
            f'<span class="ny-pill">{FEATURE_LABELS.get(f, f)}'
            + (
                ' <em style="color:#8A877F;font-style:normal">· cat.</em>'
                if f in CATEGORICAL_FEATURES
                else ""
            )
            + "</span>"
            for f in m["features"]
        )
        ui.raw(
            '<div style="display:flex;flex-wrap:wrap;gap:.4rem">'
            f"{chips}</div>"
        )
        ui.takeaway(
            "<b>cat.</b> : variables catégorielles gérées nativement par "
            "l'algorithme (pas d'encodage one-hot)."
        )
    with c3, ui.card("pf-hyper"):
        ui.card_title("Hyperparamètres", tag="scikit-learn")
        p = model.get_params()
        rows = [
            ("Itérations max.", p["max_iter"]),
            ("Itérations retenues", getattr(model, "n_iter_", "—")),
            ("Taux d'apprentissage", ui.num(p["learning_rate"], 2)),
            ("Arrêt anticipé", "oui" if p["early_stopping"] else "non"),
            ("Graine aléatoire", p["random_state"]),
        ]
        ui.raw(
            "".join(
                '<div style="display:flex;justify-content:space-between;'
                'padding:.5rem 0;border-top:1px solid #EFEDE7;'
                'font-size:.84rem"><span style="color:#8A877F">'
                f"{k}</span><b style=\"font-family:'Space Grotesk'\">{v}</b>"
                "</div>"
                for k, v in rows
            )
        )

    ui.section(f"Analyse des erreurs · échantillon de {test}")
    try:
        sample, importance = evaluate_sample(tuple(m["test_months"]))
    except OSError:
        ui.note(
            "RustFS est injoignable : l'analyse détaillée sur le mois de "
            "test n'est pas disponible. Les métriques ci-dessus restent "
            "celles calculées à l'entraînement.",
            "alert",
        )
        return

    err = sample.pred - sample.actual
    within = (err.abs() <= 5).mean()
    left, right = st.columns([1.25, 1], gap="medium")
    with left, ui.card("pf-scatter"):
        ui.card_title(
            "Prédit contre réel",
            f"{ui.num(len(sample))} courses tirées au hasard · la "
            "diagonale correspond à une prédiction parfaite",
        )
        ui.chart(fig_scatter(sample))
    with right, ui.card("pf-resid"):
        ui.card_title(
            "Distribution des erreurs",
            "Erreurs bornées à ± 30 $ pour la lisibilité",
        )
        ui.chart(fig_residuals(sample))
        ui.takeaway(
            f"<mark>{ui.pct(within, 0)}</mark> des courses sont estimées à "
            f"± 5 $ près ; erreur médiane : {ui.money(err.median())}."
        )

    left, right = st.columns(2, gap="medium")
    with left, ui.card("pf-dist"):
        ui.card_title(
            "Erreur moyenne selon la distance",
            "MAE par tranche de distance, en dollars",
        )
        sample["bucket"] = pd.cut(
            sample.distance, DIST_BINS, labels=DIST_LABELS, right=False
        )
        by = (
            sample.assign(abs_err=err.abs())
            .groupby("bucket", observed=True)
            .agg(mae=("abs_err", "mean"), n=("abs_err", "size"))
            .reset_index()
        )
        fig = go.Figure(
            go.Bar(
                x=[f"{b} mi" for b in by.bucket],
                y=by.mae,
                customdata=by.n,
                marker=dict(
                    color=[
                        t.TAXI if i == int(by.mae.idxmax()) else t.INK
                        for i in range(len(by))
                    ],
                    cornerradius=3,
                ),
                hovertemplate="%{x}<br><b>MAE %{y:.2f} $</b><br>"
                "%{customdata:,.0f} courses<extra></extra>",
            )
        )
        fig.update_layout(height=260, separators=", ")
        fig.update_yaxes(ticksuffix=" $")
        ui.chart(fig)
        ui.takeaway(
            "L'erreur croît avec la distance : les longues courses "
            "(aéroports, banlieue) ont des prix plus variables (péages, "
            "forfaits, pourboires)."
        )
    with right, ui.card("pf-imp"):
        ui.card_title(
            "Importance des variables",
            f"Hausse du RMSE quand la variable est mélangée · "
            f"{ui.num(IMPORTANCE_ROWS)} courses, 3 répétitions",
            "permutation",
        )
        imp = importance.head(8)
        fig = go.Figure(
            go.Bar(
                x=imp.rmse_gain,
                y=[FEATURE_LABELS.get(f, f) for f in imp.feature],
                orientation="h",
                marker=dict(
                    color=[t.TAXI] + [t.INK] * (len(imp) - 1),
                    cornerradius=3,
                ),
                hovertemplate="%{y}<br><b>+%{x:.2f} $</b> de RMSE"
                "<extra></extra>",
            )
        )
        fig.update_layout(height=260, separators=", ")
        fig.update_yaxes(autorange="reversed", showgrid=False)
        fig.update_xaxes(ticksuffix=" $", showgrid=True, gridcolor=t.G50)
        ui.chart(fig)
        ui.data_table(
            importance.assign(
                feature=importance.feature.map(FEATURE_LABELS),
                rmse_gain=importance.rmse_gain.round(3),
            ).rename(
                columns={
                    "feature": "Variable",
                    "rmse_gain": "Hausse du RMSE ($)",
                }
            ),
            "Toutes les variables",
        )
