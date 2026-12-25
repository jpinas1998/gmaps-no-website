-- `place_id` is the unique key and lets a run resume without repeating work.
PRAGMA journal_mode = WAL;

CREATE TABLE IF NOT EXISTS business (
    place_id        TEXT PRIMARY KEY,
    name            TEXT NOT NULL,
    category        TEXT,
    maps_category   TEXT,
    address         TEXT,
    postal_code     TEXT,
    phone           TEXT,
    schedule        TEXT,
    status          TEXT,
    rating          REAL,
    reviews_count   INTEGER,
    maps_url        TEXT,
    latitude        REAL,
    longitude       REAL,
    website         TEXT,
    menu_url        TEXT,
    description     TEXT,
    distance_km     REAL,
    scraped_at      TEXT,
    process_state   TEXT DEFAULT 'basic'   -- 'basic' | 'done'
);
CREATE INDEX IF NOT EXISTS idx_business_category ON business(category);

-- No author on purpose: there is no need to store reviewers' names.
CREATE TABLE IF NOT EXISTS reviews (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    business_place_id TEXT NOT NULL REFERENCES business(place_id) ON DELETE CASCADE,
    stars           REAL,
    date            TEXT,
    text            TEXT
);
CREATE INDEX IF NOT EXISTS idx_reviews_business ON reviews(business_place_id);

CREATE TABLE IF NOT EXISTS photos (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    business_place_id TEXT NOT NULL REFERENCES business(place_id) ON DELETE CASCADE,
    category        TEXT,
    url             TEXT,
    local_path      TEXT
);
CREATE INDEX IF NOT EXISTS idx_photos_business ON photos(business_place_id);

CREATE TABLE IF NOT EXISTS website (
    business_place_id TEXT PRIMARY KEY REFERENCES business(place_id) ON DELETE CASCADE,
    url             TEXT,
    reachable       INTEGER,
    status_code     INTEGER,
    title           TEXT,
    description     TEXT,
    favicon         TEXT,
    https           INTEGER,
    responsive      INTEGER,
    has_robots      INTEGER,
    has_sitemap     INTEGER,
    has_form        INTEGER,
    has_cta         INTEGER,
    cms             TEXT,
    frameworks      TEXT,             -- JSON
    analytics       TEXT,             -- JSON
    social_only     TEXT,
    load_time_s     REAL,
    copyright_year  INTEGER,
    errors          TEXT              -- JSON
);

CREATE TABLE IF NOT EXISTS audit (
    business_place_id TEXT PRIMARY KEY REFERENCES business(place_id) ON DELETE CASCADE,
    flags             TEXT,           -- JSON
    opportunity_score INTEGER,
    reasons           TEXT,           -- JSON
    created_at        TEXT
);
CREATE INDEX IF NOT EXISTS idx_audit_score ON audit(opportunity_score);

-- What the user decided about each business. Searching again never changes it.
CREATE TABLE IF NOT EXISTS triage (
    business_place_id TEXT PRIMARY KEY REFERENCES business(place_id) ON DELETE CASCADE,
    status            TEXT NOT NULL DEFAULT 'review'
                      CHECK (status IN ('review', 'shortlisted', 'contacted', 'discarded')),
    note              TEXT NOT NULL DEFAULT '',
    updated_at        TEXT
);
