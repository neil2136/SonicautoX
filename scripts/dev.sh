#!/usr/bin/env bash
set -e

cd "$(dirname "$0")/.."

echo "==> Starting SonicAutoX dev environment..."
docker compose up --build -d

echo "==> Waiting for backend to be ready..."
until curl -sf http://localhost/health > /dev/null 2>&1; do
  sleep 2
done

echo "==> Creating default superuser (lezhang/Lezhang@123)..."
docker compose exec backend python scripts/create_superuser.py lezhang "Lezhang@123" || true

echo ""
echo "SonicAutoX is running at: http://localhost"
echo "  API docs:  http://localhost/api/v1/openapi.json"
echo "  RabbitMQ:  http://localhost:15672 (guest/guest)"
