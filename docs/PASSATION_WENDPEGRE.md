# Passation — Wendpêgré KABORE — exercices 2 et 3

Mise à jour : 11 novembre 2026.
Branche : `anselme-wendpegre-kabore`.
Le travail, les preuves et cette passation ont été poussés dans le commit
`4f391cd`, puis intégrés dans `main` par la
[PR nº 6](https://github.com/Charx19/Projet-Data-Engineering-pour-l-intelligence-Artificielle/pull/6),
fusionnée le 11 novembre 2026 (heure de Paris), commit de fusion `2296647`.
La relecture du modèle en équipe reste à organiser.

## Travail réalisé

- Exercice 3 : modèle PostgreSQL en flocon, avec une table `taxi.fait_course`,
  des dimensions métier, géographiques et calendaires. Les tables, contraintes
  et référentiels sont dans [`creation.sql`](../exo3_sql_olap/creation.sql) et
  [`insertion.sql`](../exo3_sql_olap/insertion.sql).
- Exercice 2, branche 2 : transformations Scala/Spark et ingestion JDBC vers
  PostgreSQL, intégrées au même programme que la branche RustFS.
- Une relance remplace uniquement le mois de publication traité. Les faits sont
  publiés dans une transaction ; une erreur SQL restaure le chargement précédent.
- Vérificateur Parquet → PostgreSQL, tests et commandes de contrôle SQL fournis.

## Validation effectuée

Le fichier officiel de septembre 2026 a été traité : **3 876 044 courses** dans
le Parquet nettoyé et dans PostgreSQL. Les contrôles des 26 colonnes métier et les
effectifs des 14 indicateurs de qualité concordent. Une seconde exécution complète
a conservé l'effectif, les sommes des mesures et l'empreinte agrégée, sans doubler
les courses. Références manquantes, incohérences et staging restant : zéro.

Les 6 tests unitaires et le scénario d'intégration PostgreSQL ont réussi.
Les détails, durées et preuves sont dans le
[bilan d'exécution réelle](bilan_postgres_2026-09.md) et le dossier
[`preuves_2026-09`](preuves_2026-09/).

## Reprendre sur un autre poste

Prérequis : Java 17, SBT et Docker Compose. La configuration locale par défaut
est décrite dans [`.env.example`](../.env.example). Pour utiliser d'autres
paramètres, suivre le [guide de configuration](EXERCICES_2_3.md#lancement-local),
qui explique aussi comment exporter les variables pour SBT.

Depuis la racine du dépôt :

```bash
docker compose up -d --wait rustfs postgres
```

Au premier démarrage d'un volume PostgreSQL vide, les deux scripts SQL sont
appliqués automatiquement. Le guide explique comment les réappliquer sur un
volume déjà initialisé.

**Les données et volumes Docker de mon poste ne sont pas transmis par Git.**
Sur un poste neuf, créer le compartiment `taxi-datalake` dans la console RustFS
(`http://localhost:9001`), puis récupérer le fichier brut avec le code Scala de
l'exercice 1 réutilisé dans le module de l'exercice 2 :

```bash
cd exo2_data_ingestion
sbt "runMain Main local 2026-09"
```

Si le fichier brut est déjà présent, passer directement au traitement ci-dessous,
depuis `exo2_data_ingestion` :

```bash
sbt 'set Compile / run / javaOptions ++= Seq("-Xmx3g", "-XX:ActiveProcessorCount=4")' \
  "runMain NettoyerTaxisJaunes 2026-09 --postgres" \
  "runMain VerifierTaxisPostgres 2026-09"
```

Les journaux doivent contenir `[RUSTFS_OK]`, `[POSTGRES_OK]` et
`[CONTROLE_POSTGRES_OK]`. Le dernier contrôle génère un rapport dans `docs/`.
La justification du modèle et les tests reproductibles sont dans le
[guide des exercices 2–3](EXERCICES_2_3.md).

## Pour les exercices suivants

- Dashboard : se connecter à PostgreSQL, schéma `taxi`, table `fait_course` et
  dimensions associées. Les [requêtes OLAP](../exo3_sql_olap/requetes.sql)
  fournissent des exemples d'analyse.
- Machine learning : utiliser
  `s3a://taxi-datalake/nyc_clean/yellow_tripdata_2026-09.parquet`. Les valeurs
  absentes et anomalies signalées sont conservées ; définir les filtres adaptés
  à l'entraînement. Le membre technique de tarif 0 dans SQL est distinct du
  code TLC 99 ; les transformations sont documentées dans le guide.
- Pour les composants Python des exercices 4–5 : UV ; pour l'EDA : Marimo,
  conformément aux consignes du dépôt.
- Relire le modèle en équipe, partager les ajustements éventuels dans une nouvelle
  PR, puis terminer les exercices 4–5, le rapport final et les livrables de rendu.

Le [suivi du projet](SUIVI.md) récapitule les tâches restantes.
