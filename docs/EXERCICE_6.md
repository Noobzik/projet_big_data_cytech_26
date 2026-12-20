# Exercice 6 — Orchestration avec Airflow

**Projet : NYC Yellow Taxi — CY Tech ING3**
**Validation : 3 décembre 2026 — mois de données : septembre 2026**

Cette section rassemble les choix techniques et les preuves de l'exercice optionnel
d'orchestration. Elle est destinée à être intégrée au rapport commun du projet.
Charles Delpech a réalisé le projet UV, le lancement d'Airflow et le DAG initial.
Samuel Zerrouk a complété la planification mensuelle, les reprises, l'alerte d'échec,
la supervision des métriques et cette documentation.

## Objectif et organisation du DAG

L'objectif est de planifier les jobs Spark et de superviser leurs résultats.
Le fichier [integration_taxis.py](../exo6_orchestration/dags/integration_taxis.py)
définit le DAG `integration_taxis_jaunes`. Les traitements de collecte, de nettoyage
et de chargement réutilisent les programmes Scala des exercices 1 et 2.

```mermaid
flowchart TD
    M["Déterminer le mois"] --> P["Vérifier PostgreSQL"]
    M --> R["Vérifier RustFS"]
    P --> C["Collecter vers RustFS"]
    R --> C
    C --> N["Nettoyer et charger"]
    N --> V["Contrôler PostgreSQL"]
    V --> B["Bilan des comptages"]
```

| Tâche | Rôle |
|---|---|
| `determiner_mois` | Choisir le mois manuel ou calculer le mois planifié ; le transmettre par XCom |
| `verifier_postgres` | Appeler `pg_isready` dans le conteneur PostgreSQL |
| `verifier_rustfs` | Vérifier la réponse HTTP de l'API RustFS |
| `collecter_vers_rustfs` | Exécuter l'exercice 1 en mode direct pour déposer le Parquet brut dans RustFS |
| `nettoyer_et_charger` | Exécuter `NettoyerTaxisJaunes` avec `--postgres` : Parquet nettoyé dans RustFS et chargement PostgreSQL |
| `controler_postgres` | Exécuter `VerifierTaxisPostgres` pour contrôler le chargement |
| `bilan` | Vérifier que le mois et le nombre de courses chargées et contrôlées concordent |

Les deux vérifications d'infrastructure peuvent se dérouler en parallèle.
La collecte attend leur réussite. En complément de cet ordre d'exécution,
`bilan` reçoit par XCom le mois choisi ainsi que les résultats du chargement et du contrôle.
Ces dépendances de données apparaissent aussi dans le graphe réel d'Airflow.

![Graphe du DAG : les sept tâches sont en succès](../Rapport/images/exo6-samuel-graph.png)

## Planification et choix du mois

Le calendrier est `schedule="@monthly"`, avec le fuseau `Europe/Paris`.
Le DAG est prévu le premier jour du mois à minuit. Il utilise un décalage
de deux mois pour tenir compte du délai de publication indiqué dans la passation du projet.
La présence du fichier reste vérifiée par le traitement de collecte.

| Type de lancement | Règle appliquée | Exemple |
|---|---|---|
| Manuel | Utiliser le paramètre `mois`, validé au format `AAAA-MM` | Lancement du 03/12/2026 avec `2026-09` : données de septembre |
| Planifié | Convertir `data_interval_end` en heure de Paris puis soustraire deux mois calendaires | Lancement prévu le 01/01/2027 : données de novembre 2026 |

Le calcul utilise la date planifiée, ce qui conserve le même mois lors d'une reprise.
Le paramètre manuel par défaut `2026-09` ne détermine pas le mois d'une exécution planifiée.

La date de départ a été fixée au **03/12/2026**, avec `catchup=False`, afin de réserver
la validation actuelle au mois de septembre. Avec le calendrier mensuel Airflow 3.4
par défaut, le premier passage automatique est prévu le **01/01/2027 pour 2026-11**.
**Au 03/12/2026, la configuration du calendrier est en place ; aucun passage mensuel
automatique n'a encore été observé.** Les captures ci-dessous concernent des lancements manuels.

`max_active_runs=1` empêche deux intégrations simultanées par ce DAG.
Le DAG est créé en pause, puis activé depuis l'interface.

## Reprises et alerte

