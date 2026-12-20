"""Interface Streamlit pour comparer les modèles de prédiction des tarifs NYC taxi."""

from __future__ import annotations

import math
import sys
from pathlib import Path
from typing import Any

import joblib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import streamlit as st
from matplotlib.ticker import FormatStrFormatter
from sklearn.metrics import mean_squared_error
from sklearn.tree import plot_tree


def find_pipeline_dir() -> Path:
    """Trouver le dossier contenant le pipeline (config.py, model_pipeline.py)."""
    search_locations = [Path.cwd(), Path(__file__).resolve().parent]
    for location in search_locations:
        for candidate in (location, *location.parents):
            # le pipeline peut être à la racine ou dans machine-learning_exercice5
            for pipeline_dir in (candidate, candidate / "machine-learning_exercice5"):
                if (pipeline_dir / "model_pipeline.py").is_file():
                    return pipeline_dir.resolve()

    locations = ", ".join(str(path.resolve()) for path in search_locations)
    raise FileNotFoundError(
        "Impossible de trouver model_pipeline.py à la racine ou dans "
        f"machine-learning_exercice5/. Emplacements examinés : {locations}"
    )


PIPELINE_DIR = find_pipeline_dir()
if str(PIPELINE_DIR) not in sys.path:
    sys.path.insert(0, str(PIPELINE_DIR))

# les chemins viennent de config.yaml, résolus depuis la racine du projet
from config import ROOT, ConfigController  # noqa: E402
from data_splitting import DEFAULTS_PATH, INPUT_DIR  # noqa: E402
from model_prediction import fare_config, predict_batches  # noqa: E402
from model_training import MODEL_DIR, MODEL_FILENAMES  # noqa: E402

config = ConfigController.get_config(ROOT / "config.yaml")
ml_config = config.get("machine_learning", {})
st_config = config.get("streamlit", {})
rf_config = ml_config["random_forest"]

TARGET = ml_config["target_column"]
MODEL_LABELS: dict[int, str] = st_config["model_labels"]
FEATURE_UNITS: dict[str, str] = st_config.get("feature_units", {})
CURRENCY = st_config.get("currency", "$")
TAXI_ZONE_LOOKUP_URL = st_config["taxi_zone_lookup_url"]
MEAN_FEATURES = set(ml_config["mean_features"])

TEST_FILES = [INPUT_DIR / "X_test.parquet", INPUT_DIR / "y_test.parquet"]

PAYMENT_TYPE_LABELS = {
    0: "Flex fare",
    1: "Credit card",
    2: "Cash",
    3: "No charge",
    4: "Dispute",
    5: "Unknown",
    6: "Voided trip",
}
RATE_CODE_LABELS = {
    1: "Standard rate",
    2: "JFK",
    3: "Newark",
    4: "Nassau or Westchester",
    5: "Negotiated fare",
    6: "Group ride",
    99: "Null / unknown",
}
FEATURE_LABELS = {
    "payment_type": "Mode de paiement",
    "RatecodeID": "Type de tarif",
    "PULocationID": "Zone de départ",
    "DOLocationID": "Zone d'arrivée",
}
CATEGORICAL_FEATURES = {"payment_type", "RatecodeID", "PULocationID", "DOLocationID"}


@st.cache_data(show_spinner=False)
def load_taxi_zone_lookup() -> dict[int, str]:
    """Charger la correspondance officielle entre les ids et les zones TLC."""
    fallback = {
        1: "Newark Airport (EWR)",
        132: "JFK Airport (Queens)",
        138: "LaGuardia Airport (Queens)",
        161: "Midtown Center (Manhattan)",
    }
    try:
        zones = pd.read_csv(TAXI_ZONE_LOOKUP_URL)
        required_columns = {"LocationID", "Borough", "Zone"}
        if not required_columns.issubset(zones.columns):
            return fallback
        zones = zones.dropna(subset=["LocationID", "Zone"])
        return {
            int(row.LocationID): f"{row.Zone} ({row.Borough})"
            for row in zones.itertuples(index=False)
        }
    except Exception:
        return fallback


def display_feature_name(feature_name: str) -> str:
    """Retourner un nom lisible pour une feature."""
    return FEATURE_LABELS.get(feature_name, feature_name)


