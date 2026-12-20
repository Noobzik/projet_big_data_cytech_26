# Exécution réelle des exercices 2 et 3 — septembre 2026

Validation réalisée le 10 novembre 2026 avec RustFS 1.0.5, PostgreSQL 16.15,
Spark 4.2.0, Scala 2.13.18 et Java 17. Les services RustFS et PostgreSQL sont ceux
de Docker Compose ; Spark est exécuté localement, avec quatre processeurs visibles
et une limite de tas JVM de 3 Go.

## Donnée utilisée

Le fichier provient de la [source officielle TLC](https://d37ci6vzurychx.cloudfront.net/trip-data/yellow_tripdata_2026-09.parquet) :

- taille : **67 374 896 octets** ;
- SHA-256 : `32d8d883e3fb9c0d681f4d47b205afe0fcb2a4830739673b4dd3bafbac9b0086` ;
- fichier local : `data/raw/nyc_raw/yellow_tripdata_2026-09.parquet`, ignoré par Git ;
- objet brut : `s3a://taxi-datalake/nyc_raw/yellow_tripdata_2026-09.parquet`.

Le compartiment RustFS était vide au démarrage de cette validation. Il a été créé,
puis le fichier a été transféré avec le code Scala existant (`runMain Main local
2026-09`, disponible dans le classpath de l'exercice 2). Une relecture HTTP de
l'objet brut a donné le même SHA-256 que le téléchargement officiel.

## Premier chargement

Le même programme `NettoyerTaxisJaunes 2026-09 --postgres` a exécuté les deux
branches à partir du DataFrame validé commun.

| Étape | Résultat |
|---|---:|
| Courses du Parquet brut | 3 876 044 |
| Courses du Parquet nettoyé et relu dans RustFS | 3 876 044 |
| Courses publiées dans `taxi.fait_course` | 3 876 044 |
| Références dimensionnelles manquantes | 0 |
| Erreurs de cohérence détectées par le contrôle SQL | 0 |
| Lignes restantes dans le staging après publication | 0 |

Les schémas et empreintes du Parquet publié sont contrôlés par la branche 1.
La [vérification Parquet → PostgreSQL](controle_postgres_2026-09.md) relit les
**26 colonnes métier de toutes les courses**, après application des transformations
prévues pour l'entrepôt. L'ordre et les types des colonnes sont harmonisés avant
le calcul des empreintes. L'effectif, la somme décimale des empreintes XXH64 et
les sommes des montants, distances et durées concordent.

Ce contrôle est agrégé et non cryptographique. Il complète les contraintes SQL
et les tests unitaires ; il n'assimile pas une simple égalité des effectifs à une
égalité de toutes les valeurs.

## Qualité et interprétation

Les **14 indicateurs de qualité** ont les mêmes effectifs dans le bilan RustFS
et dans les tableaux `indicateurs_qualite` de PostgreSQL. Par exemple :

- 1 190 413 courses ont un tarif absent, représenté par le membre technique 0 ;
- 96 707 courses portent le code TLC 99, conservé distinctement ;
- 14 688 courses ont un total négatif, conservé avec son signe ;
- 22 départs sont hors du mois du fichier et restent signalés dans l'historique.

Les dates réelles sont conservées et alimentent le calendrier. Le remplacement
d'un chargement utilise le mois de publication du fichier. Les décisions de
filtrage pour une analyse ou un entraînement restent à documenter dans les
exercices correspondants.

## Relance du mois complet

Une seconde exécution de `NettoyerTaxisJaunes 2026-09 --postgres`, suivie de
`VerifierTaxisPostgres 2026-09`, a terminé avec un code de sortie 0.

| Contrôle | Avant relance | Après relance |
|---|---|---|
| Lot publié | `99caa706-6565-4578-90ec-66a3f24d1cf8` | `938a5b7e-d30d-4e1e-a1d3-49d62395b40b` |
| Nombre de courses | 3 876 044 | 3 876 044 |
| Empreinte des 26 colonnes métier | `8919380979779425021116` | `8919380979779425021116` |
| Somme des montants totaux (USD) | 124 556 840,78 | 124 556 840,78 |
| Lignes restantes dans le staging | 0 | 0 |

Le lot a changé, ce qui atteste qu'un nouveau chargement a été publié. Le nombre
de courses, toutes les sommes de mesures contrôlées et l'empreinte agrégée sont
inchangés. La relance ne double donc pas les faits et conserve les courses
identiques qui existaient déjà dans la source. Les contrôles de cohérence et de
références manquantes restent à zéro.

Les cinq requêtes de `requetes.sql` ont également été exécutées avec succès sur
les faits réels : rapprochement, calendrier, arrondissements, paiement et qualité.

## Mesures et preuves

La collecte et le premier traitement des deux branches ont terminé en **328,62 s**.
La comparaison complète Parquet → PostgreSQL a terminé en **36,45 s**,
démarrage SBT compris. Ces mesures correspondent à cette machine et à cette
configuration ; elles ne constituent pas un benchmark de cluster distribué.

La relance complète suivie de sa comparaison a terminé en **332,75 s**.

SBT n'étant pas installé en ligne de commande dans cet environnement, les commandes
ont utilisé son lanceur 1.13.1 dans `/tmp/taxi-sbt-launch.jar`, avec les dépendances
dans `/tmp/taxi-sbt`. Le script temporaire `/tmp/taxi-sbt-run.sh` regroupe ces options.
Le guide donne les commandes équivalentes pour une installation habituelle de SBT.

Les résultats bruts sont conservés dans [`preuves_2026-09`](preuves_2026-09/) :

- `premier_chargement.log` et `.time` : collecte, deux branches et code de sortie 0 ;
- `controle_initial.txt` : contrôles SQL en lecture seule ;
- `comparaison_initiale.md` et `verification_initiale.log` : comparaison des données ;
- `indicateurs_qualite.json` : rapprochement des 14 indicateurs ;
- `lot_initial.txt` : identifiant du premier lot publié et son effectif.
- `relance.log`, `.time` et `.json` : seconde exécution et assertions avant/après ;
- `controle_apres_relance.txt` et `comparaison_apres_relance.md` : contrôles finaux ;
- `requetes_olap.txt` : sorties des cinq requêtes d'analyse sur les données réelles ;
- `manifest.json` : provenance du Parquet, version RustFS et empreintes du code utilisé.

Les préfixes `[error]` devant certains messages `INFO` ou `WARN` des journaux
proviennent de la capture du flux stderr de Spark par SBT. Le succès est attesté
par `[RUSTFS_OK]`, `[POSTGRES_OK]`, `[CONTROLE_POSTGRES_OK]`, les assertions du
vérificateur et les codes de sortie des commandes.

Les [commandes de reproduction et la justification du flocon](EXERCICES_2_3.md)
accompagnent ce bilan. Les scripts de contrôle et les requêtes OLAP restent
exécutables depuis `exo3_sql_olap`.
