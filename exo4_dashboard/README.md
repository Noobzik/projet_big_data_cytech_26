# Exercice 4 — NYC Yellow Taxi Analytics

Dashboard Streamlit/Plotly connecté au Data Warehouse PostgreSQL de l'exercice 3.
Le job Spark de l'exercice 2 doit avoir alimenté `fait_course`. Les paramètres de connexion sont lus depuis le `.env` racine par `database.py`.

## Lancer (Windows CMD ou terminal Unix)

Depuis la racine du dépôt :

```sh
docker compose up -d postgres
cd exo4_dashboard
uv sync
uv run pytest
uv run streamlit run app.py
```

Ouvrir http://localhost:8501. Les agrégations sont faites dans PostgreSQL ; seules les petites tables de résultats sont chargées dans Python. Le cache expire après cinq minutes et le bouton dans la barre latérale permet de le vider. Les filtres de dates inclusives et d'arrondissement de départ s'appliquent aux quatre KPI et aux quatre graphiques. La période initiale couvre les faits disponibles. Les catégories Unknown, N/A, etc. du référentiel sont conservées si elles ont des courses.

## Requêtes SQL versionnées

`queries.sql` est la source commune de l'application et de la recette psql. `queries.py` convertit les variables psql en paramètres Psycopg, sans interpolation de valeurs utilisateur. Lancer depuis la racine, dans CMD :

```cmd
docker compose exec -T postgres psql -U postgres -d nyc_dw -v ON_ERROR_STOP=1 -v date_debut=20240101 -v date_fin=20240131 -v arrondissement_id=0 -f - < exo4_dashboard\queries.sql
```

Les valeurs sont celles par défaut du `.env`. Sous Unix, remplacer le séparateur `\` par `/`. Les dates sont incluses ; `arrondissement_id=0` signifie tous les arrondissements.

## Recette fonctionnelle avant fusion

- Exécuter les requêtes psql et vérifier l'absence d'erreurs.
- Exécuter `uv run pytest`.
- Vérifier les quatre KPI et les quatre graphiques sur janvier 2024, tous arrondissements. Les totaux observés sur la première version étaient 2 724 055 courses, 74 662 123,40 $ facturés, 27,41 $ en moyenne et 3,30 miles en moyenne.
- Vérifier qu'un jour ou un arrondissement réduit le périmètre des quatre graphiques et KPI ; le bouton d'actualisation ne doit produire aucun avertissement.
- Vérifier que les catégories de paiement totalisent le nombre de courses sélectionnées (les pourcentages arrondis peuvent totaliser 99,99 % ou 100,01 %).
- Enregistrer quatre captures authentiques des graphiques dans `docs/dashboard/` (voir son README).

La somme de `total_amount` est le montant facturé présent dans les données, et non le revenu net des chauffeurs. Les résultats décrivent les courses conformes au contrat, pas l'intégralité des taxis NYC.
