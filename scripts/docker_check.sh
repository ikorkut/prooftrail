#!/usr/bin/env bash
# Docker verification for ProofTrail (K-38, K-120). Needs Docker, network for the build, curl.
# Not part of pytest or CI.
#
#   scripts/docker_check.sh
#
# Creates its own image tag, volume and containers (names start with "ptcheck-<id>") and removes
# only those at the end. It never runs "docker prune" and never touches other resources.
# Ports 9000 and 8000 on 127.0.0.1 must be free.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ID="$(date +%s)-$$"
NAME="ptcheck-$ID"
IMAGE="ptcheck:$ID"
VOLUME="$NAME-data"
OLD_VOLUME="$NAME-old"  # K-123: a volume holding a schema 1 database
WORK="$(mktemp -d)"
ALT_PORT=9000
DOC_PORT=8000
API="/api/v1"
CONTAINERS=()
RESULTS=()

# The documented run flags (README, K-120), apart from -p, --name and the image.
RUN_FLAGS=(--read-only --cap-drop ALL --security-opt no-new-privileges
           --memory 2g --pids-limit 200 --stop-timeout 40 -v "$VOLUME:/data")

cleanup() {
    for c in "${CONTAINERS[@]}"; do docker rm -f "$c" >/dev/null 2>&1 || true; done
    docker volume rm "$VOLUME" >/dev/null 2>&1 || true
    docker volume rm "$OLD_VOLUME" >/dev/null 2>&1 || true
    docker image rm "$IMAGE" >/dev/null 2>&1 || true
    rm -rf "$WORK"
}
trap cleanup EXIT

