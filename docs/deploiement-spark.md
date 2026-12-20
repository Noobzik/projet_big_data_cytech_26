# Configuration et déploiement Spark

## Configuration commune

`.env` à la racine contient les valeurs de développement (pas de vrais secrets) :
versions, URL TLC, mois par défaut, noms de buckets, chemins, adresses, ports
internes et publiés, identifiants locaux et ressources Spark. Ne pas ajouter de
valeurs sensibles ; pour un déploiement réel, injecter les secrets hors de Git.
Les chemins hôte sont relatifs à la racine du dépôt. Modifier `.env`, puis
relancer `docker compose up -d` ; éviter de surcharger ces mêmes clés par le shell
lors d'un lancement Compose, afin que `env_file` et l'interpolation restent cohérents.

`config/Config.scala` est compilé par les deux modules sbt. Il lit le même fichier
et autorise les surcharges d'environnement en mode local (`S3_ENDPOINT`, `JDBC_URL`,
`SPARK_MASTER`, etc.). `PROJECT_CONFIG_FILE` permet de choisir un fichier externe.
Les valeurs du schéma SQL et les règles métier restent dans leurs modules : elles
ne sont pas des paramètres de déploiement. Les futurs exos Python peuvent lire
le même `.env` avec `python-dotenv` et utiliser les noms de buckets sans `s3a://`.
Les anciennes valeurs de `application.properties` et `spark-defaults.conf` ne
sont plus utilisées.

| Service | Depuis le PC (valeurs par défaut) | Depuis Docker |
|---|---|---|
| RustFS S3 | localhost:9000 | rustfs:9000 |
| RustFS console | localhost:9001 | rustfs:9001 |
| PostgreSQL | localhost:5432 | postgres:5432 |
| Spark Master | localhost:7077 | spark-master:7077 |
| Spark UI | localhost:8080 | spark-master:8080 |

## Exécution distribuée (Windows CMD, PowerShell ou terminal Unix)

Depuis la racine, créer `data/raw` si nécessaire et vérifier la configuration :

```sh
docker compose config
docker compose up -d
docker compose ps
```

Vérifier sur http://localhost:8080 que les deux workers sont ALIVE.
Créer `nyc-raw` dans http://localhost:9001 si nécessaire. Sur Linux, vérifier que
le compte du conteneur peut écrire dans le dossier hôte `data/raw`.
Le volume des données est conservé : ne pas lancer `docker compose down -v`.

### Exo 1

```sh
cd exo1_data_retrieval
sbt package
cd ..
docker compose exec spark-master bash /workspace/scripts/submit-spark.sh exo1 2024-01
```

Mode direct (écrase le même objet brut) :

```sh
docker compose exec spark-master bash /workspace/scripts/submit-spark.sh exo1 2024-01 --direct
```

Le driver télécharge le fichier et l'envoie à RustFS ; Spark distribue sa relecture
et son comptage. Attendu : `Spark Master : spark://spark-master:7077` et 2 964 624
courses. Vérifier également l'application et ses executors dans l'UI du master.
Les dépendances S3A sont résolues par Spark au premier lancement (accès Maven requis).

### Exo 2

Vérifier que PostgreSQL contient les tables de l'exo 3. Sur un volume déjà initialisé :

```sh
docker compose exec postgres psql -U postgres -d nyc_dw -v ON_ERROR_STOP=1 -f /docker-entrypoint-initdb.d/creation.sql
docker compose exec postgres psql -U postgres -d nyc_dw -v ON_ERROR_STOP=1 -f /docker-entrypoint-initdb.d/insertion.sql
cd exo2_data_ingestion
sbt test
sbt package
cd ..
docker compose exec spark-master bash /workspace/scripts/submit-spark.sh exo2 2024-01
```

Attendu : 34 tests réussis, 2 724 055 lignes conformes, 240 569 rejetées,
2 724 055 courses dans `nyc-clean` et `fait_course` pour janvier 2024.
Vérifier dans PostgreSQL :

```sh
docker compose exec postgres psql -U postgres -d nyc_dw -c "SELECT count(*) FROM fait_course WHERE date_id BETWEEN 20240101 AND 20240131;"
```

Le mode local (`cd exo1_data_retrieval` ou `cd exo2_data_ingestion`, puis
`sbt "run 2024-01"`) reste disponible, avec les ports publiés de `.env`.
Ne pas exécuter deux jobs d'ingestion pour le même mois simultanément.

## Validation

Les commandes ci-dessus constituent la recette à exécuter. Ne pas considérer
le mode distribué comme validé avant un essai réel du cluster et du pipeline.
