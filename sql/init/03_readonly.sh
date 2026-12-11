#!/bin/bash
# Membuat role read-only untuk bot/dashboard (lapisan keamanan kedua selain validasi SELECT).
set -e
psql -v ON_ERROR_STOP=1 -v ro_pw="$RO_PASSWORD" --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<'EOSQL'
CREATE ROLE bot_ro LOGIN PASSWORD :'ro_pw';
GRANT USAGE ON SCHEMA bigdata_lab TO bot_ro;
GRANT SELECT ON ALL TABLES IN SCHEMA bigdata_lab TO bot_ro;
ALTER ROLE bot_ro SET default_transaction_read_only = on;
ALTER ROLE bot_ro SET statement_timeout = '5s';
ALTER ROLE bot_ro SET search_path = bigdata_lab, public;
ALTER ROLE bot_ro SET timezone = 'Asia/Jakarta';
EOSQL