result() {  # result <PASS|FAIL> <check> <detail>
    RESULTS+=("$1 | $2 | $3")
    echo "[$1] $2: $3"
    if [[ $1 == FAIL ]]; then exit 1; fi
}
check() {  # check <check> <detail> <command...>
    local what=$1 detail=$2; shift 2
    if "$@"; then result PASS "$what" "$detail"; else result FAIL "$what" "$detail"; fi
}
run() {  # run <name> [extra docker run args...]
    local c=$1; shift
    CONTAINERS+=("$c")
    docker run -d --name "$c" "${RUN_FLAGS[@]}" "$@" "$IMAGE" >/dev/null
}
json() { python3 -c "import json,sys; d=json.load(sys.stdin); print($1)"; }
wait_health() {  # wait_health <port>
    for _ in $(seq 1 100); do
        curl -fs "http://127.0.0.1:$1$API/health" >/dev/null 2>&1 && return 0
        sleep 0.2
    done
    return 1
}
wait_status() {  # wait_status <port> <job_id> <status> <seconds>
    local deadline=$((SECONDS + $4))
    while ((SECONDS < deadline)); do
        [[ "$(curl -fs "http://127.0.0.1:$1$API/analyses/$2" | json 'd["status"]')" == "$3" ]] && return 0
        sleep 0.5
    done
    return 1
}
upload() {  # upload <port> <file> -> job id
    curl -fs -F "file=@$2" "http://127.0.0.1:$1$API/analyses" | json 'd["job_id"]'
}
http_code() { curl -s -o /dev/null -w '%{http_code}' "$@"; }

# --- 1. build from scratch ----------------------------------------------------------------
start=$SECONDS
docker build --no-cache -q -t "$IMAGE" "$ROOT" >/dev/null
size=$(docker image inspect "$IMAGE" --format '{{.Size}}')
result PASS "build --no-cache" "$((SECONDS - start)) s, image $((size / 1000000)) MB ($size bytes)"
user=$(docker image inspect "$IMAGE" --format '{{.Config.User}}')
check "image user" "$user" test "$user" = "10001:10001"
packages=$(docker run --rm --entrypoint pip "$IMAGE" list --format freeze | tr '\n' ' ')
check "runtime packages only" "no pytest, httpx2, ruff, mypy" \
    bash -c "! grep -qiE '(^| )(pytest|httpx2|ruff|mypy)==' <<<'$packages'"

# --- 2. documented restrictions, other host port (9000:8000) -------------------------------
run "$NAME-a" -p "127.0.0.1:$ALT_PORT:8000"
check "start with --read-only, cap-drop ALL, no-new-privileges, 2g, 200 pids" "health" \
    wait_health $ALT_PORT
listening=$(ss -ltnH "sport = :$ALT_PORT" | awk '{print $4}' | sort -u | tr '\n' ' ')
check "published only on 127.0.0.1" "$listening" test "$listening" = "127.0.0.1:$ALT_PORT "
U="http://127.0.0.1:$ALT_PORT$API/health"
check "Host 127.0.0.1:9000 + same Origin" "200" \
    test "$(http_code -H "Origin: http://127.0.0.1:$ALT_PORT" "$U")" = 200
check "Host localhost:9000 + same Origin" "200" \
    test "$(http_code -H "Host: localhost:$ALT_PORT" -H "Origin: http://localhost:$ALT_PORT" "$U")" = 200
check "Origin with the container port 8000" "403" \
    test "$(http_code -H "Origin: http://127.0.0.1:8000" "$U")" = 403
check "foreign Host" "400" test "$(http_code -H "Host: evil.example:$ALT_PORT" "$U")" = 400

# --- 3. user and writable places, while running ---------------------------------------------
uid=$(docker exec "$NAME-a" id -u)
check "not root" "uid $uid" test "$uid" = 10001
probe='import sys
bad = []
for d in ("/", "/app", "/tmp", "/var/tmp", "/usr/local/lib", "/etc", "/root"):
    try:
        open(d.rstrip("/") + "/ptcheck-probe", "w").close()
        bad.append(d)
    except OSError:
        pass
open("/data/ptcheck-probe", "w").close()
import os; os.remove("/data/ptcheck-probe")
print(",".join(bad) or "none"); sys.exit(1 if bad else 0)'
check "writes only to /data" "writable outside /data: $(docker exec "$NAME-a" python -c "$probe" || true)" \
    docker exec "$NAME-a" python -c "$probe"
caps=$(docker exec "$NAME-a" grep -E '^(CapEff|NoNewPrivs)' /proc/self/status | tr -s '\t' ' ' | tr '\n' ' ')
check "no capabilities, no new privileges" "$caps" \
    bash -c "grep -q 'CapEff: 0000000000000000' <<<'$caps' && grep -q 'NoNewPrivs: 1' <<<'$caps'"

# --- 4. upload -> report (guide 7 rows) ------------------------------------------------------
guide=$(upload $ALT_PORT "$ROOT/tests/fixtures/inputs/guide_7rows.csv")
check "upload -> completed" "job $guide" wait_status $ALT_PORT "$guide" completed 30
curl -fs "http://127.0.0.1:$ALT_PORT$API/analyses/$guide/report?format=json" >"$WORK/guide.json"
check "JSON report" "highest score $(json 'd["executive_summary"]["highest_score"]' <"$WORK/guide.json")" \
    test "$(json 'd["executive_summary"]["highest_score"]' <"$WORK/guide.json")" = 80.50
rules=$(json 'd["verification"]["versions"]["rule_set_version"]' <"$WORK/guide.json")
check "nine plugins in the image (K-124, K-125, K-128, K-129, K-130, K-139)" "$rules" test "$rules" = \
    "CriticalSeverity@1.2.0,FailedLoginBurst@1.2.0,FailedThenSuccessfulLogin@1.2.0,MassFileChange@1.0.0,NewAccountPrivilege@1.1.0,ScanAlert@1.0.0,ServiceAccountPrivilege@1.1.0,SourceEscalation@1.0.0,WebErrorBurst@1.0.0"
t61=$(upload $ALT_PORT "$ROOT/tests/fixtures/inputs/t61_escalation_and_mass_change.csv")
check "T-61 -> completed" "job $t61" wait_status $ALT_PORT "$t61" completed 30
t61_score=$(curl -fs "http://127.0.0.1:$ALT_PORT$API/analyses/$t61/report?format=json" \
    | json 'd["executive_summary"]["highest_score"]')
check "T-61 score (escalation + mass file change)" "$t61_score" test "$t61_score" = 90.49
check "CSV report" "evidence table" bash -c \
    "curl -fs 'http://127.0.0.1:$ALT_PORT$API/analyses/$guide/report?format=csv&table=evidence' | head -c 40 | grep -q 'job_id,incident_no'"

check "web interface in the image" "page, module, font, sample file (K-122)" bash -c \
    "curl -fs -D - -o /dev/null 'http://127.0.0.1:$ALT_PORT/' | grep -qi '^content-security-policy: default-src' \
     && curl -fs -o /dev/null 'http://127.0.0.1:$ALT_PORT/static/js/main.js' \
     && curl -fs 'http://127.0.0.1:$ALT_PORT/static/fonts/InstrumentSans-Regular.woff2' | head -c 4 | grep -q wOF2 \
     && curl -fs -o /dev/null 'http://127.0.0.1:$ALT_PORT/static/ornek/guide_7rows.csv'"

# --- 5. data set (a), 10 MB, with every documented restriction -----------------------------
(cd "$ROOT" && .venv/bin/python -c "
from pathlib import Path
from scripts.measure_core import generate
print(generate('a', Path('$WORK/a.csv'), 10 * 1024 * 1024))") >"$WORK/a.rows"
t0=$(date +%s.%N)
big=$(upload $ALT_PORT "$WORK/a.csv")
t_upload=$(python3 -c "import time; print(f'{time.time() - $t0:.2f}')")
check "(a) analysis completed" "$(cat "$WORK/a.rows") rows, upload+precheck ${t_upload} s" \
    wait_status $ALT_PORT "$big" completed 300
t_job=$(curl -fs "http://127.0.0.1:$ALT_PORT$API/analyses/$big" | json \
    '__import__("datetime").datetime.fromisoformat(d["finished_at"]) - __import__("datetime").datetime.fromisoformat(d["started_at"])')
t_json=$(curl -fs -o "$WORK/a.json" -w '%{time_total}' "http://127.0.0.1:$ALT_PORT$API/analyses/$big/report?format=json")
t_csv=$(curl -fs -o "$WORK/a.csv.out" -w '%{time_total}' "http://127.0.0.1:$ALT_PORT$API/analyses/$big/report?format=csv&table=evidence")
t_find=$(curl -fs -o /dev/null -w '%{time_total}' "http://127.0.0.1:$ALT_PORT$API/analyses/$big/findings")
mem=$(docker exec "$NAME-a" cat /sys/fs/cgroup/memory.peak)
pids=$(docker exec "$NAME-a" cat /sys/fs/cgroup/pids.peak)
result PASS "(a) timings" "analysis $t_job; JSON ${t_json} s ($(du -m "$WORK/a.json" | cut -f1) MB); CSV evidence ${t_csv} s ($(du -m "$WORK/a.csv.out" | cut -f1) MB); findings ${t_find} s"
check "(a) peak memory and pids" "memory.peak $((mem / 1048576)) MiB of 2048, pids.peak $pids of 200" \
    test "$mem" -lt $((2048 * 1048576)) -a "$pids" -lt 200
check "no OOM kill" "$(docker inspect "$NAME-a" --format 'OOMKilled={{.State.OOMKilled}}')" \
    test "$(docker inspect "$NAME-a" --format '{{.State.OOMKilled}}')" = false

# SQLite temp files: SQLITE_TMPDIR points to an unusable folder and the working directory is
# the read-only root, so a temporary file SQLite wanted would fail the job (DATABASE_ERROR).
docker stop -t 40 "$NAME-a" >/dev/null
CONTAINERS+=("$NAME-sq")
docker run -d --name "$NAME-sq" "${RUN_FLAGS[@]}" -e SQLITE_TMPDIR=/proc -w / \
    -p "127.0.0.1:18000:8000" "$IMAGE" >/dev/null
wait_health 18000
sq=$(upload 18000 "$WORK/a.csv")
wait_status 18000 "$sq" completed 300 || true
sq_status=$(curl -fs "http://127.0.0.1:18000$API/analyses/$sq" | json 'd["status"] + " " + str(d["error"])')
sq_report=$(http_code "http://127.0.0.1:18000$API/analyses/$sq/report?format=json")
check "SQLite needs no temp file for (a)" "no writable temp dir: job $sq_status, report $sq_report" \
    test "$sq_status $sq_report" = "completed None 200"
docker stop -t 40 "$NAME-sq" >/dev/null
docker rm "$NAME-sq" >/dev/null

# --- 6. second container on the same volume: lock -------------------------------------------
docker start "$NAME-a" >/dev/null
wait_health $ALT_PORT
CONTAINERS+=("$NAME-b")
docker run --name "$NAME-b" "${RUN_FLAGS[@]}" "$IMAGE" >/dev/null 2>&1 && code=0 || code=$?
check "second container on the same volume" "exit code $code; $(docker logs "$NAME-b" 2>&1 | tail -1)" \
    test "$code" = 3
check "first container still serves" "health" wait_health $ALT_PORT

# --- 7. docker stop: graceful ----------------------------------------------------------------
start=$SECONDS
docker stop "$NAME-a" >/dev/null
code=$(docker inspect "$NAME-a" --format '{{.State.ExitCode}}')
check "docker stop (idle)" "exit $code in $((SECONDS - start)) s; $(docker logs "$NAME-a" 2>&1 | grep -c server_stopped) x server_stopped" \
    bash -c "test $code = 0 && docker logs '$NAME-a' 2>&1 | grep -q server_stopped"

# --- 8. container removed, same volume: results are still there (documented port) -----------
docker rm "$NAME-a" >/dev/null
run "$NAME-c" -p "127.0.0.1:$DOC_PORT:8000"
wait_health $DOC_PORT
again=$(curl -fs "http://127.0.0.1:$DOC_PORT$API/analyses/$guide/report?format=json")
check "new container, same volume" "job $guide report identical" \
    test "$again" = "$(cat "$WORK/guide.json")"

# --- 9. docker stop while (a) runs: graceful, the job ends INTERRUPTED -----------------------
running=$(upload $DOC_PORT "$WORK/a.csv")
wait_status $DOC_PORT "$running" running 30
start=$SECONDS
docker stop "$NAME-c" >/dev/null
code=$(docker inspect "$NAME-c" --format '{{.State.ExitCode}}')
stop_s=$((SECONDS - start))
docker start "$NAME-c" >/dev/null
wait_health $DOC_PORT
state=$(curl -fs "http://127.0.0.1:$DOC_PORT$API/analyses/$running" | json 'd["status"] + " " + str((d["error"] or {}).get("code"))')
check "docker stop during (a)" "exit $code in $stop_s s; job: $state" \
    test "$code $state" = "0 failed INTERRUPTED"

# --- 10. stop timeout exceeded -> SIGKILL -> recovery at the next start ----------------------
killed=$(upload $DOC_PORT "$WORK/a.csv")
wait_status $DOC_PORT "$killed" running 30
docker stop -t 0 "$NAME-c" >/dev/null  # no grace period: SIGKILL at once
code=$(docker inspect "$NAME-c" --format '{{.State.ExitCode}}')
docker start "$NAME-c" >/dev/null
wait_health $DOC_PORT
state=$(curl -fs "http://127.0.0.1:$DOC_PORT$API/analyses/$killed" | json 'd["status"] + " " + str((d["error"] or {}).get("code"))')
recovery=$(docker logs "$NAME-c" 2>&1 | grep -E 'job_interrupted_at_startup|temp_files_removed' | tail -2 | sed 's/^[^ ]* [^ ]* //' | tr '\n' ' ')
check "SIGKILL, then recovery" "exit $code; job: $state; $recovery" \
    bash -c "test '$code $state' = '137 failed INTERRUPTED' && grep -q 'temp_files_removed=1' <<<'$recovery'"
docker stop "$NAME-c" >/dev/null

# --- 11. a volume with an older schema: refused, file untouched, message names the volume -----
# (K-118, K-123) The schema 1 file is made with sqlite3 in the image; nothing of ProofTrail runs.
old_db='import sqlite3; c = sqlite3.connect("/data/prooftrail.db"); c.execute("CREATE TABLE event (event_id TEXT)"); c.execute("PRAGMA user_version = 1"); c.commit(); c.close()'
# The instance lock (K-53) is taken before the schema check, so an empty prooftrail.lock may
# appear; it is not the database. Every other file must stay byte for byte the same.
digest='import hashlib, os; print(" ".join(sorted(f"{n}:{hashlib.sha256(open("/data/" + n, "rb").read()).hexdigest()[:16]}" for n in os.listdir("/data") if os.path.isfile("/data/" + n) and n != "prooftrail.lock")))'
lock='import os; p = "/data/prooftrail.lock"; print(f"lock {os.path.getsize(p)} bytes" if os.path.exists(p) else "no lock")'
docker run --rm --entrypoint python -v "$OLD_VOLUME:/data" "$IMAGE" -c "$old_db"
before=$(docker run --rm --entrypoint python -v "$OLD_VOLUME:/data" "$IMAGE" -c "$digest")
CONTAINERS+=("$NAME-old")
docker run --name "$NAME-old" --read-only --cap-drop ALL --security-opt no-new-privileges \
    -v "$OLD_VOLUME:/data" "$IMAGE" >/dev/null 2>&1 && code=0 || code=$?
message=$(docker logs "$NAME-old" 2>&1 | tail -1)
after=$(docker run --rm --entrypoint python -v "$OLD_VOLUME:/data" "$IMAGE" -c "$digest")
lock_state=$(docker run --rm --entrypoint python -v "$OLD_VOLUME:/data" "$IMAGE" -c "$lock")
check "schema 1 volume refused" "exit code $code; files before: $before; after: $after; $lock_state" \
    test "$code" = 2 -a "$before" = "$after"
check "message says what to do in Docker" "names the file, a new volume, and keeps the old one" \
    bash -c "grep -q '/data/prooftrail.db (şema sürümü 1; beklenen 2)' <<<\"\$1\" && grep -q -- '-v prooftrail-data-yeni:/data' <<<\"\$1\" && grep -q 'eski volume olduğu gibi kalır' <<<\"\$1\"" _ "$message"

echo
echo "| Result | Check | Detail |"
echo "|---|---|---|"
for r in "${RESULTS[@]}"; do echo "| $r |"; done
