#!/usr/bin/env bash
# Deploys to the Raspberry Pi. Run from the repo root in Git Bash, with the local stack running.
#   scripts/deploy-pi.sh code   pull the pushed main on the Pi, rebuild and restart (push first!)
#   scripts/deploy-pi.sh data   replace the Pi's database and images with the local ones
#   scripts/deploy-pi.sh all    both
# The local DB is the source of truth: data entered on the Pi is overwritten by the next `data`.
set -euo pipefail

PI="${PI:-2quao@surfer}"
PI_DIR="${PI_DIR:-docker-data/Liandrys2}"
PI_MONGO="mongodb://root:example@${PI_MONGO_HOST:-surfer.fritz.box}:27017/?authSource=admin"
LOCAL_MONGO="mongodb://root:example@localhost:27017/?authSource=admin"
COMPOSE="docker compose -f docker-compose.yml -f docker-compose.rpi.yml"

deploy_code() {
    ssh "$PI" "cd $PI_DIR && git pull --ff-only && $COMPOSE up -d --build --remove-orphans"
}

# The Pi's unofficial Mongo image has no database tools, so the local container restores over the network.
deploy_data() {
    docker exec liandrys-database sh -c \
        "mongodump --uri='$LOCAL_MONGO' --db=liandrys --archive | mongorestore --uri='$PI_MONGO' --archive --drop"
    tar -czf - -C backend/src images \
        | ssh "$PI" "tar -xzf - -C $PI_DIR/backend/src"
}

case "${1:-}" in
    code) deploy_code ;;
    data) deploy_data ;;
    all) deploy_code && deploy_data ;;
    *) echo "usage: $0 code|data|all" >&2; exit 1 ;;
esac
