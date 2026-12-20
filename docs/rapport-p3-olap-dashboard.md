# Exercices 3 et 4 — entrepôt et dashboard

*Partie rédigée par Rayane Kahlaoui (P3). Code : `exo3_sql_olap/` (schéma en flocon, référentiels, rôle en lecture seule, vérifications et benchmarks), `exo4_dashboard/` (dashboard Streamlit, carte des zones et formulaire de devis), `docker-compose.yml` (configuration du dashboard). PR : [#3](https://github.com/amasmoudi-tech/projet-big-data-groupe/pull/3), [#10](https://github.com/amasmoudi-tech/projet-big-data-groupe/pull/10), [#15](https://github.com/amasmoudi-tech/projet-big-data-groupe/pull/15), [#21](https://github.com/amasmoudi-tech/projet-big-data-groupe/pull/21).*

## Périmètre vérifié

La base de validation contient **3 252 954 courses**, du 1er au 31 janvier 2025. Les chiffres ci-dessous décrivent cette base, pas le backfill complet du groupe.

## Choix du schéma OLAP

La table de faits porte les mesures d'une course. Les clés de départ et d'arrivée référencent la même dimension de localisation. Chaque zone TLC référence un arrondissement et une catégorie de service : on conserve une seule définition de ces libellés, sans les répéter dans chaque course. Pour la carte, la jointure passe de la clé interne à l'identifiant TLC public.

Le [benchmark SQL](../exo3_sql_olap/outils/benchmarks.sql) compare le comptage des courses et le chiffre d'affaires mensuel par arrondissement de départ. Temps d'exécution PostgreSQL sur **un passage** dans la base de validation, hors construction des tables temporaires :

| Organisation | Temps |
|---|---:|
| Flocon de production | 1 452 ms |
| Étoile avec dimension de localisation aplatie | 2 399 ms |
| Copie aplatie des faits | 1 140 ms |

La copie aplatie est la plus rapide sur cette requête, mais doit être construite et maintenue. Nous retenons le flocon pour la cohérence du référentiel ; ce passage ne démontre pas qu'il est généralement plus rapide que l'étoile. La lecture d'un agrégat mensuel déjà calculé prend 0,021 ms pour une seule ligne, sans compter son rafraîchissement. Le filtre sur janvier englobe toute la base : les 478 ms avec l'index de date contre 445 ms sans cet index ne permettent pas de conclure sur un filtre sélectif.

## Validation du dashboard

| Vue | Observation sur janvier |
|---|---|
| [Vue générale](../reports/figures/overview.png) | 3 252 954 courses ; montant total de 88 096 229 $ (arrondi). |
| [Péage](../reports/figures/urban-toll.png) | 2 139 672 courses classées en zone ; la comparaison de périodes de durées différentes est descriptive, pas causale. |
| [Qualité](../reports/figures/data-quality.png) | Ingestion de janvier réussie ; 222 272 lignes rejetées. Une ligne peut enfreindre plusieurs règles. |
| [Carte](../reports/figures/taxi-zones.png) | 3 244 729 départs cartographiés + 8 225 sans géométrie = 3 252 954 faits. Aucun départ n'est perdu dans le total. |

Les 263 géométries proviennent des [limites officielles TLC](https://d37ci6vzurychx.cloudfront.net/misc/taxi_zones.zip), converties en WGS84 et simplifiées pour le navigateur. Les identifiants sans polygone ne sont pas affectés à un quartier arbitraire.

Le formulaire de devis appelle le service de l'exercice 5. Le test local du formulaire valide le corps de la requête et l'affichage du montant avec une réponse simulée. Le navigateur a également vérifié le cas où le service ne répond pas. Ces tests locaux ne constituent pas une prédiction réelle du modèle.

Une validation complémentaire a été rapportée par le relecteur de la [PR #15](https://github.com/amasmoudi-tech/projet-big-data-groupe/pull/15), qu'il a approuvée et fusionnée : sur trois mois de données, la carte et le formulaire fonctionnent avec l'API réelle. Le devis obtenu pour Midtown → JFK est de **80,40 $**. Ce résultat décrit la requête testée, pas un tarif garanti pour ce trajet. Cette validation ne change pas le périmètre des mesures et des benchmarks ci-dessus, limité à janvier 2025.

## Corrections issues de la revue et état de validation

Le relecteur a laissé trois remarques non bloquantes :

- **Vitesse moyenne sensible aux valeurs aberrantes.** L'indicateur utilise désormais la médiane calculée par PostgreSQL sur les courses en zone de congestion dont la durée est positive. Chaque période et le KPI global sont calculés directement sur leurs courses respectives, sans moyenner les médianes. La médiane de **9,3 mph** rapportée par le relecteur reste propre à son jeu de validation ; elle n'est ni codée en dur ni présentée comme une nouvelle mesure de janvier.
- **Accès à l'API depuis Linux.** Le mapping Compose `extra_hosts: ["host.docker.internal:host-gateway"]` est ajouté au service dashboard pour joindre l'API lorsqu'elle tourne sur la machine hôte, et `make api` lance l'API sur toutes les interfaces (`--host 0.0.0.0`), condition nécessaire pour que le conteneur l'atteigne sous Linux.
- **Test avec l'API réelle.** Le relecteur demandait de mentionner son test du formulaire avec le modèle servi par MLflow : il est décrit dans le paragraphe qui précède cette section.

Ces deux corrections ont été fusionnées dans `main` via la [PR #21](https://github.com/amasmoudi-tech/projet-big-data-groupe/pull/21). Le contrôle flake8 et la validation de la configuration Compose avec `.env.example` passent.

Après démarrage de Docker, une vérification SQL a été effectuée sur la base de janvier contenant **3 252 954 courses**. La médiane calculée sur les courses en zone de congestion dont la durée est positive vaut **9,3732 mph**, soit **9,4 mph** après arrondi à une décimale. Ce résultat valide le calcul global sur les données réelles ; il ne constitue pas une vérification de son affichage dans le navigateur ni des résultats par période.

Vérification de bout en bout après la PR #21, sur une base de trois mois (janvier à mars 2025, 10 387 210 courses), dashboard reconstruit depuis `main` : la page *Urban toll* affiche une vitesse médiane de **9,3 mph** en zone de congestion, et le conteneur du dashboard obtient un devis de l'API lancée sur la machine hôte, via `host.docker.internal` (macOS, Docker Desktop). Le mapping Linux est présent dans la configuration ; il n'a pas été testé sur une machine Linux. La capture `urban-toll.png` date d'avant ce correctif et montre encore l'ancien indicateur de vitesse moyenne.

**Suite du rapport :** [Exercice 5 — prédiction du prix et MLOps, contribution de Jawad](rapport-p4-ml-mlops.md).
