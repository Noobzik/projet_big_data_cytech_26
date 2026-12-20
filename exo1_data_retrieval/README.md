# Ex 1 : collecte des données (Scala)

Ce programme télécharge les fichiers Parquet mensuels des taxis jaunes (site de la TLC) et les range dans le
Data Lake : le bucket `nyc-datalake` de RustFS, sous le préfixe `nyc_raw/`. Le bucket est créé s'il n'existe pas.
À la fin, Spark relit chaque fichier depuis RustFS (nombre de lignes et schéma).

| Mode | Étape du sujet (Projet p. 2) | Ce qui se passe |
|---|---|---|
| `--mode download` | 1 | téléchargement dans `data/raw/` (racine du dépôt) |
| `--mode local` | 1 et 2 | téléchargement dans `data/raw/`, puis envoi du fichier dans `nyc_raw/` |
| `--mode direct` (défaut) | 3 | le flux HTTP part directement dans RustFS, sans fichier sur le disque local |

Un fichier déjà présent avec la bonne taille n'est ni retéléchargé ni renvoyé (`--force` pour forcer).

```bash
cd exo1_data_retrieval            # avec Java 17 (README racine, Installation, étape 3)
sbt test                          # tests unitaires
sbt run                           # dernier mois publié, directement dans RustFS
sbt "run --mode local 2026-10"    # étapes 1 et 2 pour octobre 2026
sbt "run 2025-11:2026-10"         # une année complète (plage de mois, bornes incluses)
sbt "run --help"
```

Codes de sortie : 0 succès, 1 échec d'un transfert (par exemple un mois pas encore publié : HTTP 403), 2 erreur
d'usage. Configuration : variables d'environnement décrites dans `../.env.example`.
