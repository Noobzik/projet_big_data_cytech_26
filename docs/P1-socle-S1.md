# Partie P1 : socle du projet et exo 1 (semaine 1)

Auteur : Personne 1 · Branche : `feat/s1-socle` · PR : [#1](https://github.com/amasmoudi-tech/projet-big-data-groupe/pull/1)

Ce document explique ce qui est en place, comment le lancer chez vous et ce que ça change pour chacun.

---

## 1. Ce qui est fait

| Tâche | Contenu |
|---|---|
| 0.1 | Dépôt du groupe `amasmoudi-tech/projet-big-data-groupe` (privé), créé à partir du dépôt du prof avec son historique (indispensable pour la PR finale) |
| 0.3 | Arborescence : `data/{raw,interim,processed,external}`, `notebooks/`, `docs/`, `references/`, `reports/figures/` |
| 0.4 | `.gitignore` : données, `.env`, `target/`, `.idea/`, `.venv/`, `mlruns/`, `*.parquet`… |
| 0.5 | Secrets dans `.env` (non versionné). Modèle : `.env.example`. Plus aucun identifiant en dur (retirés aussi de `spark-defaults.conf`) |
| 0.6 | PostgreSQL 16 ajouté au `docker-compose.yml` (volume, healthcheck, réseau `spark-net`) |
| 0.7 | Conteneur `rustfs-init` : crée le bucket `datalake` et les préfixes `nyc_raw/`, `nyc_clean/`, `quarantine/` au démarrage |
| 0.8 | Coquille du README corrigée : `fs.s3a.connection.ssl.enabled` (avec « enable », le paramètre est ignoré) |
| 1.1 | Exo 1 : téléchargement d'un mois dans `data/raw/` |
| 1.2 | Exo 1 : envoi du fichier local vers `s3a://datalake/nyc_raw/` |
| 1.3 | Exo 1 : téléchargement **direct** vers RustFS, sans passer par le disque (prévu en S2, déjà fait) |
| 1.5 | 7 tests ScalaTest (noms de fichiers, URL, chemins, arguments, config). Les cas d'erreur restent à compléter |

Testé de bout en bout : janvier et février 2025 sont dans RustFS (≈ 56 Mo chacun), et un mois non publié affiche un message clair.

---

## 2. Démarrer chez vous

Prérequis : Docker Desktop lancé (8 Go de RAM conseillés), Java 17, sbt.

```bash
git clone https://github.com/amasmoudi-tech/projet-big-data-groupe.git
cd projet-big-data-groupe
git switch feat/s1-socle          # tant que la PR #1 n'est pas fusionnée
cp .env.example .env              # puis remplacer les change_me_* par vos mots de passe
docker compose up -d
```

Vérifier :

```bash
docker compose ps --all           # postgres "healthy", rustfs-init "Exited (0)"
docker logs rustfs-init           # « Bucket datalake prêt : nyc_raw/, nyc_clean/, quarantine/ »
```

| Service | Adresse | Identifiants |
|---|---|---|
| Console RustFS | http://localhost:9001 | `S3_ACCESS_KEY` / `S3_SECRET_KEY` du `.env` |
| Spark master | http://localhost:8080 | — |
| PostgreSQL | `localhost:5432`, base `nyc_dw` | `POSTGRES_USER` / `POSTGRES_PASSWORD` du `.env` |

> **Objectif J0 (dimanche 22 novembre)** : `docker compose up -d` fonctionne chez les 4.

---

## 3. Conventions à respecter

### Variables d'environnement (`.env`)

```
S3_ENDPOINT=http://localhost:9000      # http://rustfs:9000 depuis les conteneurs
S3_ACCESS_KEY / S3_SECRET_KEY
S3_BUCKET=datalake
POSTGRES_HOST=localhost                # postgres depuis les conteneurs
POSTGRES_PORT=5432
POSTGRES_DB=nyc_dw
POSTGRES_USER / POSTGRES_PASSWORD
POSTGRES_READONLY_USER / POSTGRES_READONLY_PASSWORD   # rôle du dashboard
DATA_RAW_DIR=../data/raw
```

Lisez toujours la config depuis ces variables, jamais en dur. Pour les charger dans un terminal :

```bash
set -a; source .env; set +a
```

### Chemins dans le Data Lake

```
s3a://datalake/nyc_raw/yellow_tripdata_AAAA-MM.parquet     ← exo 1 (fait)
s3a://datalake/nyc_clean/year=AAAA/month=MM/               ← branche 1 (P2)
s3a://datalake/quarantine/year=AAAA/month=MM/              ← branche 1 (P2)
```

`nyc_raw` est un **préfixe** dans le bucket `datalake`, pas un bucket : S3 n'accepte pas « _ » dans les noms de bucket.

### Git

- Une branche par sujet : `feat/ex2-branche1`, `feat/ex4-page-peage`…
- Fusion dans `main` uniquement par PR relue par un autre membre (P1 ↔ P2 pour le Scala, P3 ↔ P4 pour le SQL et le Python).
- Le dépôt est privé : GitHub gratuit ne permet pas de verrouiller `main`, c'est donc une règle du groupe.
- `upstream` = dépôt du prof (pour la PR finale), `origin` = dépôt du groupe. **Ne jamais ouvrir de PR vers le dépôt du prof avant le rendu.**
- Si `gh` demande un dépôt par défaut : `gh repo set-default amasmoudi-tech/projet-big-data-groupe`.

---

## 4. Ce que ça change pour chacun

### P2 (contrat de données, branche 1)
- Les fichiers bruts sont lisibles dans `s3a://datalake/nyc_raw/` (janvier et février 2025 déjà présents).
- Le `build.sbt` de l'exo 2 a deux ajouts, voir la section 5 : `allowUnsafeScalaLibUpgrade` et `project/build.properties` (sbt 1.10.11).
- On partage le job de l'exo 2 : proposition de découpage pour éviter les conflits → `Main.scala` appelle `Validation` (toi) puis `WarehouseWriter` (moi).
- Merci de relire la PR #1.

### P3 (modèle OLAP, dashboard)
- Tes scripts vont dans `exo3_sql_olap/` : Postgres les exécute **au premier démarrage**, par ordre alphabétique (`creation.sql` puis `insertion.sql`).
- Après une modification : `docker compose down -v` puis `docker compose up -d` (⚠️ efface les données de la base).
- Les variables du rôle lecture seule du dashboard sont déjà dans `.env.example` ; la création du rôle est à faire en SQL.

### P4 (ML)
- Tu peux déjà lire les parquets bruts depuis RustFS (`S3_ENDPOINT`, `S3_ACCESS_KEY`, `S3_SECRET_KEY`), ou utiliser `data/raw/` en local.
- Le parquet propre (`nyc_clean/`) arrivera avec la branche 1 de P2.

---

## 5. Points d'attention

1. **Le build du prof ne compile pas tel quel.** Spark 4.2.0 tire `scala-library` 2.13.18 alors que `scalaVersion` est 2.13.17, et sbt refuse. J'ai gardé 2.13.17 avec `ThisBuild / allowUnsafeScalaLibUpgrade := true` (exo 1 et exo 2). Alternative plus propre : passer à 2.13.18. **À décider ensemble.**
2. **sbt est fixé en 1.10.11** (`project/build.properties`) : le sbt récent de Homebrew lance sinon sbt 2.x, que le projet ne supporte pas.
3. **IntelliJ** : option VM `--add-exports java.base/sun.nio.ch=ALL-UNNAMED` et case « Add dependencies with "provided" scope to classpath ». Avec `sbt run`, c'est déjà configuré dans `build.sbt`.
4. **Adresses** : `localhost` depuis votre machine, `rustfs` et `postgres` depuis les conteneurs du cluster.

---

## 6. Utiliser l'exo 1

Depuis `exo1_data_retrieval/`, avec le `.env` chargé :

```bash
set -a; source ../.env; set +a
sbt "run local 2025-01"    # télécharge dans data/raw
sbt "run upload 2025-01"   # envoie data/raw/... vers s3a://datalake/nyc_raw/
sbt "run direct 2025-03"   # télécharge directement vers RustFS
sbt test                   # tests
```

---

## 7. Suite de ma partie

| Semaine | Tâches |
|---|---|
| S2 (23–29 nov.) | 1.4 plage de mois `--from/--to` · 1.5 tests des erreurs · 1.6 `sbt assembly` + `spark-submit` sur le cluster · 4.1 driver JDBC Postgres |
| J1 (29 nov.) | Réunion P1, P2, P3 : figer le schéma du parquet propre et les tables SQL (ma branche 2 en dépend) |
| S3 (30 nov.–6 déc.) | 4.2 transformation vers le flocon · 4.3 écriture JDBC dans le même job que la branche 1 · 4.5 tests · 7.1 `Makefile` |
| S4–S5 | 7.4 test « machine propre » · 8.1 MLflow · 10.6 PR finale vers le prof · 10.8 zip Teams |

Une question ou un souci au démarrage : écrivez-moi avec la sortie de la commande qui bloque.
