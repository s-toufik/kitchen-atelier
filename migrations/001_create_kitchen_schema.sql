-- migrate:up
CREATE EXTENSION IF NOT EXISTS pg_trgm;

CREATE SCHEMA kitchen;

CREATE TABLE kitchen.ingredients (
    ciqual_code       text        PRIMARY KEY,
    name_fr           text        NOT NULL CHECK (length(name_fr) BETWEEN 1 AND 300),
    name_search       text        NOT NULL,
    scientific_name   text,
    group_code        text        NOT NULL DEFAULT '',
    subgroup_code     text        NOT NULL DEFAULT '',
    sub_subgroup_code text        NOT NULL DEFAULT '',
    group_name        text        NOT NULL DEFAULT '',
    subgroup_name     text        NOT NULL DEFAULT '',
    sub_subgroup_name text        NOT NULL DEFAULT '',
    kcal_per_100g     numeric     CHECK (kcal_per_100g IS NULL OR kcal_per_100g >= 0),
    protein_per_100g  numeric     CHECK (protein_per_100g IS NULL OR protein_per_100g >= 0),
    carb_per_100g     numeric     CHECK (carb_per_100g IS NULL OR carb_per_100g >= 0),
    fat_per_100g      numeric     CHECK (fat_per_100g IS NULL OR fat_per_100g >= 0),
    source            text        NOT NULL DEFAULT 'ciqual',
    source_version    text        NOT NULL DEFAULT '',
    updated_at        timestamptz NOT NULL DEFAULT now(),
    nutrition         jsonb       NOT NULL DEFAULT '{}'::jsonb
);

CREATE INDEX ingredients_name_search_idx ON kitchen.ingredients (name_search);

CREATE TABLE kitchen.products (
    code             text        PRIMARY KEY,
    name             text        NOT NULL CHECK (length(name) BETWEEN 1 AND 300),
    brand            text,
    search_text      text        NOT NULL,
    quantity         text,
    serving_grams    numeric     CHECK (serving_grams IS NULL OR serving_grams > 0),
    kcal_per_100g    numeric     NOT NULL CHECK (kcal_per_100g >= 0),
    protein_per_100g numeric     NOT NULL CHECK (protein_per_100g >= 0),
    carb_per_100g    numeric     NOT NULL CHECK (carb_per_100g >= 0),
    fat_per_100g     numeric     NOT NULL CHECK (fat_per_100g >= 0),
    nutrition        jsonb       NOT NULL DEFAULT '{}'::jsonb,
    popularity       integer     NOT NULL DEFAULT 0,
    modified_at      timestamptz NOT NULL,
    imported_at      timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX products_search_text_trgm_idx ON kitchen.products USING gin (search_text gin_trgm_ops);
CREATE INDEX products_modified_at_idx ON kitchen.products (modified_at);
CREATE INDEX products_imported_at_idx ON kitchen.products (imported_at);
CREATE INDEX products_popularity_name_idx ON kitchen.products (popularity DESC, name);

CREATE TABLE kitchen.recipes (
    id                     text        PRIMARY KEY CHECK (length(trim(id)) > 0),
    title                  text        NOT NULL,
    course                 text        NOT NULL,
    current_version_number integer     NOT NULL CHECK (current_version_number >= 1),
    created_at             timestamptz NOT NULL,
    updated_at             timestamptz NOT NULL
);

CREATE INDEX recipes_created_at_idx ON kitchen.recipes (created_at, id);

CREATE TABLE kitchen.recipe_versions (
    recipe_id         text        NOT NULL REFERENCES kitchen.recipes (id) ON DELETE CASCADE,
    version_number    integer     NOT NULL CHECK (version_number >= 1),
    saved_at          timestamptz NOT NULL,
    title             text        NOT NULL,
    subtitle          text        NOT NULL DEFAULT '',
    course            text        NOT NULL,
    portions          integer     NOT NULL CHECK (portions >= 1),
    prep_time_minutes integer     NOT NULL CHECK (prep_time_minutes >= 0),
    cook_time_minutes integer     NOT NULL CHECK (cook_time_minutes >= 0),
    ingredients       jsonb       NOT NULL DEFAULT '[]'::jsonb,
    steps             jsonb       NOT NULL DEFAULT '[]'::jsonb,
    sensory           jsonb       NOT NULL DEFAULT '{}'::jsonb,
    notes             text        NOT NULL DEFAULT '',
    PRIMARY KEY (recipe_id, version_number)
);

-- migrate:down
DROP SCHEMA kitchen CASCADE;
