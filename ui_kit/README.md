# nyc-taxi-ui — design system partagé

Petit paquet Python (géré avec **uv**) utilisé par le tableau de bord (exercice 4) et par le service de prédiction (exercice 5), pour que les deux interfaces aient la même identité visuelle.

- `theme.py` : palette, feuille de style CSS et gabarit Plotly `nyc`.
- `components.py` : en-tête éditorial, bandeau d'indicateurs, cartes, constats, formatage des nombres à la française.
- `icons.py` : icônes SVG au trait (style Lucide, 24 × 24).
- `assets/logo.svg` : logotype affiché en haut de la barre latérale.

Il est déclaré comme dépendance locale dans les `pyproject.toml` des exercices 4 et 5 :

```toml
[tool.uv.sources]
nyc-taxi-ui = { path = "../ui_kit", editable = true }
```

Palette : jaune taxi `#FFC72C` (accent, utilisé avec parcimonie), noir anthracite `#171717`, blanc cassé `#F7F6F2` et gris neutres. Typographies : Space Grotesk (titres et chiffres) et Inter (texte).
