#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

: "${WEB_IMAGE:?Set WEB_IMAGE to the immutable SHA-tagged release image}"
: "${PHASE30_RELEASE_SHA:?Set PHASE30_RELEASE_SHA to the approved 40-character commit SHA}"
: "${PHASE30_CHANGE_ID:?Set PHASE30_CHANGE_ID to the approved change/window record}"
: "${PHASE30_NOTICE_REFERENCE:?Set PHASE30_NOTICE_REFERENCE to the maintenance notice record}"
: "${PHASE30_MAINTENANCE_WINDOW:?Set PHASE30_MAINTENANCE_WINDOW to the approved UTC window}"
: "${PHASE30_ROLLBACK_OWNER:?Set PHASE30_ROLLBACK_OWNER to the accountable operator}"
PHASE30_BACKUP_MODE="${PHASE30_BACKUP_MODE:-external}"
[[ "$PHASE30_BACKUP_MODE" == "external" || "$PHASE30_BACKUP_MODE" == "encrypted" ]] || {
    echo "PHASE30_BACKUP_MODE must be external or encrypted" >&2
    exit 2
}
if [[ "$PHASE30_BACKUP_MODE" == "encrypted" ]]; then
    : "${BACKUP_DEST:?Encrypted mode requires the off-server backup destination}"
    : "${BACKUP_PASSPHRASE_FILE:?Encrypted mode requires the backup secret file}"
fi

[[ "$PHASE30_RELEASE_SHA" =~ ^[0-9a-f]{40}$ ]] || {
    echo "PHASE30_RELEASE_SHA must be a full lowercase Git SHA" >&2
    exit 2
}
[[ "$WEB_IMAGE" == *":$PHASE30_RELEASE_SHA" ]] || {
    echo "WEB_IMAGE must be pinned to PHASE30_RELEASE_SHA" >&2
    exit 2
}
[[ "$(git -C .. rev-parse HEAD)" == "$PHASE30_RELEASE_SHA" ]] || {
    echo "Checked-out source does not match PHASE30_RELEASE_SHA" >&2
    exit 2
}

evidence_dir="${PHASE30_EVIDENCE_DIR:-phase30-evidence/$PHASE30_RELEASE_SHA}"
mkdir -p "$evidence_dir"
evidence_dir=$(cd "$evidence_dir" && pwd)
compose=(docker compose -f docker-compose.yml)
if [[ -f /etc/nginx/cloudflare/origin.pem && -f docker-compose.tls.yml ]]; then
    compose+=(-f docker-compose.tls.yml)
fi

previous_container=$("${compose[@]}" ps -q web | head -1 || true)
previous_image=""
if [[ -n "$previous_container" ]]; then
    previous_image=$(docker inspect -f '{{.Config.Image}}' "$previous_container")
fi
deployment_started=0
completed=0

rollback() {
    local status=$?
    if [[ "$deployment_started" == "1" && "$completed" != "1" && -n "$previous_image" ]]; then
        {
            echo "phase=30"
            echo "change_id=$PHASE30_CHANGE_ID"
            echo "failed_release=$WEB_IMAGE"
            echo "rollback_image=$previous_image"
            echo "rollback_owner=$PHASE30_ROLLBACK_OWNER"
            echo "trigger_exit_status=$status"
            echo "triggered_at_utc=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
        } >"$evidence_dir/rollback-incident.txt"
        echo "!! Phase 30 gate failed; rolling web back to $previous_image"
        set +e
        bash report_worker_control.sh stop
        WEB_IMAGE="$previous_image" "${compose[@]}" up -d --no-deps web
        rollback_container=$("${compose[@]}" ps -q web)
        for _ in $(seq 1 60); do
            rollback_health=$(docker inspect -f \
                '{{if .State.Health}}{{.State.Health.Status}}{{else}}missing{{end}}' \
                "$rollback_container" 2>/dev/null)
            [[ "$rollback_health" == "healthy" ]] && break
            sleep 3
        done
        curl -fsS --retry 20 --retry-delay 3 --retry-all-errors \
            -o /dev/null http://localhost/authentication/login/
        WEB_IMAGE="$previous_image" bash report_worker_control.sh restore
        set -e
    fi
    exit "$status"
}
trap rollback EXIT

