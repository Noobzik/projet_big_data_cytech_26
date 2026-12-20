# Projet Big Data

[![Docker](https://img.shields.io/badge/Docker-2496ED?style=for-the-badge&logo=docker&logoColor=white)](https://docs.docker.com/get-docker/)
[![Scala](https://camo.githubusercontent.com/4c5defcefcbd7655de2f634c451a4434ad29ba85095e96b268310373546eb33a/68747470733a2f2f696d672e736869656c64732e696f2f62616467652f7363616c612d2532334443333232462e7376673f7374796c653d666f722d7468652d6261646765266c6f676f3d7363616c61266c6f676f436f6c6f723d7768697465)](https://www.scala-lang.org/download/2.13.18.html)

[![Python](https://img.shields.io/badge/python-%3E3.10-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/downloads/release/python-3110/)
[![uv](https://img.shields.io/badge/uv-package%20manager-DE5FE9?style=flat-square&logo=uv&logoColor=white)](https://docs.astral.sh/uv/getting-started/installation/)
[![sbt](https://img.shields.io/badge/sbt-build%20tool-DC322F?style=flat-square&logo=scala&logoColor=white)](https://www.scala-sbt.org/download/)

## Sommaire
<img src="https://upload.wikimedia.org/wikipedia/commons/f/f8/CY_Tech.svg" align="right"
     alt="Logo CY Tech" width="170">

* [Présentation](#présentation) : Présentation du projet et de ses membres
* [Environnement](#environnement) : Installation des dépendances
* [Lancer le projet](#lancer-le-projet) : Instructions pour lancer le projet

## Présentation
Projet Big Data de l'année 2026-2027 de CY Tech réalisé par : 
- Bari-Joris BOICOS
- Baptiste LAMBERT
- Florianne PAN
- Jonathan NGO
- Junjie (Eric) SHAO

## Environnement

- Java 17
- Python 3.10
- Scala 2.13.17
- RustFS

**Besoin d'installer les prérequis ?** Voir le [guide d'installation](guides/INSTALL.md).

## Lancer le projet
Toutes les commandes ci-dessous s'exécutent depuis la **racine du projet**, sauf mention contraire.

Avant tout, veillez d'abord ajouter le .env :

```bash
cp .env.example .env
cp .env.example spark_data_integration/.env
cp .env.example spark_data_integration_exercice2/.env
```
puis lancer les conteneurs docker :

```bash
docker compose up -d
```

### Ouvrir RustFS
RustFS peut être accédé sur `http://localhost:9001` en s'authentifiant avec:  
**Account** : `rustfsadmin`  
**Key** : `rustfsadmin`


### Téléchargement des données - _Exercice 1_
Pour télécharger les fichiers parquet des N derniers mois disponibles (par défaut à 3) dans RustFS :

```bash
cd spark_data_integration
sbt "run --nb-months <N>"
cd ..
```
Par exemple, pour 2 mois : `sbt "run --nb-months 2"`

### Data Warehouse PostgreSQL (Modèle en flocon) - _Exercice 3_
L'intégration des données de l'Exercice 2 transforme les fichiers `.parquet` stockés sur RustFS (Exercice 1) pour les charger dans PostgreSQL. Il faut donc préparer la base **avant** l'Exercice 2 : création des tables (`creation.sql`) puis insertion des données de référence (`insertion.sql`).
#### 1. Démarrer PostgreSQL
Pour démarrer uniquement la base de données :

```bash
docker compose up -d postgres
```

Attendre que la base soit prête avant de lancer les scripts

_Linux_

```bash
until docker compose exec postgres pg_isready -U postgres -d nyc_taxi; do sleep 2; done
```

_Windows_

```bash
while (-not (docker compose exec postgres pg_isready -U postgres -d nyc_taxi)) { Start-Sleep -Seconds 2 }
```
#### 2. Créer les tables du modèle en flocon et leurs contraintes

_Linux_
```bash
docker compose exec -T postgres psql -U postgres -d nyc_taxi -v ON_ERROR_STOP=1 < spark_data_integration_exercice3/creation.sql
```

_Windows_
```bash
Get-Content spark_data_integration_exercice3\creation.sql | docker compose exec -T postgres psql -U postgres -d nyc_taxi -v ON_ERROR_STOP=1
```

#### 3. Insérer les données de référence (vendeurs, zones, dates, heures).

_Linux_
```bash
docker compose exec -T postgres psql -U postgres -d nyc_taxi -v ON_ERROR_STOP=1 < spark_data_integration_exercice3/insertion.sql
```

_Windows_
```bash
Get-Content spark_data_integration_exercice3\insertion.sql | docker compose exec -T postgres psql -U postgres -d nyc_taxi -v ON_ERROR_STOP=1
```

#### Informations de connexion 
- **Base** : `nyc_taxi`
- **Utilisateur** : `postgres`
- **Mot de passe** : `postgres`
- **URL JDBC** : `jdbc:postgresql://postgres:5432/nyc_taxi`


### Validation et intégration des données dans le DataWarehouse - _Exercice 2_

#### Traitement des données
Les conditions suivantes sont nécessaires avant d'exécuter le traitement des données :

- RustFS est en cours d'exécution
- PostgresSQL est en cours d'exécution
- Le pipeline complet du Data Warehouse a été exécuté (les scripts ``creation.sql`` et ``insertion.sql``)
- Les fichiers `.parquet` sont bien inclus dans RustFS
- <Optionel> une copie du ``.env`` est disponible dans le dossier ``spark_data_integration_exercice2`` (ou est fournit
  dans la commande, voir plus bas)

##### Quickstart

Pour lancer directement les deux branches de l'exercice 2 (seulement si non compilé en JAR):
```bash
cd spark_data_integration_exercice2
sbt "run --branch 3"
cd ..
```
> Pour l'explication de la commande complète, le mode JAR et les options détaillées (`--config`, `--env`, `--verbose`, `--branch`) : voir [spark_data_integration_exercice2/README.md](spark_data_integration_exercice2/README.md).


### Visualisation et exploration des données - _Exercice 4_

Permet d'explorer et de visualiser les courses de taxis jaunes via un tableau de bord interactif **Streamlit**.

#### Prérequis

- Le Data Warehouse **PostgreSQL** est démarré et alimenté (table de faits `fact_trip` et tables de dimensions `dim_location` et `dim_payment_type` issues des exercices 2 et 3).
- Le fichier `.env` est configuré à la racine du projet (`POSTGRES_USERNAME`, `POSTGRES_PASSWORD`, `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_DB`).

#### 1. Lancer le dashboard interactif (Streamlit)

```bash
uv run streamlit run dataviz_exercice4/app.py
```

Le tableau de bord est ensuite accessible sur `http://localhost:8501`.


### Implémentation d’un modèle de machine learning - _Exercice 5_

Les conditions suivantes sont nécessaires avant d'exécuter l'entraînement du modèle :

- RustFS est en cours d'exécution
- Les fichiers `.parquet` sont bien inclus dans RustFS avec l'exercice 1
- Les données dans RustFS ont été traitées avec l'exercice 2

Voir `config.yaml` pour les paramètres en détail. 

##### Quickstart

Cette commande permet de lancer en succession les 3 étapes, on peut aussi lancer les étapes séparément avec les autres commandes. 

```bash
uv run run-all
```

#### 1. Prétraitement des données

Ajout de features supplémentaires ainsi que suppression des features non prises en compte. 
Split et sauvegarde des données dans `data\model_input`. 

Depuis la racine du projet, exécuter: 

```bash
uv run run-data
```

#### 2. Entraînement des modèles

4 modèles: 
- prédire toujours la moyenne
- prédiction basée seulement sur la distance et l'heure, suivant la logique de standard metered fare
- régression linéaire
- forêt aléatoire

Depuis la racine du projet, exécuter: 

```bash
uv run run-model
```

#### 3. Visualisation avec Streamlit

Depuis la racine du projet, exécuter: 

```bash
uv run run-streamlit
```
