#!/bin/sh
# Imports a Geofabrik extract into the "map" database, only when needed.
set -eu
: "${MAP_REGION:?}"
FILE="/data/$(echo "$MAP_REGION" | tr '/' '_').osm.pbf"
 
current=$(psql -d map -tAc "SELECT region FROM import_info" 2>/dev/null || true)
if [ "$current" = "$MAP_REGION" ] && [ "${MAP_REFRESH:-0}" != "1" ]; then
    echo "Map already imported: $MAP_REGION"
    exit 0
fi
 
if [ ! -f "$FILE" ] || [ "${MAP_REFRESH:-0}" = "1" ]; then
    curl -fL --retry 3 -o "$FILE.part" \
        "https://download.geofabrik.de/${MAP_REGION}-latest.osm.pbf"
    mv "$FILE.part" "$FILE"
fi
 
dropdb --if-exists --force map
createdb map
psql -d map -v ON_ERROR_STOP=1 -c "CREATE EXTENSION IF NOT EXISTS postgis"
osm2pgsql -d map --create --slim --drop --latlong "$FILE"
 
# Written last, so a failed import is retried next time
psql -d map -v ON_ERROR_STOP=1 -v region="$MAP_REGION" <<'SQL'
CREATE TABLE import_info (region text NOT NULL);
INSERT INTO import_info VALUES (:'region');
SQL
 
