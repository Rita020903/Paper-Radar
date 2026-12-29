CREATE TABLE IF NOT EXISTS radar_cache (
    key TEXT PRIMARY KEY, value TEXT NOT NULL, expires INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS cache_expiry ON radar_cache(expires);
CREATE TABLE IF NOT EXISTS radar_gate (
    name TEXT PRIMARY KEY, ready INTEGER NOT NULL
);
