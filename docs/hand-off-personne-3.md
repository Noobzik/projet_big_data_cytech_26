# Passation — Personne 3

Dernière mise à jour : 2026-12-09  
Branche : `exo3-olap-dashboard`  
Dernier commit vérifié : `908cc9a Fix fresh warehouse initialization and card tip metric`

## 1. Le goal

Construire et stabiliser la partie Personne 3 du projet NYC Taxi :

- le modèle OLAP PostgreSQL ;
- les scripts d’initialisation, d’insertion et de vérification ;
- le rôle PostgreSQL en lecture seule ;
- le dashboard Streamlit ;
- la conteneurisation Docker ;
- les benchmarks et la documentation nécessaires à la review.

L’objectif de cette passation est de permettre la reprise après intégration du travail des autres membres, sans refaire les erreurs déjà rencontrées et sans contourner le pipeline de la Branche 2.

## 2. Où en sont les choses

### Validé

- La branche `exo3-olap-dashboard` est propre et poussée sur le dépôt distant.
- La configuration Docker Compose est valide.
- L’image du dashboard se reconstruit correctement.
- PostgreSQL démarre sur un volume neuf.
- Les 265 zones TLC sont chargées dans `dim_location`.
- Le dashboard démarre et son healthcheck Streamlit répond correctement.
- Le dashboard gère les erreurs de connexion et les tables vides.
- Le calcul du taux de pourboire filtre maintenant l’identifiant métier de la carte bancaire.

### État actuel de la base de test

Après une initialisation propre, les vérifications ont donné :

```text
dim_location       : 265 lignes
fact_trip          : 0 ligne
ops.ingestion_log  : 0 ligne
ops.dq_metrics     : 0 ligne
```

Le dashboard est donc techniquement opérationnel, mais les indicateurs et graphiques qui dépendent de `fact_trip` restent en état vide.

### Dépendances restantes

La Branche 2 doit encore alimenter correctement :

- `public.fact_trip` ;
- `ops.ingestion_log` ;
- `ops.dq_metrics`.

La carte choroplèthe nécessite également la géométrie officielle TLC, qui n’est pas encore intégrée.

## 3. Fichiers impliqués

### Entrepôt OLAP

- [`exo3_sql_olap/creation.sql`](../exo3_sql_olap/creation.sql) : dimensions, table de faits, contraintes et index.
- [`exo3_sql_olap/insertion.sql`](../exo3_sql_olap/insertion.sql) : dimensions de référence et zones TLC officielles.
- [`exo3_sql_olap/verification.sql`](../exo3_sql_olap/verification.sql) : contrôles de cohérence.
- [`exo3_sql_olap/00_create_readonly_role.sql`](../exo3_sql_olap/00_create_readonly_role.sql) : création du rôle de lecture seule.
- [`exo3_sql_olap/zz_grant_readonly_role.sql`](../exo3_sql_olap/zz_grant_readonly_role.sql) : permissions du dashboard.
- [`exo3_sql_olap/outils/benchmarks.sql`](../exo3_sql_olap/outils/benchmarks.sql) : benchmarks à exécuter manuellement après initialisation et chargement des faits.

### Dashboard

- [`exo4_dashboard/app.py`](../exo4_dashboard/app.py) : interface Streamlit et requêtes PostgreSQL.
- [`exo4_dashboard/Dockerfile`](../exo4_dashboard/Dockerfile) : image non-root du dashboard.
- [`exo4_dashboard/pyproject.toml`](../exo4_dashboard/pyproject.toml) : dépendances Python.
- [`exo4_dashboard/uv.lock`](../exo4_dashboard/uv.lock) : verrouillage des dépendances.
- [`exo4_dashboard/README.md`](../exo4_dashboard/README.md) : lancement local et Docker.

### Infrastructure et documentation

- [`docker-compose.yml`](../docker-compose.yml) : PostgreSQL, RustFS, Spark et dashboard.
- [`.env.example`](../.env.example) : variables d’environnement de développement.
- [`docs/architecture.md`](architecture.md) : flux TLC → RustFS → Spark → PostgreSQL → dashboard.
- [`docs/data-acquisition.md`](data-acquisition.md) : source officielle TLC et données réelles disponibles.
- [`docs/progress.md`](progress.md) : suivi des tâches de Personne 3.
- [`docs/decisions.md`](decisions.md) : décisions techniques et limites connues.

## 4. Ce qui a changé

