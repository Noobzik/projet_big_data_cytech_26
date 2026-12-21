# Exercice 1 : collecte vers RustFS

Le programme télécharge un ou plusieurs mois de yellow taxi depuis le site TLC et les écrit dans `s3a://datalake/nyc_raw/`. Le fichier n'est pas enregistré dans `data/raw` : on lit le flux HTTP et on l'écrit dans RustFS, puis Spark relit le parquet pour compter les lignes.

## Lancer

RustFS doit tourner, et le bucket `datalake` doit exister.

```bash
sbt "run 2025-01 2025-02 2026-10"
```

Sans argument, le programme prend `2025-01`.

Variables utiles : `RUSTFS_ENDPOINT`, `RUSTFS_ACCESS_KEY`, `RUSTFS_SECRET_KEY`.

## Tests

```bash
sbt test
```

Les tests vérifient le nom de fichier, l'URL source, le chemin cible, et le refus d'un mois mal formé. Ils n'ont pas besoin de RustFS.