def feature_unit(feature_name: str) -> str:
    """Retourner l'unité d'une feature (chaîne vide si aucune)."""
    return FEATURE_UNITS.get(feature_name, "")


def display_feature_name_with_unit(feature_name: str) -> str:
    """Retourner le nom lisible d'une feature suivi de son unité."""
    unit = feature_unit(feature_name)
    name = display_feature_name(feature_name)
    return f"{name} ({unit})" if unit else name


def format_feature_value(
    feature_name: str,
    value: float,
    zone_lookup: dict[int, str],
) -> str:
    """Afficher les codes catégoriels avec leur libellé."""
    numeric_value = float(value)
    if not math.isfinite(numeric_value):
        return str(value)

    if feature_name in CATEGORICAL_FEATURES:
        code = int(round(numeric_value))
        if feature_name == "payment_type":
            label = PAYMENT_TYPE_LABELS.get(code, "Code inconnu")
        elif feature_name == "RatecodeID":
            label = RATE_CODE_LABELS.get(code, "Code inconnu")
        else:
            label = zone_lookup.get(code, "Zone inconnue")
        return f"{code} — {label}"

    return f"{numeric_value:g}"


def format_feature_value_with_unit(
    feature_name: str,
    value: float,
    zone_lookup: dict[int, str],
) -> str:
    """Afficher une valeur suivie de son unité (sauf codes catégoriels)."""
    text = format_feature_value(feature_name, value, zone_lookup)
    unit = feature_unit(feature_name)
    if feature_name in CATEGORICAL_FEATURES or not unit:
        return text
    return f"{text} {unit}"


def categorical_options(
    feature_name: str,
    default_value: float,
    zone_lookup: dict[int, str],
) -> list[int]:
    """Construire les choix possibles pour les features catégorielles."""
    if feature_name == "payment_type":
        options = list(PAYMENT_TYPE_LABELS)
    elif feature_name == "RatecodeID":
        options = list(RATE_CODE_LABELS)
    elif feature_name in {"PULocationID", "DOLocationID"}:
        options = list(zone_lookup)
    else:
        return []

    default_code = int(round(float(default_value)))
    if default_code not in options:
        options.append(default_code)
    return sorted(set(options))


def default_method(feature_name: str) -> str:
    """Retourner la méthode utilisée pour la valeur par défaut d'une feature."""
    return "Moyenne" if feature_name in MEAN_FEATURES else "Mode"


# vérifier les fichiers nécessaires avant de lancer les calculs

def get_file_signature(paths: list[Path]) -> tuple[tuple[str, int, int], ...]:
    """Retourner une signature pour invalider le cache."""
    signature = []
    for path in paths:
        if path.exists():
            stat = path.stat()
            signature.append((str(path), stat.st_mtime_ns, stat.st_size))
        else:
            signature.append((str(path), -1, -1))
    return tuple(signature)


@st.cache_resource(show_spinner=False)
def load_artifacts(
    signature: tuple[tuple[str, int, int], ...],
) -> dict[int, dict[str, Any]]:
    """Charger les modèles entraînés, indexés par numéro."""
    del signature
    return {
        number: joblib.load(MODEL_DIR / filename)
        for number, filename in MODEL_FILENAMES.items()
    }


@st.cache_resource(show_spinner=False)
def load_feature_defaults(
    signature: tuple[tuple[str, int, int], ...],
) -> pd.Series:
    """Charger les valeurs par défaut des features calculées sur le train."""
    del signature
    return joblib.load(DEFAULTS_PATH)


@st.cache_data(show_spinner=False)
def load_test_data(
    signature: tuple[tuple[str, int, int], ...],
) -> tuple[pd.DataFrame, pd.Series]:
    """Charger les features et la cible de test."""
    del signature
    x_test = pd.read_parquet(INPUT_DIR / "X_test.parquet")
    y_test = pd.read_parquet(INPUT_DIR / "y_test.parquet")[TARGET]
    return x_test, y_test.astype(float)


