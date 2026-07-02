#!/bin/sh
set -e

echo "Waiting for DB..."
python - <<'PY'
import socket, time
while True:
    try:
        with socket.create_connection(("db", 5432), timeout=1):
            break
    except OSError:
        time.sleep(1)
PY

echo "Running DB migrations..."
alembic upgrade head

echo "Seeding initial data (if not exists)..."
python - <<'PY'
import asyncio
from app.database import async_session
from app.seed import seed
async def main():
    async with async_session() as db:
        await seed(db)
asyncio.run(main())
PY

echo "Starting backend..."
exec uvicorn app.main:app --host 0.0.0.0 --port 8000
