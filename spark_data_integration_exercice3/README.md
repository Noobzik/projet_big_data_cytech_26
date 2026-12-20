# Exercice 3 : Data Warehouse en flocon

Deux scripts PostgreSQL :

- `creation.sql` crée les dimensions, la table de faits et les index ;
- `insertion.sql` remplit les données de référence.

Le centre du modèle est `fact_trip`, une ligne par course. Les zones pointent vers les arrondissements (`dim_zone` → `dim_borough`), d'où le flocon plutôt qu'une étoile.

Les 265 zones viennent de `references/taxi_zone_lookup.csv`. Les fournisseurs, tarifs et paiements viennent du dictionnaire TLC. Le calendrier `dim_date` couvre 2024 à 2027.

Les contraintes de `fact_trip` reprennent les règles de nettoyage : une ligne invalide est refusée par la base.

## Lancer

```bash
# depuis la racine, PostgreSQL doit tourner
./scripts/init_dwh.sh
```

`creation.sql` commence par des `DROP TABLE`. À ne relancer que si on veut reconstruire l'entrepôt de zéro. `insertion.sql` peut être relancé (`ON CONFLICT DO NOTHING`).