@st.cache_data(show_spinner="Calcul des prédictions et des métriques sur le test...")
def calculate_test_results(
    signature: tuple[tuple[str, int, int], ...],
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Produire les métriques et les prédictions de test."""
    del signature
    defaults = joblib.load(DEFAULTS_PATH)
    x_test, y_test = load_test_data(get_file_signature(TEST_FILES))

    metric_rows = []
    comparison = pd.DataFrame({"Prix réel moyen": y_test.to_numpy()})

    for number, filename in MODEL_FILENAMES.items():
        artifact = joblib.load(MODEL_DIR / filename)
        predictions = predict_batches(number, x_test, artifact, defaults)
        predictions = predictions.to_numpy(dtype=float)

        model_size_kb = (MODEL_DIR / filename).stat().st_size / 1024
        metric_rows.append(
            {
                "Modèle": MODEL_LABELS[number],
                f"RMSE ({CURRENCY})": float(
                    np.sqrt(mean_squared_error(y_test, predictions))
                ),
                "Poids du modèle (Ko)": model_size_kb,
            }
        )
        comparison[f"{number}_prediction"] = predictions

    return pd.DataFrame(metric_rows), comparison


ACTUAL_LABEL = "Prix réel moyen"


def std_column(label: str) -> str:
    """Retourner le nom de la colonne d'écart-type associée à une série."""
    return f"{label} écart-type"


def build_price_buckets(
    comparison: pd.DataFrame,
    number_of_bins: int,
    binning_method: str,
) -> pd.DataFrame:
    """Regrouper les prix réels et prédits par tranche (moyenne et écart-type)."""
    data = comparison.copy()
    actual = data["Prix réel moyen"]

    if actual.nunique() < 2:
        data["tranche"] = "prix unique"
    elif binning_method == "Quantiles équilibrés":
        data["tranche"] = pd.qcut(
            actual,
            q=number_of_bins,
            duplicates="drop",
        )
    else:
        minimum = float(actual.min())
        maximum = float(actual.max())
        edges = np.linspace(minimum, maximum, number_of_bins + 1)
        data["tranche"] = pd.cut(
            actual,
            bins=edges,
            include_lowest=True,
            duplicates="drop",
        )

    aggregation = {
        ACTUAL_LABEL: (ACTUAL_LABEL, "mean"),
        std_column(ACTUAL_LABEL): (ACTUAL_LABEL, "std"),
        "Effectif": (ACTUAL_LABEL, "size"),
    }
    for number in MODEL_FILENAMES:
        label = MODEL_LABELS[number]
        aggregation[label] = (f"{number}_prediction", "mean")
        aggregation[std_column(label)] = (f"{number}_prediction", "std")

    summary = (
        data.groupby("tranche", observed=True)
        .agg(**aggregation)
        .reset_index()
    )
    # écart-type indéfini pour une tranche à une seule course
    std_columns = [column for column in summary.columns if column.endswith(" écart-type")]
    summary[std_columns] = summary[std_columns].fillna(0.0)
    summary["tranche"] = summary["tranche"].map(
        lambda interval: (
            f"{interval.left:.2f} – {interval.right:.2f}"
            if isinstance(interval, pd.Interval)
            else str(interval)
        )
    )
    return summary


def display_price_comparison(
    summary: pd.DataFrame,
    selected: list[str],
    show_std: bool = False,
) -> None:
    """Afficher les prix moyens par tranche, avec l'aire moyenne ± écart-type."""
    figure, axis = plt.subplots(figsize=(13, 6))
    positions = np.arange(len(summary))

    for label in selected:
        mean = summary[label].to_numpy()
        std = summary[std_column(label)].to_numpy()
        (line,) = axis.plot(
            positions,
            mean,
            marker="o",
            markersize=3.5,
            linewidth=1.4,
            alpha=0.85,
            label=label,
        )
        if show_std:
            axis.fill_between(
                positions,
                mean - std,
                mean + std,
                color=line.get_color(),
                alpha=0.12,
                linewidth=0,
            )

    axis.set_xticks(positions)
    axis.set_xticklabels(summary["tranche"], rotation=30, ha="right")
    axis.set_xlabel(f"Tranche du prix réel {TARGET} ({CURRENCY})")
    axis.set_ylabel(
        f"Prix moyen ({CURRENCY}) ± écart-type" if show_std else f"Prix moyen ({CURRENCY})"
    )
    axis.yaxis.set_major_formatter(FormatStrFormatter("%.2f"))
    axis.set_title(
        "Prix réel moyen et prix prédits moyens par tranche"
        + (" (± 1 écart-type)" if show_std else "")
    )
    axis.grid(axis="y", alpha=0.25)
    if selected:
        axis.legend()
    figure.tight_layout()
    st.pyplot(figure, width="stretch")
    plt.close(figure)


def display_taxi_rule() -> None:
    """Expliquer la logique implémentée dans le modèle à règles."""
    fare = fare_config
    money = CURRENCY
    st.subheader(f"Logique de calcul — {MODEL_LABELS[2]}")
    st.markdown(
        "Le modèle estime d'abord les unités du compteur à partir de la "
        "distance, de la durée et de la vitesse moyenne. Il ajoute ensuite "
        "les suppléments fixes et ceux déduits de l'heure et du jour."
    )

    st.latex(
        r"\text{Tarif compteur} = "
        + f"{fare['intercept']:.2f} + {fare['slope']:.2f}"
        + r" \times N"
    )
    st.latex(
        r"N = \begin{cases}"
        + r"\left\lceil \dfrac{d}{" + f"{fare['distance_unit_miles']:g}" + r"} \right\rceil "
        + r"& \text{si } v \geq " + f"{fare['speed_threshold_mph']:g}" + r" \text{ mph} \\"
        + r"\left\lceil \dfrac{t}{" + f"{fare['time_unit_minutes']:g}" + r"} \right\rceil "
        + r"& \text{sinon}"
        + r"\end{cases}"
    )
    st.caption(
        "d : distance en miles (mi) · t : durée en minutes (min) · "
        "v : vitesse moyenne en miles par heure (mph) · "
        f"tarifs en {money}"
    )
    st.latex(
        r"\text{Prédiction} = \text{Tarif compteur} + \text{improvement} "
        r"+ \text{MTA} + \text{extra}"
    )

    rule_terms = pd.DataFrame(
        [
            (
                "Tarif compteur",
                f"{fare['intercept']:.2f} + {fare['slope']:.2f} × N",
                money,
                "Calculé à partir de la distance ou de la durée",
            ),
            (
                "improvement_surcharge",
                f"{fare['improvement_surcharge']:.2f}",
                money,
                "Valeur fixe",
            ),
            ("mta_tax", f"{fare['mta_tax']:.2f}", money, "Valeur fixe"),
            (
                "extra",
                f"0.00, {fare['night_surcharge']:.2f} ou {fare['rush_surcharge']:.2f}",
                money,
                "Déduit de l'heure et du jour",
            ),
        ],
        columns=["Terme", "Valeur / calcul", "Unité", "Règle appliquée"],
    )
    st.dataframe(rule_terms, hide_index=True, width="stretch")

    st.markdown(
        "**Calcul de `extra` :** "
        f"{fare['night_surcharge']:.2f} {money} si l'heure est comprise entre "
        f"{fare['night_start_hour']} h et {fare['night_end_hour']} h ; "
        f"{fare['rush_surcharge']:.2f} {money} si le trajet a lieu un jour de "
        f"semaine entre {fare['rush_start_hour']} h et {fare['rush_end_hour']} h ; "
        f"0.00 {money} sinon."
    )
    st.info(
        "Il s'agit de la logique d'estimation codée dans `model_prediction.py`, "
        "pas d'une reconstitution exacte du compteur. La vitesse moyenne ne "
        "permet pas de connaître l'alternance réelle entre déplacement "
        "et attente. Les composantes exclues des features (pourboire, péages, "
        "congestion, CBD, `Airport_fee`) ne sont pas ajoutées."
    )


def display_linear_weights(
    artifacts: dict[int, dict[str, Any]],
    feature_columns: list[str],
) -> None:
    """Afficher l'intercept et les coefficients de la régression linéaire."""
    st.subheader("Poids de la régression linéaire")
    estimator = artifacts[3]["estimator"]
    coefficients = np.asarray(estimator.coef_).reshape(-1)

    if len(coefficients) != len(feature_columns):
        st.warning(
            "Le nombre de coefficients et de features ne correspond pas"
        )
        return

    st.metric("Intercept", f"{float(estimator.intercept_):,.4f} {CURRENCY}")
    weights = pd.DataFrame(
        {
            "Feature": [display_feature_name(name) for name in feature_columns],
            "Unité de la feature": [feature_unit(name) for name in feature_columns],
            f"Coefficient ({CURRENCY} par unité)": coefficients,
            f"Valeur absolue ({CURRENCY} par unité)": np.abs(coefficients),
        }
    ).sort_values(f"Valeur absolue ({CURRENCY} par unité)", ascending=False)
    st.dataframe(
        weights.style.format(
            {
                f"Coefficient ({CURRENCY} par unité)": "{:+.6f}",
                f"Valeur absolue ({CURRENCY} par unité)": "{:.6f}",
            }
        ),
        hide_index=True,
        width="stretch",
    )
    st.caption(
        f"Chaque coefficient représente la variation prédite de `{TARGET}` "
        f"(en {CURRENCY}) pour une unité supplémentaire de la feature, "
        "toutes les autres étant constantes."
    )


def display_random_forest(
    artifacts: dict[int, dict[str, Any]],
    feature_columns: list[str],
) -> None:
    """Afficher l'importance des features et un arbre de la forêt."""
    st.subheader("Random Forest")
    estimator = artifacts[4]["estimator"]
    trees = estimator.estimators_
    st.caption(
        f"Forêt de {len(trees)} arbres, profondeur maximale "
        f"{rf_config['max_depth']}, entraînée sur au plus "
        f"{rf_config['max_train_rows']:,} lignes (échantillon du train)."
    )

    importances = pd.DataFrame(
        {
            "Feature": [display_feature_name_with_unit(name) for name in feature_columns],
            "Importance": estimator.feature_importances_,
        }
    ).sort_values("Importance", ascending=False)
    st.markdown("**Importance des features** (part de la réduction de variance, sans unité)")
    st.bar_chart(
        importances.head(15),
        x="Feature",
        y="Importance",
        horizontal=True,
        width="stretch",
    )

    tree_index = st.slider(
        "Arbre à afficher",
        min_value=1,
        max_value=len(trees),
        value=1,
        help="Sélectionne un arbre parmi les arbres de la forêt",
    )
    max_depth = st.slider(
        "Profondeur maximale affichée",
        min_value=1,
        max_value=6,
        value=3,
    )

    figure, axis = plt.subplots(figsize=(22, 10))
    plot_tree(
        trees[tree_index - 1],
        feature_names=feature_columns,
        filled=True,
        rounded=True,
        max_depth=max_depth,
        fontsize=8,
        ax=axis,
    )
    axis.set_title(
        f"Arbre {tree_index} — profondeur affichée : {max_depth} "
        f"(valeurs en {CURRENCY})"
    )
    figure.tight_layout()
    st.pyplot(figure, width="stretch")
    plt.close(figure)
    st.caption(
        f"Seul l'arbre sélectionné est dessiné : afficher les {len(trees)} arbres "
        "simultanément serait illisible. Augmente la profondeur pour voir "
        f"davantage de niveaux. `value` est le prix moyen prédit ({CURRENCY})."
    )


def parse_feature_values(
    raw_values: dict[str, str],
    defaults: pd.Series,
) -> pd.DataFrame:
    """Remplacer les champs vides par les valeurs par défaut du train."""
    values: dict[str, float] = {}
    for feature_name, raw_value in raw_values.items():
        if raw_value.strip() == "":
            values[feature_name] = float(defaults[feature_name])
            continue

        try:
            value = float(raw_value.strip().replace(",", "."))
        except ValueError as error:
            raise ValueError(
                f"Valeur invalide pour {feature_name} : {raw_value}"
            ) from error

        if not math.isfinite(value):
            raise ValueError(f"La valeur de {feature_name} doit être finie")
        values[feature_name] = value

    return pd.DataFrame([values], columns=list(raw_values))


def display_interactive_prediction(
    artifacts: dict[int, dict[str, Any]],
    defaults: pd.Series,
    zone_lookup: dict[int, str],
) -> None:
    """prédire en remplaçant les champs vides par la moyenne ou le mode du train."""
    st.subheader("Tester une prédiction")
    feature_columns = list(defaults.index)

    st.markdown(
        "Les champs sont volontairement vides. Une feature non renseignée "
        "reprend sa valeur par défaut calculée sur `X_train` : moyenne pour "
        f"{', '.join(f'`{name}`' for name in ml_config['mean_features'])}, "
        "mode pour les autres. L'unité attendue est indiquée entre parenthèses."
    )

    raw_values: dict[str, str] = {}
    with st.form("interactive_prediction_form"):
        columns = st.columns(3)
        for index, feature_name in enumerate(feature_columns):
            default_value = float(defaults[feature_name])
            label = display_feature_name_with_unit(feature_name)
            with columns[index % 3]:
                if feature_name in CATEGORICAL_FEATURES:
                    options = categorical_options(
                        feature_name,
                        default_value,
                        zone_lookup,
                    )
                    selected_value = st.selectbox(
                        label,
                        options=[None, *options],
                        index=0,
                        format_func=lambda value, name=feature_name, default=default_value: (
                            f"Valeur par défaut : "
                            f"{format_feature_value(name, default, zone_lookup)}"
                            if value is None
                            else format_feature_value(name, float(value), zone_lookup)
                        ),
                        key=f"feature_input_{feature_name}",
                    )
                    raw_values[feature_name] = (
                        "" if selected_value is None else str(selected_value)
                    )
                else:
                    raw_values[feature_name] = st.text_input(
                        label,
                        value="",
                        placeholder=(
                            "vide = "
                            + format_feature_value_with_unit(
                                feature_name,
                                default_value,
                                zone_lookup,
                            )
                        ),
                        key=f"feature_input_{feature_name}",
                    )
        submitted = st.form_submit_button("Calculer les quatre prédictions")

    if submitted:
        try:
            input_row = parse_feature_values(raw_values, defaults)
        except ValueError as error:
            st.error(str(error))
            return

        predictions = {}
        for number in MODEL_FILENAMES:
            prediction = predict_batches(
                number,
                input_row,
                artifacts[number],
                defaults,
            ).iloc[0]
            predictions[MODEL_LABELS[number]] = float(prediction)

        st.markdown(f"**Prix prédits ({CURRENCY})**")
        result_columns = st.columns(len(predictions))
        for column, (model_label, prediction) in zip(
            result_columns, predictions.items(), strict=True
        ):
            with column:
                st.metric(model_label, f"{prediction:,.2f} {CURRENCY}")

        used_defaults = [
            feature_name
            for feature_name, raw_value in raw_values.items()
            if raw_value.strip() == ""
        ]
        st.caption(
            f"{len(used_defaults)} feature(s) ont utilisé leur valeur par défaut "
            f"du train sur {len(feature_columns)}."
        )
        with st.expander("Voir les valeurs réellement utilisées"):
            used_values = pd.DataFrame(
                {
                    "Feature": [
                        display_feature_name(name) for name in feature_columns
                    ],
                    "Valeur utilisée": [
                        format_feature_value(
                            name,
                            float(input_row.iloc[0][name]),
                            zone_lookup,
                        )
                        for name in feature_columns
                    ],
                    "Unité": [feature_unit(name) for name in feature_columns],
                    "Source": [
                        (
                            f"{default_method(name)} de X_train"
                            if raw_values[name].strip() == ""
                            else "Valeur saisie"
                        )
                        for name in feature_columns
                    ],
                }
            )
            st.dataframe(used_values, hide_index=True, width="stretch")


def main() -> None:
    """Afficher le tableau de bord des modèles de prédiction."""
    st.set_page_config(
        page_title="NYC Taxi — comparaison des modèles",
        page_icon="🚕",
        layout="wide",
    )
    st.title("NYC Taxi — comparaison et prédiction des tarifs")
    st.markdown(
        f"Tableau de bord des modèles entraînés pour prédire `{TARGET}` "
        f"(en {CURRENCY}) à partir des caractéristiques d'une course."
    )

    expected_files = [
        MODEL_DIR / filename for filename in MODEL_FILENAMES.values()
    ] + [DEFAULTS_PATH]
    missing_files = [path for path in expected_files if not path.is_file()]
    if missing_files:
        st.error("Certains fichiers de modèles sont absents :")
        st.caption(f"Racine du projet détectée : `{ROOT}`")
        for path in missing_files:
            st.write(f"- `{path}`")
        st.markdown(
            "Génère les fichiers depuis le dossier du pipeline, puis relance "
            "l'application :"
        )
        st.code(
            "uv run data_pipeline.py\n"
            "uv run model_pipeline.py\n"
            "uv run streamlit run streamlit_app.py",
            language="powershell",
        )
        st.stop()

    artifacts = load_artifacts(get_file_signature(expected_files))
    defaults = load_feature_defaults(get_file_signature([DEFAULTS_PATH]))
    feature_columns = list(defaults.index)
    zone_lookup = load_taxi_zone_lookup()

    test_available = all(path.is_file() for path in TEST_FILES)

    st.header("1. Évaluation des modèles")
    if test_available:
        try:
            metrics, comparison = calculate_test_results(
                get_file_signature(expected_files + TEST_FILES)
            )
            st.caption(
                f"Évaluation sur {len(comparison):,} courses de "
                "l'ensemble de test"
            )
            st.dataframe(
                metrics.style.format(
                    {
                        f"RMSE ({CURRENCY})": "{:.2f}",
                        "Poids du modèle (Ko)": "{:.2f}",
                    }
                ),
                hide_index=True,
                width="stretch",
            )
            st.caption(
                f"Le RMSE est exprimé en {CURRENCY}. Le poids correspond à la "
                "taille du fichier modèle `.joblib` sauvegardé, en kilo-octets (Ko)."
            )

            st.subheader("Prix moyen par tranche de prix réel")
            control_columns = st.columns(2)
            with control_columns[0]:
                number_of_bins = st.slider(
                    "Nombre de tranches",
                    min_value=5,
                    max_value=10,
                    value=5,
                )
            with control_columns[1]:
                binning_method = st.selectbox(
                    "Méthode de découpage",
                    ["Quantiles équilibrés", "Intervalles de même largeur"],
                )

            st.markdown("**Séries affichées**")
            series_labels = [ACTUAL_LABEL, *MODEL_LABELS.values()]
            checkbox_columns = st.columns(len(series_labels))
            selected = [
                label
                for column, label in zip(checkbox_columns, series_labels, strict=True)
                if column.checkbox(label, value=True, key=f"show_{label}")
            ]

            show_std = st.toggle("Afficher l'écart-type (moyenne ± 1 écart-type)", value=False)

            summary = build_price_buckets(
                comparison,
                number_of_bins,
                binning_method,
            )
            if not selected:
                st.info("Coche au moins une série pour afficher le graphique.")
            display_price_comparison(summary, selected, show_std)

            displayed_columns = ["tranche", "Effectif"] + [
                column
                for label in selected
                for column in ((label, std_column(label)) if show_std else (label,))
            ]
            summary = summary[displayed_columns]
            price_columns = [
                column for column in displayed_columns
                if column not in ("tranche", "Effectif")
            ]
            st.caption(
                f"Les prix et écarts-types des colonnes sont en {CURRENCY} ; "
                "`Effectif` est un nombre de courses. Si l'écart-type est "
                "affiché, la zone colorée couvre la moyenne ± 1 écart-type de la tranche."
            )
            st.dataframe(
                summary.style.format(
                    {
                        **{column: "{:.2f}" for column in price_columns},
                        "Effectif": "{:,}",
                    }
                ),
                hide_index=True,
                width="stretch",
            )
        except Exception as error:
            st.warning(
                "Impossible de calculer les métriques de test : "
                f"{error}"
            )
    else:
        st.warning(
            "Les fichiers `X_test.parquet` et `y_test.parquet` sont "
            "nécessaires pour les métriques et le graphique. Les sections "
            "d'explication et de prédiction restent disponibles."
        )

    st.divider()
    st.header("2. Explication des modèles")
    display_taxi_rule()

    st.divider()
    display_linear_weights(artifacts, feature_columns)

    st.divider()
    display_random_forest(artifacts, feature_columns)

    st.divider()
    st.header("3. Valeurs par défaut des features")
    defaults_table = pd.DataFrame(
        {
            "Feature": [display_feature_name(name) for name in feature_columns],
            "Méthode": [default_method(name) for name in feature_columns],
            "Valeur par défaut": [
                format_feature_value(name, float(defaults[name]), zone_lookup)
                for name in feature_columns
            ],
            "Unité": [feature_unit(name) for name in feature_columns],
        }
    )
    st.caption(
        f"Moyenne pour {', '.join(ml_config['mean_features'])} ; mode pour "
        "toutes les autres features. Les statistiques sont calculées sur X_train."
    )
    st.dataframe(defaults_table, hide_index=True, width="stretch")

    st.divider()
    display_interactive_prediction(artifacts, defaults, zone_lookup)


if __name__ == "__main__":
    main()
