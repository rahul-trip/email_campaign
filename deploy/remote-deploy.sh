#!/usr/bin/env bash
# Runs on the VM, from the release folder the workflow just unpacked:
#   OUTBOUND_HOME=/opt/outbound bash /opt/outbound/releases/<sha>/deploy/remote-deploy.sh <sha>
#
# Builds the image here, switches `current` to this release, starts migrate -> api + worker, and
# waits for /api/health. If anything fails it switches back to the previous release and restarts
# that, then exits non-zero. It only ever touches the compose project `outbound`, so the other
# application on the VM is left alone.
#
# OUTBOUND_COMPOSE_EXTRA names one more compose file inside the release (deploy/local-test.sh
# uses it to add a local Postgres and https proxy). It is unset on the VM.
set -euo pipefail

RELEASE="${1:?usage: remote-deploy.sh <release-sha>}"
OUTBOUND_HOME="${OUTBOUND_HOME:-/opt/outbound}"
KEEP_RELEASES="${KEEP_RELEASES:-5}"
PROJECT=outbound
RELEASES="$OUTBOUND_HOME/releases"

# Optional, non-secret settings kept on the VM, such as OUTBOUND_PORT.
# A port passed by the caller (the workflow's `port` input) wins over the file.
port_from_caller="${OUTBOUND_PORT:-}"
if [[ -f "$OUTBOUND_HOME/settings.env" ]]; then
  set -a
  # shellcheck source=/dev/null
  source "$OUTBOUND_HOME/settings.env"
  set +a
fi
OUTBOUND_PORT="${port_from_caller:-${OUTBOUND_PORT:-8010}}"
export OUTBOUND_HOME OUTBOUND_PORT

say() { printf '==> %s\n' "$*"; }
die() { printf 'error: %s\n' "$*" >&2; exit 1; }

compose() { # compose <release> <args...>
  local release="$1"
  shift
  local files=(-f "$RELEASES/$release/deploy/compose.yml")
  if [[ -n "${OUTBOUND_COMPOSE_EXTRA:-}" ]]; then
    files+=(-f "$RELEASES/$release/$OUTBOUND_COMPOSE_EXTRA")
  fi
  RELEASE="$release" docker compose -p "$PROJECT" "${files[@]}" "$@"
}

healthy() {
  local url="http://127.0.0.1:$OUTBOUND_PORT/api/health"
  for _ in $(seq 1 30); do
    if curl -fsS --max-time 3 "$url" >/dev/null 2>&1; then
      return 0
    fi
    sleep 2
  done
  return 1
}

# ---- preflight -------------------------------------------------------------------------------
command -v docker >/dev/null || die "docker is not installed"
docker compose version >/dev/null 2>&1 || die "the docker compose plugin is not installed"
command -v curl >/dev/null || die "curl is not installed"
[[ -d "$RELEASES/$RELEASE" ]] || die "release $RELEASE is not unpacked in $RELEASES"
[[ -s "$OUTBOUND_HOME/doppler.env" ]] || die "$OUTBOUND_HOME/doppler.env is missing (DOPPLER_TOKEN)"

# The migrate container uses its own Doppler token (the tables' owner) when one is provided.
if [[ -s "$OUTBOUND_HOME/doppler-migrate.env" ]]; then
  export MIGRATE_ENV_FILE=doppler-migrate.env
fi

# A Cloudflare Tunnel token on the VM turns on the `tunnel` service (no port needs to be opened).
if [[ -s "$OUTBOUND_HOME/tunnel.env" ]]; then
  export COMPOSE_PROFILES="${COMPOSE_PROFILES:+$COMPOSE_PROFILES,}tunnel"
fi

previous=""
if [[ -L "$OUTBOUND_HOME/current" ]]; then
  previous="$(basename "$(readlink "$OUTBOUND_HOME/current")")"
fi

# ---- nothing to do when this release is already live and well ---------------------------------
# A second deploy of the same commit would only restart the api and worker for nothing. Set
# OUTBOUND_FORCE=1 (the workflow's `force` input) to redeploy anyway, e.g. after a secret changed.
if [[ "$previous" == "$RELEASE" && "${OUTBOUND_FORCE:-}" != "1" ]]; then
  if curl -fsS --max-time 3 "http://127.0.0.1:$OUTBOUND_PORT/api/health" >/dev/null 2>&1 \
    && [[ -n "$(compose "$RELEASE" ps --status running --quiet worker)" ]]; then
    say "$RELEASE is already live and healthy; nothing to do (force to redeploy)"
    exit 0
  fi
  say "$RELEASE is current but not healthy; deploying it again"
fi

# ---- build (the only heavy step; the image layers are cached, so a code change is quick) -----
say "building outbound:$RELEASE"
compose "$RELEASE" build api

# ---- switch and start --------------------------------------------------------------------------
rollback() {
  say "deploy of $RELEASE failed; recent logs:"
  compose "$RELEASE" logs --tail 100 migrate api worker || true
  if [[ -n "$previous" && "$previous" != "$RELEASE" && -d "$RELEASES/$previous" ]]; then
    say "rolling back to $previous"
    ln -sfn "$RELEASES/$previous" "$OUTBOUND_HOME/current"
    # Migrations are not undone: they are written to be additive, so the old code still runs.
    compose "$previous" up -d --remove-orphans || true  # the whole stack, as it was
    if healthy; then
      say "rolled back to $previous and it is healthy"
    else
      say "the rollback is not healthy either; look at: docker compose -p $PROJECT logs"
    fi
  else
    say "no earlier release to go back to; stopping $RELEASE"
    compose "$RELEASE" down || true  # keeps the doppler volume
    rm -f "$OUTBOUND_HOME/current"
  fi
  exit 1
}

say "starting $RELEASE (migrate, then api and worker)"
ln -sfn "$RELEASES/$RELEASE" "$OUTBOUND_HOME/current"
compose "$RELEASE" up -d --remove-orphans || rollback
healthy || rollback
# The worker has no HTTP port, so check that it is still running a few seconds after start.
sleep 5
[[ -n "$(compose "$RELEASE" ps --status running --quiet worker)" ]] || rollback
say "healthy on 127.0.0.1:$OUTBOUND_PORT"

# ---- tidy up: old release folders and their images, never anything else -----------------------
# Keeps this release, the previous one and the KEEP_RELEASES newest others, for quick rollbacks.
kept=0
# Release folders are named by commit, so listing them by time is safe (and works on macOS too).
# shellcheck disable=SC2012
while read -r release; do
  [[ "$release" == "$RELEASE" || "$release" == "$previous" ]] && continue
  if (( kept < KEEP_RELEASES )); then
    kept=$((kept + 1))
    continue
  fi
  rm -rf "${RELEASES:?}/$release"
  docker image rm "outbound:$release" >/dev/null 2>&1 || true
done < <(ls -1t "$RELEASES")
docker image prune -f --filter "label=com.docker.compose.project=$PROJECT" >/dev/null 2>&1 || true

say "deployed $RELEASE (previous: ${previous:-none})"
