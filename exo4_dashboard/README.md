Si utilisation de python, projet sous UV obligatoire

# Exercice 4 — Dashboard Streamlit

Le dashboard se connecte directement au Data Warehouse PostgreSQL (`nyc_dwh`) et lit la table de faits `fact_trip` avec les dimensions du modèle en flocon (exercice 3).

## Prérequis

1. Lancer l'infrastructure à la racine du projet : `docker compose up -d`.
2. Créer les tables et insérer les référentiels (`exo3_sql_olap/creation.sql` puis `insertion.sql`).
3. Lancer le job Spark de l'exercice 2 pour remplir `fact_trip`.

## Lancement

```bash
cd exo4_dashboard
uv sync
uv run streamlit run app.py
```

Puis ouvrir http://localhost:8501.

La connexion utilise les mêmes variables d'environnement que le job Spark, toutes optionnelles : `PG_HOST` (`localhost`), `PG_PORT` (`5432`), `PG_DB` (`nyc_dwh`), `PG_USER` (`dwh`), `PG_PASSWORD` (`dwh`).

## Contenu

- **Indicateurs** : nombre de courses, chiffre d'affaires, prix moyen, distance moyenne, pourboire moyen.
- **Onglet Activité** : courses par jour et par heure de prise en charge.
- **Onglet Zones** : chiffre d'affaires par arrondissement de départ et top 10 des zones de départ.
- **Onglet Paiements et tarifs** : courses par moyen de paiement et prix moyen par type de tarif.
- **Filtre** : arrondissement de départ, appliqué à toute la page.