- Création du modèle OLAP PostgreSQL avec dimensions, faits, contraintes et index.
- Ajout du référentiel officiel TLC des 265 zones.
- Ajout de la journalisation d’ingestion et des métriques de qualité.
- Ajout du rôle PostgreSQL en lecture seule.
- Création des vues Overview, Urban Toll et Data Quality.
- Refonte visuelle du dashboard : contraste, navigation, états vides, responsive design et accessibilité.
- Ajout des états explicites pour PostgreSQL indisponible, tables vides et absence de données.
- Ajout de l’acquisition des données TLC réelles de janvier 2025 dans RustFS.
- Ajout de la documentation d’architecture et de l’avancement.
- Déplacement du benchmark hors du dossier d’auto-initialisation PostgreSQL.
- Correction du taux de pourboire : `payment_type_id = 1` correspond à `Credit card`, tandis que `payment_type_key = 1` correspond à `Flex Fare`.
- Conteneurisation du dashboard avec un utilisateur non privilégié et un healthcheck.
- Validation effectuée avec une base PostgreSQL temporaire et un volume neuf.

## 5. Ce qui a échoué et pourquoi — **DO NOT REPEAT**

### Ne pas placer les benchmarks directement dans le dossier d’initialisation

`benchmarks.sql` était directement placé dans `exo3_sql_olap/`. PostgreSQL exécutait alors ce fichier avant `creation.sql`, car l’ordre alphabétique faisait passer `benchmarks.sql` avant la création de `dim_location` et `fact_trip`.

Résultat : échec sur un volume neuf avec `dim_location does not exist`.

Correction : le benchmark se trouve maintenant dans `exo3_sql_olap/outils/` et doit être lancé manuellement après l’initialisation.

### Ne pas confondre clé technique et identifiant métier

`payment_type_key = 1` ne signifie pas carte bancaire. Dans notre dimension :

```text
payment_type_key = 1, payment_type_id = 0 : Flex Fare
payment_type_key = 2, payment_type_id = 1 : Credit card
```

Pour les filtres provenant du métier TLC, utiliser `payment_type_id` via la jointure avec `dim_payment_type`.

### Ne pas tester uniquement avec un volume PostgreSQL existant

Les scripts d’initialisation PostgreSQL ne sont exécutés automatiquement que lors de la création du volume. Un volume déjà existant peut masquer une erreur d’ordre ou de dépendance.

Toujours valider le démarrage sur un volume temporaire neuf avant la review. Ne pas supprimer le volume de travail partagé sans accord explicite.

### Ne pas considérer RustFS comme un chargement PostgreSQL terminé

La présence du fichier TLC dans RustFS ne signifie pas que le dashboard dispose de faits. Il faut vérifier que le pipeline a réellement alimenté `fact_trip`, `ops.ingestion_log` et `ops.dq_metrics`.

### Ne pas utiliser `nyc_taxi` dans les instructions de connexion

Le nom de base du projet est `nyc_dw`. Toute documentation ou commande de test doit utiliser cette valeur, sauf modification explicite de la configuration Compose.

### Ne pas déclarer les benchmarks significatifs avec une table de faits vide

Un benchmark exécuté avec `fact_trip = 0` peut vérifier la syntaxe, mais ne permet pas de justifier les performances OLAP. Les résultats finaux doivent être collectés après le backfill réel.

### Problème de style restant

Le dashboard fonctionne, mais une longue ligne HTML intégrée dans [`exo4_dashboard/app.py`](../exo4_dashboard/app.py) reste détectable par une règle flake8 `E501` stricte. Elle doit être nettoyée avant une CI qui bloque sur cette règle.

## 6. La prochaine étape

Après récupération du travail des autres membres :

1. Récupérer la branche distante et intégrer la Branche 2 dans une branche de travail séparée.
2. Vérifier le mapping des identifiants TLC vers les clés internes des dimensions : `location_key`, `payment_type_key`, `vendor_key` et `rate_code_key`.
3. Initialiser une base de test propre avec Docker Compose.
4. Vérifier que `fact_trip`, `ops.ingestion_log` et `ops.dq_metrics` sont réellement alimentées.
5. Ouvrir le dashboard et valider successivement Overview, Urban Toll et Data Quality avec des données réelles.
6. Exécuter [`exo3_sql_olap/outils/benchmarks.sql`](../exo3_sql_olap/outils/benchmarks.sql) et conserver les résultats significatifs pour la justification OLAP.
7. Ajouter la géométrie TLC officielle et implémenter la carte choroplèthe de la tâche 5.6.
8. Nettoyer la dernière ligne flake8 `E501` dans [`exo4_dashboard/app.py`](../exo4_dashboard/app.py).
9. Prendre les captures d’écran finales uniquement après validation avec des données réelles.
10. Mettre à jour le rapport et la description de la PR avec l’état final réellement vérifié.

## Commandes de reprise recommandées

Depuis la racine du dépôt :

```powershell
git switch exo3-olap-dashboard
git pull --ff-only origin exo3-olap-dashboard
Copy-Item .env.example .env
docker compose up -d postgres dashboard
docker compose ps
```

La base de données du dashboard est `nyc_dw`, le dashboard est accessible sur `http://localhost:8501`, et les secrets locaux ne doivent pas être commités.
