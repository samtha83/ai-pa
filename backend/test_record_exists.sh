#!/bin/bash

#Confirm the seeded provider with:


backend/.venv/bin/python - <<'PY'
import sqlite3

connection = sqlite3.connect("data/local.db")
for  input in connection.execute(
		"SELECT id, client_id, provider_id, input_type, raw_text FROM session_inputs"
):
		print(input)
		
connection.close()
PY
