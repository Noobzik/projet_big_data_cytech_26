# Exercices 3 et 4 — entrepôt et dashboard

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

Le formulaire de devis appelle le service de l'exercice 5. Le test du formulaire valide le corps de la requête et l'affichage du montant avec une réponse simulée. Le navigateur a également vérifié le cas où le service ne répond pas. Aucun de ces tests ne constitue une prédiction réelle du modèle.

**Suite du rapport :** [Exercice 5 — prédiction du prix et MLOps, contribution de Jawad](rapport-p4-ml-mlops.md).