Les paramètres communs des tâches sont :

```python
default_args={
    "execution_timeout": timedelta(minutes=30),
    "retries": 2,
    "retry_delay": timedelta(minutes=5),
    "on_failure_callback": alerter_echec,
}
```

Une tâche dispose donc de **trois essais au total**. Les deux reprises sont séparées
par une attente de cinq minutes. Le chargement mensuel de l'exercice 2 remplace
transactionnellement le mois traité ; une reprise réutilise ce mécanisme existant.

Après l'échec définitif, `alerter_echec` écrit un message au niveau `ERROR`
contenant le DAG, la tâche, l'identifiant d'exécution, le numéro d'essai et l'erreur.
L'alerte choisie est un message dans les journaux ; aucun envoi d'email n'est configuré.

## Métriques et conservation des erreurs

Les programmes Scala produisent notamment :

```text
[POSTGRES_OK] mois=2026-09 courses=3876044 ...
[CONTROLE_POSTGRES_OK] mois=2026-09 courses=3876044 ...
```

Ces lignes illustrent le format des marqueurs ; les identifiants de lot et chemins
complémentaires sont omis dans cet exemple.
Le script Bash utilise `set -euo pipefail`, conserve la sortie complète avec `tee`,
puis extrait le marqueur attendu avec `grep` pour en faire sa dernière ligne de sortie.
Ainsi, un échec de `sbt` reste un échec de tâche. L'absence du marqueur provoque également
un échec, au lieu de publier un résultat incomplet.

Le `output_processor` transforme cette ligne en dictionnaire Python :
un mois et un nombre de courses entier. Les deux `BashOperator` publient ce résultat
dans XCom. La tâche `bilan` vérifie le mois et l'égalité des effectifs, puis publie
`mois`, `courses_chargees`, `courses_controlees` et `ecart`.
La vérification métier du chargement est assurée par le programme `VerifierTaxisPostgres`.

## Validation réussie sur les données réelles

Exécution manuelle du **03/12/2026**, de **14:54:50 à 14:59:58**, heure de Paris.

```text
manual__2026-12-03T13:54:49.182868+00:00
```

Les **sept tâches ont réussi au premier essai**. La durée totale affichée est
de **5 min 8 s**.

| Mesure publiée par le bilan | Valeur observée |
|---|---:|
| Mois | 2026-09 |
| Courses chargées | 3 876 044 |
| Courses contrôlées | 3 876 044 |
| Écart | 0 |

![Grid : réussite des sept tâches et durée globale](../Rapport/images/exo6-samuel-grid.png)

![XCom du bilan : mois, comptages et écart](../Rapport/images/exo6-samuel-xcom.png)

### Durées observées

| Tâche | Durée affichée |
|---|---:|
| `determiner_mois` | 1,51 s |
| `verifier_postgres` | 859 ms |
| `verifier_rustfs` | 719 ms |
| `collecter_vers_rustfs` | 19,3 s |
| `nettoyer_et_charger` | 4 min 12 s |
| `controler_postgres` | 28,7 s |
| `bilan` | 919 ms |

Le nettoyage et le chargement constituent l'étape la plus longue de cette exécution.
La durée totale inclut aussi l'ordonnancement entre les tâches ; les deux vérifications
d'infrastructure peuvent se chevaucher.
Le Gantt ci-dessous apparaît à gauche et le tableau des durées exactes à droite.

![Gantt et durées des tâches du traitement réussi](../Rapport/images/exo6-samuel-gantt.png)

## Test réel de panne PostgreSQL

Après le traitement réussi, PostgreSQL a été arrêté avec `docker compose stop postgres`,
puis une **nouvelle exécution manuelle de septembre 2026** a été déclenchée.

```text
manual__2026-12-03T14:12:17.335851+00:00
```

L'exécution a commencé à **15:12:18** et s'est terminée à **15:22:27**, heure de Paris.
La durée affichée par Airflow est de **10 min 10 s**.

| Élément observé | Résultat |
|---|---|
| `determiner_mois` et `verifier_rustfs` | Succès |
| `verifier_postgres` | Échec après trois essais |
| Reprises | État « À réessayer », puis deux nouvelles tentatives espacées d'environ cinq minutes |
| Collecte, nettoyage/chargement, contrôle et bilan | « Échec en amont », aucun essai exécuté |
| Alerte | Message `[ECHEC_INTEGRATION]` dans le journal du troisième essai |
| Remise en service | PostgreSQL redémarré avec `up -d --wait postgres` ; état Docker `Healthy` |

