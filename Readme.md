# kitchen-atelier

The backend behind the homelab's recipe and nutrition studio: versioned recipes in MongoDB, a French ingredient/macro catalog in PostgreSQL kept fresh by a scheduled job against ANSES's CIQUAL table, and the store products sold in France (brand and label), imported nightly from Open Food Facts' JSON exports. The kitchen agent (agent-runtime / agent-toolbox) reads the same data through its own scoped MCP tools, so it can reason about past meals and ingredients.

```text
                         ┌──────────────────────────────────────────────────────────┐
  homelab-ui kitchen ───►│  kitchen-atelier   /v1/recipes · /v1/ingredients · /v1/products
  page (REST)            │                                                          │
                         │  recipes/versions ──► MongoDB `kitchen`                   │
                         │  ingredients, products ► PostgreSQL `homelab`.`kitchen` schema
                         │  refresh-ingredients ► ANSES CIQUAL (any file)           │
                         │  refresh-products ───► Open Food Facts JSON exports      │
                         └──────────────────────────────────────────────────────────┘
```

## Run it

Requirements: Python 3.14 and [uv](https://docs.astral.sh/uv/).

```bash
uv sync --group dev
cp .env.example .env      # fill in the Postgres/Mongo connections and the CIQUAL dataset URL
make run
```

| | Endpoint |
|---|---|
| Recipes | `GET/POST /v1/recipes`, `GET /v1/recipes/{id}/versions`, `GET/POST /v1/recipes/{id}/versions/{n}` |
| Ingredients | `GET /v1/ingredients?q=...&limit=...&offset=...&source=...` pages through the picked sources: `source` repeats and takes `ciqual`, `custom` or `openfoodfacts` (default: `ciqual` and `custom`); store products follow the catalog, most scanned first, and a query reaches them from three letters; `GET /v1/ingredients/{ciqual_code}`, `POST /v1/ingredients` |
| Store products | `GET /v1/products?q=heinz mayonnaise` (every word, in brand or name, most scanned first); `GET /v1/ingredients/off:{barcode}` reads one |
| Health | `GET /actuator/health` (also `/health/liveness`, `/health/readiness`) |
| Version | `GET /actuator/info` |

Refresh the ingredient catalog by hand with `make refresh_ingredients`; in the homelab it runs as a weekly CronJob (CIQUAL's dataset changes rarely). It reads Ciqual 2025 (3,484 foods) from Zenodo; `CIQUAL_DATASET_URL` names either one spreadsheet file, or the XML edition with `{table}` in place of each file's name (`const`, `alim`, `alim_grp`, `compo`). If that fails, the refresh falls back to the Ciqual 2020 spreadsheet (`CIQUAL_FALLBACK_DATASET_URL`). Each food records its edition, e.g. "Ciqual 2025", taken from the year in the address.

Refresh the store products with `make refresh_products`; in the homelab it runs as a nightly CronJob. The first run, a run after a gap of more than two weeks, or `make refresh_products FULL=1`, reads the full export (more than 13 GB, streamed, about an hour); every other run reads only the daily change files since the latest product (about 20 MB a day). A run logs its progress every 100,000 products saved; the homelab's CronJob allows it four hours. It keeps the products sold in `OPEN_FOOD_FACTS_COUNTRY` (default `france`) from the exports at `OPEN_FOOD_FACTS_EXPORT_URL` (default `https://static.openfoodfacts.org/data`). Searches never call Open Food Facts. The table, `kitchen.products`, comes from homelab-infra's migration `011_create_kitchen_products.sql`.

Each ingredient in an answer carries its usual weights, `grams_per_piece` and `density` (g/ml), which a recipe line copies so its spoons, pieces and volumes are weighed for that ingredient.

Store products contain data from [Open Food Facts](https://world.openfoodfacts.org), available under the [Open Database License](https://opendatacommons.org/licenses/odbl/1-0/); the Kitchen pages credit it where the products appear.

## Design

- **Versioning.** Saving a recipe never edits a version in place: a save that changes anything appends the next version as an immutable snapshot (title, ingredients, steps, macros — everything), and a save that changes nothing stores nothing and answers with the latest version (HTTP 200 instead of 201). A recipe needs a title and at least one ingredient; its method can stay empty. Selecting an older version just renders that snapshot; editing resumes from a draft of the latest one. `SaveRecipeVersion` refuses a save whose `based_on_version` is no longer the recipe's latest (`StaleVersion`, HTTP 409) rather than silently overwriting history.
- **Units.** European only: g, kg, ml, cl, L, càs (tablespoon, 15 ml), càc (teaspoon, 5 ml), pincée (pinch, 0.5 g), pièce (piece). A line weighs its spoons and volumes by its own `density` and a piece by its own `grams_per_piece`; without them a millilitre weighs a gram and a piece 50 g. Usual weights for common foods (a garlic clove 5 g, an onion 110 g, a càs of flour about 9 g) are in `domain/ingredient/portion.py`; a store product's serving counts as one piece.
- **Store products.** The same workflow as the CIQUAL catalog: a job downloads the bulk data and the API reads it from Postgres. `adapter/outbound/openfoodfacts/export_source.py` streams Open Food Facts' gzipped JSON lines (the full export, or the daily files listed in `delta/index.txt`), skipping unparsed the lines that do not mention the country; `product_mapper.py` reads each product's nutrition per 100 g, from `nutrition.aggregated_set` or the older `nutriments`. A product is kept when it is sold in the country, named, not withdrawn, with energy, fat, carbohydrates and protein, and a label whose energy agrees with them and that Open Food Facts does not flag; a daily file's other products are removed if present. `RefreshProductCatalog` saves 500 at a time; after a full import it removes what the export no longer lists. Searches match every word against brand and name through a trigram index, the most scanned products first. A recipe line keeps a product's macros like any other ingredient's.
- **Ingredients.** There is no live CIQUAL API — ANSES publishes the table as a bulk file, in whatever format it happens to be in at the time (XLS, XLSX, CSV, Parquet have all been seen across its official and mirror sources). `adapter/outbound/ingestion/http_ingredient_source.py` downloads it and detects its format from the URL, the response's content type or its magic bytes, then hands it to `pycraftcore`'s `file_handler` to get plain rows regardless of the underlying format; `ciqual_row_mapper.py` maps those rows to the domain model by column name, so the two concerns — "what file is this" and "what does a CIQUAL row mean" — never depend on each other. The XML edition is joined back into the same rows by `ciqual_xml.py` (the values file, about 70 MB, is read as a stream), so the mapper reads it unchanged. `RefreshIngredientCatalog` diffs the result against what's stored so an unchanged weekly run is a no-op. A recipe's ingredient lines carry their own macros (denormalized at save time), so a later catalog refresh never changes an already-saved recipe's nutrition numbers.
- **Postgres schema placement.** The ingredient catalog lives in a `kitchen` schema inside the shared `homelab` database, not a database of its own — the homelab's shared `postgres-mcp` only ever connects to `homelab`, so this is what makes the catalog reachable by the kitchen agent's MCP tools.

## Working on it

Hexagonal layout, same shape as `agent-runtime` / `agent-toolbox`: `domain` has no framework dependencies at all (enforced by the import-linter contracts in `.importlinter`, at the project's root, run by `make imports`, `make check`, pre-commit and CI), `application` holds the ports and use cases, `adapter` holds everything that talks to Postgres, MongoDB and the CIQUAL and Open Food Facts ingestion pipelines, and `bootstrap` wires it all into a FastAPI app via `pycraftcore`'s configuration/DI conventions.

```bash
make check   # lint + import contracts + typecheck + test
make imports # the import-linter contracts in .importlinter
```
