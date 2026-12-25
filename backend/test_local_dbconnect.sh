#!/bin/bash
set -a
source .env
set +a
cd backend
PYTHONPATH=. .venv/bin/python -m alembic current
PYTHONPATH=. .venv/bin/python - <<'PY'
import sqlite3

connection = sqlite3.connect("../data/local.db")
tables = connection.execute(
	"SELECT name FROM sqlite_master "
	"WHERE type = 'table' ORDER BY name"
).fetchall()
revision = connection.execute(
	"SELECT version_num FROM alembic_version"
).fetchone()
print("tables:", [name for (name,) in tables])
print("alembic revision:", revision[0] if revision else None)
connection.close()
PY
cd ..