Les traitements dépendant de PostgreSQL n'ont pas démarré pendant cette panne.
Le traitement réussi précédent reste une exécution distincte dans l'historique.

![État À réessayer après le premier échec](../Rapport/images/exo6-samuel-reprise.png)

![Échec final : troisième essai et tâches suivantes bloquées](../Rapport/images/exo6-samuel-echec.png)

### Message d'alerte vérifié

Le message suivant a été relevé à **15:22:24**, heure de Paris, dans
`task_id=verifier_postgres/attempt=3.log`, ligne 13 :

```text
[ECHEC_INTEGRATION] dag=integration_taxis_jaunes tache=verifier_postgres execution=manual__2026-12-03T14:12:17.335851+00:00 tentative=3 erreur=Bash command failed. The command returned a non-zero exit code 1.
```

L'[extrait JSON original](preuves_exo6_2026-12-03/alerte_postgres.jsonl) conserve
l'horodatage UTC `2026-12-03T14:22:24.280146Z` et le contexte de la tâche.
Il provient du journal réel transmis pendant la validation.

## Reproduire les deux validations

### Démarrer l'environnement

Prérequis : Docker Desktop actif, Java 17, sbt, UV, bucket `taxi-datalake` créé
dans RustFS et schéma PostgreSQL initialisé par les scripts du dépôt.
L'environnement observé utilise Python **3.13.18**, Airflow **3.4.0** et
`apache-airflow-providers-standard` **1.22.0**.

Depuis la racine du dépôt :

```bash
docker compose up -d --wait rustfs postgres
cd exo6_orchestration
uv sync
bash lancer_airflow.sh
```

Le [script de lancement](../exo6_orchestration/lancer_airflow.sh) place les fichiers
internes dans `~/airflow-taxis`, hors du dépôt, et utilise les DAG du dossier
`exo6_orchestration/dags/`. Le dépôt de travail doit être placé hors d'un dossier
synchronisé par iCloud.

Ouvrir [l'interface Airflow](http://localhost:8085).
Utilisateur : `admin` ; mot de passe affiché au démarrage et conservé localement
dans `~/airflow-taxis/simple_auth_manager_passwords.json.generated`.
Garder le terminal Airflow ouvert et Docker actif.

Dans le DAG `integration_taxis_jaunes`, choisir une exécution unique avec
`mois=2026-09` et activer le DAG si nécessaire. Vérifier la réussite des sept tâches,
puis consulter les XCom de `bilan` et les vues Grid, Graph et Gantt.

### Reproduire la panne

Après la fin d'une exécution, dans un autre terminal à la racine du dépôt :

```bash
docker compose stop postgres
```

Déclencher une nouvelle exécution manuelle avec `mois=2026-09`.
Laisser PostgreSQL arrêté jusqu'au troisième essai, soit environ dix minutes.
Observer l'échec final et les tâches en « Échec en amont », puis rétablir PostgreSQL :

```bash
docker compose up -d --wait postgres
```

Rechercher ensuite l'alerte dans les journaux :

```bash
if command -v rg >/dev/null 2>&1; then
  rg --follow -n -F '[ECHEC_INTEGRATION]' "$HOME/airflow-taxis/logs"
else
  grep -R -n -F '[ECHEC_INTEGRATION]' "$HOME/airflow-taxis/logs"
fi
```

## Portée de la validation

La validation réelle couvre l'intégration manuelle de septembre 2026, les métriques
publiées, les durées, les deux reprises, l'échec final et le message d'alerte.
Les données d'autres mois n'ont pas été ajoutées pour ce test.
La remise en service de PostgreSQL a été vérifiée par son état `Healthy` ;
aucune relance complète supplémentaire après la panne n'est présentée ici.

Le fonctionnement planifié dépend de la disponibilité de la machine, d'Airflow,
de Docker et du fichier mensuel NYC. Le lancement `standalone` et sa base locale
conviennent à la démonstration effectuée sur une seule machine.

Les six captures de ce document sont les captures réelles de la validation du
03/12/2026, converties au format PNG dans `Rapport/images/`.
