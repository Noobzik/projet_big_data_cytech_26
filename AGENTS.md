## Modes de travail

Deux modes. Le mode guidé est le mode par défaut. L'étudiant dit « fais le ticket #N » pour passer en mode complet, pour un ticket seulement.

**Guidé** : le but est que l'étudiant comprenne et garde la main.
- L'étudiant fait, l'agent conseille et guide quand on le lui demande.
- Issues petites : une étape vérifiable chacune.
- Code écrit une fonction à la fois. On explique en quelques lignes, on attend son accord, on passe à la suivante.

**Complet** (« fais le ticket #N ») : l'agent fait tout le ticket, de bout en bout.
- Lire le ticket, écrire le code, le lancer, vérifier, cocher les cases, commenter le ticket, ouvrir la PR.
- À la fin, il dit ce qui est fait, où, et ce que l'étudiant doit relire. La fusion de la PR reste à l'étudiant, sauf demande.
- Les règles du projet restent valables : « fait » veut dire lancé et vu qui marche. Préciser si la vérification repose sur les logs, une capture ou la confirmation d'un membre du groupe.

## Environnement

Projet noté : pipeline taxis jaunes NYC. Sujet : `Projet-BD.pdf`. Rendu le 2026-12-21 à 6h00.

Outils à avoir : Docker Desktop, Java 17 ou 21, sbt, Git, `uv` (Python seulement pour les exos 4 et 5). `gh` est facultatif : les issues et PR peuvent être gérées dans l'interface GitHub.

Windows : Docker Desktop a besoin de WSL 2. Dans un PowerShell administrateur : `wsl --install --no-distribution`, puis redémarrer et ouvrir Docker Desktop. Installer avec `winget install Docker.DockerDesktop` et `winget install sbt.sbt`. Utiliser CMD ou PowerShell pour sbt sous Windows.

### Configuration commune

`.env` à la racine est la source des paramètres de déploiement : versions, chemins, URL TLC, buckets, adresses, ports, ressources Spark et identifiants de développement. `docker-compose.yml`, les deux modules Scala (via `config/Config.scala` et leurs `build.sbt`) et `scripts/submit-spark.sh` s'appuient sur ces paramètres. Ne pas dupliquer ces valeurs dans le code des futurs exercices. Pour Python, lire explicitement le `.env` racine, par exemple avec `python-dotenv` et un chemin dérivé de `__file__` ; ne pas dépendre du répertoire courant. Ne jamais committer de véritables secrets. Les règles métier et le schéma SQL restent dans leurs modules.

Valeurs par défaut :

| Service | Depuis le PC | Depuis Docker |
|---|---|---|
| RustFS S3 | `localhost:9000` | `rustfs:9000` |
| RustFS console | `localhost:9001` | `rustfs:9001` |
| PostgreSQL | `localhost:5432` | `postgres:5432` |
| Spark Standalone | `localhost:7077` (port publié) | `spark-master:7077` |
| Spark UI | `localhost:8080` | `spark-master:8080` |

Le mode distribué soumet le driver depuis le conteneur `spark-master`, avec les executors sur les workers. Ne pas confondre l'adresse `localhost` du PC avec celle d'un conteneur. `sbt run` reste un mode de développement local.

### Démarrer et exécuter

Depuis la racine :

1. `docker compose config --quiet`, puis `docker compose up -d` et `docker compose ps`. Les cinq services sont RustFS, Postgres, Spark Master et deux workers. Vérifier les deux workers ALIVE dans `http://localhost:8080` (ports par défaut).
2. Créer le bucket `nyc-raw` dans la console RustFS avant le premier envoi si nécessaire. Les identifiants de développement sont dans `.env`. `nyc_raw` (nom du sujet) est refusé : HTTP 400 `InvalidBucketName`.
3. Vérifier PostgreSQL : `docker compose exec postgres psql -U postgres -d nyc_dw -c "SELECT 1"` (valeurs par défaut). Les scripts SQL sont joués au premier démarrage d'un volume neuf ; voir `docs/avancement.md` si la base existe déjà.
4. Compiler l'exo 1 : `cd exo1_data_retrieval`, `sbt clean package`, `cd ..`. Soumettre : `docker compose exec spark-master bash /workspace/scripts/submit-spark.sh exo1 2024-01`. Ajouter `--direct` pour Q3.
5. Compiler et tester l'exo 2 : `cd exo2_data_ingestion`, `sbt clean test package`, `cd ..`. Soumettre : `docker compose exec spark-master bash /workspace/scripts/submit-spark.sh exo2 2024-01`.

Les commandes ci-dessus utilisent les valeurs par défaut de `.env`. Pour changer le port PostgreSQL publié sur le PC, modifier `POSTGRES_HOST_PORT` dans `.env`, pas le code Scala ni le port interne. Après modification, relancer `docker compose up -d`. Les variables `POSTGRES_*` d'initialisation ne changent pas les comptes et la base d'un volume existant. Ne pas lancer `docker compose down -v` : cela efface les volumes RustFS et PostgreSQL.

Pour le dashboard et le ML, suivre les README des modules. Le modèle `models/model.joblib` est généré par `uv run python train.py --month 2024-01 --threads 4` depuis le module ML et n’est pas versionné.

Voir `docs/deploiement-spark.md` pour la recette complète, les surcharges et le mode local ; `docs/validation-tests.md` pour les résultats et leur niveau de preuve.

Option Airflow : depuis la racine, `docker compose -f docker-compose.yml -f docker-compose.airflow.yml up -d --build` ; interface locale sur 8083. Voir `exo6_orchestration/README.md` pour le contrôle du DAG, les droits Docker et la recette. Ne pas lancer simultanément les jobs manuels et orchestrés. Le socket Docker est réservé à cet environnement local de confiance.

### Où est quoi (chemins depuis la racine du repo)

| Dossier ou fichier | Contenu | État |
|---|---|---|
| `.env` | Configuration commune (développement) | intégré par #74 |
| `config/Config.scala` | Configuration et session Spark partagées | intégré par #74 |
| `docker-compose.yml` | RustFS, Postgres, Spark (master et 2 workers) | démarrage vérifié le 14/12 |
| `scripts/submit-spark.sh` | Soumission distribuée de l'exo 1 ou 2 | exécution confirmée le 14/12 |
| `spark-defaults.conf` | Ancien fichier de configuration ; ne pas y dupliquer les paramètres | non utilisé par la recette actuelle |
| `exo1_data_retrieval/` | Collecte TLC, écriture locale puis S3A ou mode direct, relecture Spark | validé sur poste Windows (confirmation du membre) |
| `exo2_data_ingestion/` | Job Spark à deux branches : `Contrat.scala`, `Main.scala`, `Entrepot.scala`, tests dans `MainSpec.scala` | intégré par #73 ; exécution distribuée confirmée le 14/12 |
| `docs/contrat-donnees.md` | Exo 2. Contrat de données : type, null, valeurs autorisées et règle de chaque colonne | fait |
| `exo3_sql_olap/` | `creation.sql` et `insertion.sql` : flocon, référentiels, dimensions et faits | intégré par #73 ; vérifications SQL confirmées le 14/12 |
| `docs/modele.md` | Exo 3. Grain, mesures, dimensions et niveaux, schéma, choix du flocon | fait |
| `exo4_dashboard/` | Dashboard Streamlit/Plotly, `queries.sql`, filtres et KPI ; projet `uv`. Lancer `uv run streamlit run app.py` depuis le module. | voir la recette de validation dans son README |
| `docs/dashboard/` | Captures réelles des quatre graphiques pour le rapport | voir README et #54 |
| `exo5_ml_prediction_service/` | Lecture RustFS, entraînement scikit-learn, prédiction CLI et Streamlit sur 8502 ; projet `uv` | validé sur le poste du groupe ; voir README ML |
| `exo6_orchestration/` | DAG Airflow, tâches Spark, contrôles et tests ; overlay `docker-compose.airflow.yml` | recette réelle à confirmer |
| `data/raw/` | Parquets téléchargés, ignorés par Git | créé par l'exo 1 classique |
| `docs/avancement.md` | État des tickets et commandes de reprise | à mettre à jour à chaque ticket |
| `docs/deploiement-spark.md` | Recette de déploiement | fait |
| `docs/validation-tests.md` | Résultats des validations et tests restant à prouver | mis à jour le 14/12 |
| `docs/agents/` | Règles pour les issues, les labels et le vocabulaire | fait |

Lancer les commandes `docker compose` depuis la racine du repo, et `sbt` depuis le dossier de l'exo.

Règles du projet :
- Scala 2.13 et Spark 4.2.0. Les `javaOptions` `--add-opens` des `build.sbt` sont nécessaires avec Java 17 et 21. Ne pas les retirer.
- Python : projet `uv` obligatoire. Notebooks : Marimo, pas Jupyter.
- `data/` est ignoré par git. Les parquets ne se commitent pas.
- Une issue = une branche = une PR vers `main`. Le travail se suit dans les issues GitHub (#14 à #18 par exo, #1 à #13 par étape, blocages visibles).
- Un `[x]` ou « fait » veut dire : lancé et vu qui marche, pas seulement écrit. Ne pas présenter un résultat attendu comme un log observé.
- Tout doit marcher sur n'importe quel poste du groupe : pas de chemin local propre à un utilisateur, pas de nouvel outil imposé sans justification. Chaque issue laisse commandes de test et suite à jour pour qu'un autre membre reprenne.
- Ne pas lancer simultanément deux ingestions du même mois. Le remplacement des faits du mois dans PostgreSQL n'est pas une transaction atomique de bout en bout.

## Agent skills

### Issue tracker

Les issues vivent dans GitHub Issues (CLI `gh` ou interface web). Elles s'écrivent courtes et à plat. Voir `docs/agents/issue-tracker.md`.

### Triage labels

Quatre labels neutres : `needs-triage`, `needs-info`, `ready`, `wontfix`. Voir `docs/agents/triage-labels.md`.

### Domain docs

Single-context : un `GLOSSARY.md` et `docs/adr/` à la racine. Voir `docs/agents/domain.md`.
