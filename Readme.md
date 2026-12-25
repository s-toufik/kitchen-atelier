# kitchen-atelier

The backend of the homelab's recipe and nutrition studio. It keeps versioned recipes, a French ingredient catalog with its macros (ANSES CIQUAL) and the store products sold in France (Open Food Facts), all in PostgreSQL. homelab-ui's Kitchen pages call its REST API, and the kitchen agent reads the same tables through the toolbox's `kitchen` tools.

- [Using kitchen-atelier](#using-kitchen-atelier): run it, call it, configure it, what to expect.
- [Working on kitchen-atelier](#working-on-kitchen-atelier): how it is built, where things live, how to extend, test and release it.

## Using kitchen-atelier

### What it does

```text
 homelab-ui Kitchen pages                                 kitchen agent
        │ GET/POST /api/kitchen/v1/…                            │ kitchen_query, recipes_table …
        │ Bearer token, realm role app:kitchen                  ▼
        ▼                                                agent-toolbox ──► postgres-mcp
 ┌──────────────────────────────────────────────┐                       (read-only role mcp)
 │ kitchen-atelier                              │                              │
 │   /v1/recipes      versioned recipes         │                              │
 │   /v1/ingredients  CIQUAL + your own + store │                              │
 │   /v1/products     store products            │                              │
 └──────────────┬───────────────────────────────┘                              │
                ▼                                                              ▼
        PostgreSQL database kitchen_atelier, schema kitchen ◄──────────────────┘
                ▲                         ▲
  refresh-ingredients (weekly)    refresh-products (nightly)
  ANSES CIQUAL table               Open Food Facts JSON exports
```

### Run it

Requirements: Python 3.14, [uv](https://docs.astral.sh/uv/) and a PostgreSQL you can create a database in.

1. Install:

   ```bash
   make install_dev
   ```

2. Configure: copy `.env.example` to `.env` and fill in the database and Keycloak values.
3. Create the schema:

   ```bash
   DATABASE_URL=postgresql://<user>:<password>@localhost:5432/kitchen_atelier uv run pycraftcore-migrate migrations
   ```

4. Start the API on port 8002:

   ```bash
   make run
   ```

5. Fill the catalogs once:

   ```bash
   make refresh_ingredients
   make refresh_products FULL=1
   ```

In the homelab the app chart runs the migrations before each version starts, and two CronJobs refresh the catalogs.

### Call it

Every `/v1` route needs a Keycloak access token for the audience `homelab-api` with the realm role `app:kitchen`. In the homelab the routes sit under `https://homelab.<tailnet>/api/kitchen`.

| Route | Does |
|---|---|
| `GET /v1/recipes` | lists the recipes, oldest first |
| `POST /v1/recipes` | creates a recipe with its first version |
| `GET /v1/recipes/{id}/versions` | lists a recipe's versions |
| `POST /v1/recipes/{id}/versions` | saves the next version; `409` when `based_on_version` is no longer the latest |
| `GET /v1/recipes/{id}/versions/{n}` | reads one version |
| `DELETE /v1/recipes/{id}` | deletes a recipe and its versions |
| `GET /v1/ingredients?q=…&limit=…&offset=…&source=…` | pages through the catalog; `source` repeats and takes `ciqual`, `custom` or `openfoodfacts` (default `ciqual` and `custom`); store products come after the catalog, most scanned first, from three letters |
| `GET /v1/ingredients/{ciqual_code}` | reads one ingredient; `off:{barcode}` reads a store product |
| `POST /v1/ingredients` | adds your own ingredient |
| `GET /v1/products?q=heinz mayonnaise` | finds store products: every word, in brand or name, most scanned first |
| `GET /actuator/health` | health, with `/health/liveness` and `/health/readiness` |
| `GET /actuator/info` | name and version |

Each ingredient in an answer carries its usual weights, `grams_per_piece` and `density` (g/ml). A recipe line copies them, so its spoons, pieces and volumes are weighed for that ingredient.

### Configure

| Setting | Where | Means |
|---|---|---|
| `APP_ENV` | `.env` | the folder of `config/` to read: `debug` locally, `deploy` in the homelab, where the image copies `config/debug` to `config/deploy`, so both read the same files and differ only by environment |
| `APP_ROOT_PATH` | `.env` | the path prefix in front of the app, `/api/kitchen` in the homelab |
| `OIDC_ISSUER`, `OIDC_JWKS_URL`, `OIDC_AUDIENCE`, `APP_REQUIRED_ROLE` | `.env` | who signs the tokens, the audience they must carry and the realm role a caller needs |
| `DATABASE_*`, `DATABASE_URL` | `.env` | the PostgreSQL connection; the homelab gives them from the Secret `kitchen-atelier-postgres` |
| `CIQUAL_DATASET_URL`, `CIQUAL_FALLBACK_DATASET_URL` | `.env`, `devops/helm/values.yml` | the CIQUAL table to read, and the one to read when it fails |
| `OPEN_FOOD_FACTS_EXPORT_URL`, `OPEN_FOOD_FACTS_COUNTRY` | `.env`, `devops/helm/values.yml` | where the exports are and which country's products to keep (default `france`) |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | `.env` | where traces go; empty sends none |
| CronJob schedules | `devops/helm/values.yml` `cronJobs` | ingredients every Monday at 04:00, products every day at 05:30 with four hours allowed |

### What to expect

- **Ingredients.** `make refresh_ingredients` reads Ciqual 2025 from Zenodo. `CIQUAL_DATASET_URL` names one spreadsheet, or the XML edition with `{table}` in place of each file's name (`const`, `alim`, `alim_grp`, `compo`). When it fails, the refresh reads the Ciqual 2020 spreadsheet instead. Each food records its edition, such as "Ciqual 2025". An unchanged table changes nothing.
- **Store products.** The first run, a run after a gap of more than two weeks and `make refresh_products FULL=1` read the full export: more than 13 GB, streamed, about an hour. Every other run reads only the daily change files since the newest product, about 20 MB a day. A run logs its progress every 100,000 products. Searches never call Open Food Facts.
- **Recipes.** A save that changes anything appends a new version. A save that changes nothing stores nothing and answers `200` with the latest version.

Store products contain data from [Open Food Facts](https://world.openfoodfacts.org), available under the [Open Database License](https://opendatacommons.org/licenses/odbl/1-0/). The Kitchen pages credit it where the products appear.

## Working on kitchen-atelier

### How it is built

```text
 bootstrap ── FastAPI app, routers, jobs, DI container, configuration
     │
     ▼
 application ── use cases (SaveRecipeVersion, RefreshIngredientCatalog, RefreshProductCatalog …)
     │            ports (repositories, ingredient source, product source)
     ▼
 domain ── recipe (versions, lines, units), ingredient (macros, portions)
     ▲
 adapter/outbound ── sql (recipes, ingredients, products) · ingestion (CIQUAL) · openfoodfacts (exports)
```

`domain` has no framework dependency. The import-linter contracts in `.importlinter` enforce the direction, and `make imports`, `make check`, pre-commit and CI run them.

### Layout

```text
src/kitchen_atelier/
  domain/recipe/                   recipes, versions, lines, units
  domain/ingredient/               ingredients, macros, portion.py (usual weights)
  application/port/                the repository and source ports
  application/use_case/            one use case per operation
  adapter/outbound/sql/            the PostgreSQL repositories
  adapter/outbound/ingestion/      CIQUAL download, format detection, row mapping, XML join
  adapter/outbound/openfoodfacts/  export streaming and product mapping
src/bootstrap/
  application/fastapi/             the app and its routers
  application/jobs/                refresh_ingredients, refresh_products
  configuration/ di/ container/ constant/
config/                            root.yml and one folder per APP_ENV
migrations/                        SQL files, run in order by pycraftcore-migrate
devops/docker/Dockerfile           the image
devops/helm/values.yml             the app's values for the app chart: port, env, migrations, CronJobs
tests/                             mirrors src/, plus architecture tests
```

### Design

- **Versioning.** A version is an immutable snapshot of everything: title, ingredients, steps, macros. A recipe needs a title and at least one ingredient; its method can stay empty. Opening an older version shows that snapshot; editing starts from a draft of the latest. `SaveRecipeVersion` refuses a save whose `based_on_version` is no longer the latest (`StaleVersion`, `409`) rather than overwrite history.
- **Units.** European only: g, kg, ml, cl, L, càs (15 ml), càc (5 ml), pincée (0.5 g), pièce. A line weighs volumes by its `density` and pieces by its `grams_per_piece`; without them a millilitre weighs a gram and a piece 50 g. The usual weights of common foods are in `domain/ingredient/portion.py`. A store product's serving counts as one piece.
- **Saved macros.** A recipe line keeps the macros it was saved with, so a later catalog refresh never changes a saved recipe.
- **Ingredients.** ANSES publishes CIQUAL only as a bulk file, in changing formats (XLS, XLSX, CSV, Parquet, XML). `http_ingredient_source.py` downloads it and detects its format from the address, the content type or the magic bytes, and pycraftcore's `file_handler` turns it into rows. `ciqual_row_mapper.py` maps rows to the domain by column name, and `ciqual_xml.py` joins the XML edition back into the same rows, reading its 70 MB values file as a stream. `RefreshIngredientCatalog` compares the result with what is stored.
- **Store products.** `export_source.py` streams the gzipped JSON lines of the full export, or of the daily files listed in `delta/index.txt`, and skips without parsing the lines that do not mention the country. `product_mapper.py` reads the nutrition per 100 g. A product is kept when it is sold in the country, named, not withdrawn, has energy, fat, carbohydrates and protein, and a label whose energy agrees with them. `RefreshProductCatalog` saves 500 at a time and, after a full import, removes what the export no longer lists. Searches match every word through a trigram index.
- **One schema for the agent.** The tables live in the schema `kitchen` of the database `kitchen_atelier`. homelab-infra gives the read-only role `mcp` access to that database, and the toolbox's `kitchen` tools describe these tables to the agent.

### Extend it

**Add a route**

1. Add the use case in `application/use_case/` and any port it needs in `application/port/outbound/`.
2. Implement the port in `adapter/outbound/` and wire it in `src/bootstrap/di/`.
3. Add the route to its router in `src/bootstrap/application/fastapi/router/`.
4. Add tests that mirror each new module.

**Change the schema**

1. Add the next file in `migrations/`, such as `002_<what>.sql`. Never edit a file that has run.
2. Run it locally with `pycraftcore-migrate`, as in [Run it](#run-it).
3. If the agent should know the new columns, update the `kitchen` tools in agent-toolbox's `config/*/operation/scope.yml`.

### Test

```bash
make check
```

```bash
make lint && make imports && make typecheck && make test
```

### Release

1. Bump `version` in `pyproject.toml`, then `uv lock`.
2. Merge develop into main, then tag main:

   ```bash
   git fetch origin && git tag vX.Y.Z origin/main && git push origin vX.Y.Z
   ```

3. CI builds, scans and signs the image and the chart on GHCR, then starts homelab-infra's promote workflow, which deploys the version.

A `vX.Y.Z-snapshot.N` tag on develop publishes a snapshot without deploying it.