cat >"$evidence_dir/change-control.txt" <<EOF
phase=30
release_sha=$PHASE30_RELEASE_SHA
release_image=$WEB_IMAGE
previous_image=${previous_image:-none}
change_id=$PHASE30_CHANGE_ID
notice_reference=$PHASE30_NOTICE_REFERENCE
maintenance_window=$PHASE30_MAINTENANCE_WINDOW
rollback_owner=$PHASE30_ROLLBACK_OWNER
backup_mode=$PHASE30_BACKUP_MODE
max_http_latency_seconds=${PHASE30_MAX_HTTP_LATENCY_SECONDS:-5}
max_db_connections=${PHASE30_MAX_DB_CONNECTIONS:-100}
max_5xx=${PHASE30_MAX_5XX:-0}
max_container_cpu_percent=${PHASE30_MAX_CONTAINER_CPU_PERCENT:-90}
max_container_memory_percent=${PHASE30_MAX_CONTAINER_MEMORY_PERCENT:-90}
started_at_utc=$(date -u +%Y-%m-%dT%H:%M:%SZ)
EOF

echo "==> Phase 30 preflight: serial-only production foundation"
"${compose[@]}" exec -T web python manage.py release_preflight \
    --require-family serial >"$evidence_dir/preflight-before.txt"

# The currently running (rollback) image may predate the Phase 30 management
# command. Pull the approved candidate and execute its read-only audit code
# against the live database with the normal entrypoint disabled. Disabling the
# entrypoint is essential here: it prevents migrations/hardening before the
# baseline fingerprint has been captured.
echo "==> Pulling approved image for read-only pre-deploy audit"
WEB_IMAGE="$WEB_IMAGE" "${compose[@]}" pull web
WEB_IMAGE="$WEB_IMAGE" "${compose[@]}" run --rm --no-deps -T \
    --entrypoint python web manage.py production_foundation_audit \
    --serial-only --before-upgrade --json >"$evidence_dir/continuity-before.json"

if [[ "$PHASE30_BACKUP_MODE" == "encrypted" ]]; then
    echo "==> Creating encrypted off-server restore point"
    BACKUP_DEST="$BACKUP_DEST" \
    BACKUP_PASSPHRASE_FILE="$BACKUP_PASSPHRASE_FILE" \
        bash backup_encrypted.sh | tee "$evidence_dir/backup.txt"
    backup_path=$(sed -n 's/^BACKUP_PATH=//p' "$evidence_dir/backup.txt")
    [[ -n "$backup_path" && -s "$backup_path" && -s "$backup_path.sha256" ]]
    (
        cd "$(dirname "$backup_path")"
        sha256sum -c "$(basename "$backup_path").sha256"
    ) >"$evidence_dir/backup-integrity.txt"
else
    echo "==> Backup lifecycle is managed by the operator's external plan"
    {
        echo "BACKUP_MODE=external"
        echo "BACKUP_CHANGE_ID=$PHASE30_CHANGE_ID"
        echo "BACKUP_RESPONSIBILITY=operator-managed"
    } | tee "$evidence_dir/backup.txt"
fi

echo "==> Deploying approved foundation release"
deployment_started=1
deploy_started_at=$(date -u +%Y-%m-%dT%H:%M:%SZ)
WEB_IMAGE="$WEB_IMAGE" DEFER_IMAGE_PRUNE=1 \
    bash deploy_pull.sh | tee "$evidence_dir/deploy.txt"

echo "==> Checking report worker health and matching image"
bash report_worker_control.sh health

echo "==> Comparing all tenant balances and continuity fingerprints"
"${compose[@]}" cp "$evidence_dir/continuity-before.json" \
    web:/tmp/phase30-continuity-before.json
"${compose[@]}" exec -T web python manage.py production_foundation_audit \
    --serial-only --compare /tmp/phase30-continuity-before.json --json \
    >"$evidence_dir/continuity-after.json"

echo "==> Capturing operational thresholds"
web_container=$("${compose[@]}" ps -q web)
for _ in $(seq 1 60); do
    web_health=$(docker inspect -f \
        '{{if .State.Health}}{{.State.Health.Status}}{{else}}missing{{end}}' \
        "$web_container")
    [[ "$web_health" == "healthy" ]] && break
    sleep 3
done
[[ "$(docker inspect -f '{{.State.Health.Status}}' "$web_container")" == "healthy" ]]

# Nginx may briefly retain the replaced container address. Require three
# consecutive successful requests before taking the latency/5xx sample.
stable_requests=0
for _ in $(seq 1 30); do
    if curl -fsS -o /dev/null http://localhost/authentication/login/; then
        stable_requests=$((stable_requests + 1))
        [[ "$stable_requests" -ge 3 ]] && break
    else
        stable_requests=0
    fi
    sleep 2
