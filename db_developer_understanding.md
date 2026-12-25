
# Typical workflow pairing, This gives you a full picture :


alembic history # What revisions exist
alembic heads # What the latest revision is
alembic current # What your DB is currently using

"""
dont run upgrade, based on history first gauge, 
How far behind you are, that is people have added more versions, 
but if current and head are different you know you need to upgrade to catch up
"""
alembic upgrade head


Example of Commands :
(.venv) samtha17@samthareddy:~/projects/new-ai-pa/ai-pa/backend$ PYTHONPATH=. .venv/bin/python -m alembic history
0003_provider_preferences -> 0004_clients (head), add provider-owned clients
0002_provider_profile -> 0003_provider_preferences, add provider preferences
0001_provider_sessions -> 0002_provider_profile, add provider profile fields
<base> -> 0001_provider_sessions, add provider and demo session tables

(.venv) samtha17@samthareddy:~/projects/new-ai-pa/ai-pa/backend$ PYTHONPATH=. .venv/bin/python -m alembic heads
0004_clients (head)

(.venv) samtha17@samthareddy:~/projects/new-ai-pa/ai-pa/backend$ PYTHONPATH=. .venv/bin/python -m alembic current
INFO  [alembic.runtime.migration] Context impl SQLiteImpl.
INFO  [alembic.runtime.migration] Will assume non-transactional DDL.
0003_provider_preferences

## so you now know you are behind so run upgrade

env/bin/python -m alembic upgrade head
INFO  [alembic.runtime.migration] Context impl SQLiteImpl.
INFO  [alembic.runtime.migration] Will assume non-transactional DDL.
INFO  [alembic.runtime.migration] Running upgrade 0003_provider_preferences -> 0004_clients, add provider-owned clients
(.venv) samtha17@samthareddy:~/projects/new-ai-pa/ai-pa/backend$ PYTHONPATH=. .venv/bin/python -m alembic history
0003_provider_preferences -> 0004_clients (head), add provider-owned clients
0002_provider_profile -> 0003_provider_preferences, add provider preferences
0001_provider_sessions -> 0002_provider_profile, add provider profile fields
<base> -> 0001_provider_sessions, add provider and demo session tables


## Notice now your current and head are same
(.venv) samtha17@samthareddy:~/projects/new-ai-pa/ai-pa/backend$ PYTHONPATH=. .venv/bin/python -m alembic current
INFO  [alembic.runtime.migration] Context impl SQLiteImpl.
INFO  [alembic.runtime.migration] Will assume non-transactional DDL.
0004_clients (head)
(.venv) samtha17@samthareddy:~/projects/new-ai-pa/ai-pa/backend$ 


# to test connections run this script

/home/samtha17/projects/new-ai-pa/ai-pa/backend/test_local_dbconnect.sh
you need be under folder ~/projects/new-ai-pa/ai-pa$ before running this file
>./backend/test_local_dbconnect.sh
