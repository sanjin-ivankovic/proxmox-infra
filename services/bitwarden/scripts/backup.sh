#!/bin/sh
set -eu

BACKUP_DIR="/backups"
TIMESTAMP=$(date +'%Y%m%d_%H%M%S')
BACKUP_PATH="${BACKUP_DIR}/${TIMESTAMP}"
AGE_RECIPIENTS="$(dirname "$0")/age-recipients.txt"
UPLOAD_DIR="$(mktemp -d)"

log() {
    echo "[$(date +'%Y-%m-%d %H:%M:%S')] $1"
}

# A failure before the local copy is complete removes the partial run
# directory. Once it is complete, a failed offsite step keeps it and exits
# non-zero without writing COMPLETE_MARKER, the file the HostBackupStale alert
# (monitoring_agent_backup_ages in host_vars/bitwarden.yml) looks for.
COMPLETE_MARKER="backup-complete"
STAGE=local

on_exit() {
    rc=$?
    rm -rf "${UPLOAD_DIR}"
    [ "${rc}" -eq 0 ] && return 0
    if [ "${STAGE}" = local ]; then
        log "ERROR: Local backup failed (exit ${rc}). Removing ${BACKUP_PATH}..."
        rm -rf "${BACKUP_PATH}"
    else
        log "ERROR: Offsite step failed (exit ${rc}). Local backup kept at ${BACKUP_PATH}."
    fi
}

trap on_exit EXIT

mkdir -p "${BACKUP_PATH}"

# --- 1. Database backup (consistent via pg_dump) ---
log "Starting PostgreSQL backup..."
PGPASSWORD="${BW_DB_PASSWORD}" pg_dump \
    -h "${BW_DB_SERVER}" \
    -U "${BW_DB_USERNAME}" \
    -d "${BW_DB_DATABASE}" \
    --format=custom \
    --file="${BACKUP_PATH}/bitwarden_vault.dump"

log "Database backup complete."

# --- 2. File backup (config, attachments, data protection keys) ---
log "Starting file backup..."
tar -czf "${BACKUP_PATH}/bitwarden_data.tar.gz" \
    -C /etc/bitwarden .

log "File backup complete."

# --- 3. Checksums for integrity verification ---
cd "${BACKUP_PATH}"
sha256sum bitwarden_vault.dump bitwarden_data.tar.gz > checksums.sha256

BACKUP_SIZE=$(du -sh "${BACKUP_PATH}" | cut -f1)
log "Local backup complete: ${BACKUP_PATH} (${BACKUP_SIZE})"
STAGE=offsite

# --- 4. R2 offsite backup (if configured) ---
if [ -n "${BACKUP_R2_BUCKET:-}" ] && [ -n "${BACKUP_R2_ENDPOINT:-}" ]; then
    log "Uploading to Cloudflare R2: s3://${BACKUP_R2_BUCKET}/${TIMESTAMP}/..."

    # Only encrypted files leave the host. The private key is not on this host:
    # a restore needs the copy kept outside Bitwarden. checksums.sha256 covers
    # the decrypted files.
    for file in bitwarden_vault.dump bitwarden_data.tar.gz; do
        age -R "${AGE_RECIPIENTS}" -o "${UPLOAD_DIR}/${file}.age" "${BACKUP_PATH}/${file}"
    done
    cp "${BACKUP_PATH}/checksums.sha256" "${UPLOAD_DIR}/"

    aws s3 cp "${UPLOAD_DIR}/" "s3://${BACKUP_R2_BUCKET}/${TIMESTAMP}/" \
        --recursive --endpoint-url "${BACKUP_R2_ENDPOINT}"

    log "R2 upload complete."

    # Clean old R2 backups
    CUTOFF_EPOCH=$(($(date +%s) - BACKUP_R2_RETENTION * 86400))
    CUTOFF_DATE=$(date -d "@${CUTOFF_EPOCH}" +'%Y%m%d')
    log "Cleaning R2 backups older than ${BACKUP_R2_RETENTION} days (before ${CUTOFF_DATE})..."

    aws s3 ls "s3://${BACKUP_R2_BUCKET}/" --endpoint-url "${BACKUP_R2_ENDPOINT}" | \
        awk '{print $NF}' | tr -d '/' | while read -r prefix; do
            BACKUP_DATE=$(echo "${prefix}" | cut -c1-8)
            if [ "${BACKUP_DATE}" -lt "${CUTOFF_DATE}" ] 2>/dev/null; then
                log "  Removing old R2 backup: ${prefix}"
                aws s3 rm "s3://${BACKUP_R2_BUCKET}/${prefix}/" \
                    --recursive --endpoint-url "${BACKUP_R2_ENDPOINT}"
            fi
        done

    log "R2 cleanup complete."
else
    log "R2 not configured — skipping offsite backup."
fi

# --- 5. Clean old local backups ---
log "Cleaning local backups (keeping last ${LOCAL_RETENTION})..."
# shellcheck disable=SC2012 # ls is safe here — directory names are controlled timestamps (YYYYMMDD_HHMMSS)
ls -dt "${BACKUP_DIR}"/[0-9]* 2>/dev/null | tail -n +$((LOCAL_RETENTION + 1)) | xargs -r rm -rf

touch "${BACKUP_PATH}/${COMPLETE_MARKER}"
log "Backup job finished successfully."
