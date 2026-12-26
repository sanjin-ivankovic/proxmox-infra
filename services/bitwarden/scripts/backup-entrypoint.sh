#!/bin/sh
set -eu

log() {
    echo "[$(date +'%Y-%m-%d %H:%M:%S')] $1"
}

# --- Install optional dependencies ---
if [ -n "${BACKUP_R2_BUCKET:-}" ] && [ -n "${BACKUP_R2_ENDPOINT:-}" ]; then
    log "R2 configured — installing aws-cli and age..."
    apk add --no-cache --quiet aws-cli age
    log "aws-cli and age installed."
fi

# --- Write cron schedule ---
# The values come from the stack environment (komodo/stacks.toml). An empty one
# stops the container here instead of leaving a scheduler that never runs.
CRON_SCHEDULE="${BACKUP_CRON_SCHEDULE:?}"
: "${LOCAL_RETENTION:?}" "${BACKUP_R2_RETENTION:?}"

# crond starts each job with an empty environment. The job sources ENV_FILE,
# written by `export -p`, which quotes every value for the shell, so no
# secret lands in the crontab or on the job's command line.
ENV_FILE=/run/backup.env
mkdir -p /run
(umask 077 && export -p > "${ENV_FILE}")

# Output goes to PID 1's stdout, the container log, so Alloy ships every run
# to Loki; a file inside the container is lost on each restart.
cat > /etc/crontabs/root <<EOF
${CRON_SCHEDULE} . ${ENV_FILE} && /scripts/backup.sh > /proc/1/fd/1 2>&1
EOF

log "Backup scheduler started."
log "  Schedule: ${CRON_SCHEDULE}"
log "  Local retention: ${LOCAL_RETENTION} backups"
[ -n "${BACKUP_R2_BUCKET:-}" ] && log "  R2 bucket: ${BACKUP_R2_BUCKET} (${BACKUP_R2_RETENTION} days)"

# --- Optional: run backup on startup ---
if [ "${BACKUP_ON_STARTUP:-false}" = "true" ]; then
    log "Running initial backup on startup..."
    /scripts/backup.sh
fi

# --- Start cron in foreground ---
exec crond -f -l 2
