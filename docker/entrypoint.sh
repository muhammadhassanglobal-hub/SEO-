#!/usr/bin/env bash
set -e

mkdir -p /app/data
cd /app/backend
exec uvicorn app.main:app --host "${HOST:-0.0.0.0}" --port "${PORT:-8000}" --workers 1
