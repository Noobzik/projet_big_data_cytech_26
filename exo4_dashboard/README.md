# exo4_dashboard

> Si utilisation de python, projet sous UV obligatoire. *(template rule: Python = uv project)*

Dashboard connected to the PostgreSQL Data Warehouse (`localhost:5432`, db `nyc_dwh`): Power BI / Tableau, or a Streamlit app here.

```bash
cd exo4_dashboard
uv sync                                   # creates .venv from pyproject.toml + uv.lock
uv run streamlit run app.py               # dashboard (app.py to create)
uv run marimo edit ../notebooks/1.0-<initials>-<description>.py   # EDA: Marimo, not Jupyter
```

Dashboard screenshots go in `../reports/figures/`.