done
[[ "$stable_requests" -ge 3 ]]
# Move the steady-state window beyond the final warm-up log timestamp.
sleep 1
monitoring_started_at=$(date -u +%Y-%m-%dT%H:%M:%SZ)
latency=$(curl -fsS --retry 5 --retry-delay 2 --retry-all-errors \
    -o /dev/null -w '%{time_total}' \
    http://localhost/authentication/login/)
db_connections=$("${compose[@]}" exec -T db psql \
    -U "${DB_USER:-financee}" -d "${DB_NAME:-financee}" -Atc \
    "SELECT count(*) FROM pg_stat_activity WHERE datname=current_database()")
docker_root=$(docker info --format '{{.DockerRootDir}}')
available_kb=$(df -Pk "$docker_root" | awk 'NR == 2 {print $4}')
http_5xx=$("${compose[@]}" logs --since "$monitoring_started_at" nginx 2>&1 |
    awk '$0 ~ /" [5][0-9][0-9] / {count++} END {print count+0}')
"${compose[@]}" ps --format json >"$evidence_dir/containers.json"
mapfile -t phase30_container_ids < <("${compose[@]}" ps -q)
docker stats --no-stream "${phase30_container_ids[@]}" \
    >"$evidence_dir/docker-stats.txt"
docker stats --no-stream --format '{{json .}}' "${phase30_container_ids[@]}" \
    >"$evidence_dir/docker-stats.jsonl"
"${compose[@]}" logs --since "$deploy_started_at" --no-color \
    >"$evidence_dir/post-deploy.log" 2>&1

python3 - "$latency" "$db_connections" "$available_kb" "$http_5xx" \
    "${PHASE30_MAX_HTTP_LATENCY_SECONDS:-5}" \
    "${PHASE30_MAX_DB_CONNECTIONS:-100}" \
    "${PHASE30_MIN_AVAILABLE_KB:-1048576}" \
    "${PHASE30_MAX_5XX:-0}" \
    "$evidence_dir/docker-stats.jsonl" \
    "${PHASE30_MAX_CONTAINER_CPU_PERCENT:-90}" \
    "${PHASE30_MAX_CONTAINER_MEMORY_PERCENT:-90}" \
    >"$evidence_dir/monitoring.json" <<'PY'
import json
import sys

latency, connections, disk, errors, max_latency, max_connections, min_disk, max_errors = (
    float(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]),
    float(sys.argv[5]), int(sys.argv[6]), int(sys.argv[7]), int(sys.argv[8]),
)
stats_path, max_cpu, max_memory = sys.argv[9], float(sys.argv[10]), float(sys.argv[11])
with open(stats_path, encoding="utf-8") as handle:
    container_stats = [json.loads(line) for line in handle if line.strip()]

def percent(row, key):
    return float(row[key].rstrip("%"))

peak_cpu = max((percent(row, "CPUPerc") for row in container_stats), default=0)
peak_memory = max((percent(row, "MemPerc") for row in container_stats), default=0)
checks = {
    "http_latency": latency <= max_latency,
    "database_connections": connections <= max_connections,
    "available_disk": disk >= min_disk,
    "http_5xx": errors <= max_errors,
    "container_cpu": peak_cpu <= max_cpu,
    "container_memory": peak_memory <= max_memory,
}
print(json.dumps({
    "values": {
        "http_latency_seconds": latency,
        "database_connections": connections,
        "available_disk_kb": disk,
        "http_5xx": errors,
        "peak_container_cpu_percent": peak_cpu,
        "peak_container_memory_percent": peak_memory,
    },
    "thresholds": {
        "max_http_latency_seconds": max_latency,
        "max_database_connections": max_connections,
        "min_available_disk_kb": min_disk,
        "max_http_5xx": max_errors,
        "max_container_cpu_percent": max_cpu,
        "max_container_memory_percent": max_memory,
    },
    "checks": checks,
    "ok": all(checks.values()),
}, indent=2, sort_keys=True))
raise SystemExit(0 if all(checks.values()) else 1)
PY

completed=1
trap - EXIT
echo "==> Pruning superseded images after all release gates passed"
docker image prune -af
docker builder prune -af
echo "completed_at_utc=$(date -u +%Y-%m-%dT%H:%M:%SZ)" \
    >>"$evidence_dir/change-control.txt"
echo "Phase 30 production foundation deployment PASS"
