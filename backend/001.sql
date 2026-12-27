BEGIN IMMEDIATE;
CREATE TABLE IF NOT EXISTS sources (
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL,
  demo INTEGER NOT NULL CHECK(demo IN (0,1)),
  UNIQUE(demo, name)
);
CREATE TABLE IF NOT EXISTS runs (
  id INTEGER PRIMARY KEY,
  source_id INTEGER NOT NULL REFERENCES sources,
  started_at TEXT NOT NULL,
  finished_at TEXT NOT NULL,
  status TEXT NOT NULL,
  processed INTEGER NOT NULL,
  added INTEGER NOT NULL,
  updated INTEGER NOT NULL,
  errors INTEGER NOT NULL,
  message TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS stores (
  id INTEGER PRIMARY KEY,
  name TEXT UNIQUE NOT NULL
);
CREATE TABLE IF NOT EXISTS sellers (
  id INTEGER PRIMARY KEY,
  store_id INTEGER NOT NULL REFERENCES stores,
  name TEXT NOT NULL,
  UNIQUE(store_id, name)
);
CREATE TABLE IF NOT EXISTS configs (
  id INTEGER PRIMARY KEY,
  demo INTEGER NOT NULL,
  identity TEXT NOT NULL,
  sku_key TEXT,
  brand TEXT NOT NULL,
  model TEXT NOT NULL,
  sku TEXT,
  cpu TEXT,
  gpu TEXT,
  ram INTEGER,
  ssd INTEGER,
  screen REAL,
  conflict INTEGER NOT NULL DEFAULT 0,
  UNIQUE(demo, identity)
);
CREATE INDEX IF NOT EXISTS by_sku ON configs(demo, sku_key);
CREATE TABLE IF NOT EXISTS offers (
  id INTEGER PRIMARY KEY,
  source_id INTEGER NOT NULL REFERENCES sources,
  external_id TEXT NOT NULL,
  config_id INTEGER NOT NULL REFERENCES configs,
  store_id INTEGER NOT NULL REFERENCES stores,
  seller_id INTEGER REFERENCES sellers,
  region TEXT NOT NULL,
  price INTEGER,
  special INTEGER,
  currency TEXT NOT NULL,
  available INTEGER,
  delivery INTEGER,
  url TEXT,
  checked_at TEXT NOT NULL,
  price_confirmed INTEGER,
  stock_confirmed INTEGER,
  UNIQUE(source_id, external_id)
);
CREATE INDEX IF NOT EXISTS by_config ON offers(config_id);
CREATE TABLE IF NOT EXISTS history (
  offer_id INTEGER NOT NULL REFERENCES offers,
  checked_at TEXT NOT NULL,
  config_id INTEGER NOT NULL REFERENCES configs,
  price INTEGER,
  special INTEGER,
  available INTEGER,
  price_confirmed INTEGER,
  stock_confirmed INTEGER,
  PRIMARY KEY (offer_id, checked_at)
);
PRAGMA user_version=1;
COMMIT;
