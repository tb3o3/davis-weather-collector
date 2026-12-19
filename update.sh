#!/usr/bin/env bash
set -Eeuo pipefail
umask 077

APP_NAME="davis-weather-collector"
APP_DIR="${DWC_APP_DIR:-/opt/${APP_NAME}}"
SERVICE_NAME="${APP_NAME}.service"
REPOSITORY="tb3o3/davis-weather-collector"
API_URL="https://api.github.com/repos/${REPOSITORY}/releases/latest"
BACKUP_DIR="${DWC_BACKUP_DIR:-/var/backups/${APP_NAME}}"
SYSTEMD_UNIT_FILE="${DWC_SYSTEMD_UNIT_FILE:-/etc/systemd/system/${SERVICE_NAME}}"
UPDATER_FILE="${DWC_UPDATER_FILE:-/usr/local/sbin/${APP_NAME}}"
UPDATE_DIR="${DWC_UPDATE_DIR:-/var/tmp/${APP_NAME}-updates}"
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"

RELEASE_WORK_DIR=""
RELEASE_SOURCE_DIR=""
STAGED_APP_DIR=""
STAGED_UNIT_FILE=""
STAGED_UPDATER_FILE=""
BACKUP_ARCHIVE=""
PREVIOUS_APP_DIR=""

TEMP_PATHS=()
PRESERVE_TEMP=0

log() {
    printf '[%s] %s\n' "${APP_NAME}" "$*"
}

warn() {
    printf '[%s] ATTENZIONE: %s\n' "${APP_NAME}" "$*" >&2
}

fail() {
    printf 'ERRORE: %s\n' "$*" >&2
    exit 1
}

cleanup() {
    local path
    if (( PRESERVE_TEMP == 1 )); then
        warn "Directory temporanee conservate per il recupero manuale."
        return
    fi
    for path in "${TEMP_PATHS[@]:-}"; do
        if [[ -n "${path}" ]]; then
            rm -rf -- "${path}" 2>/dev/null || true
        fi
    done
}

trap cleanup EXIT

register_temp() {
    TEMP_PATHS+=("$1")
}

ensure_service_active_after_abort() {
    local was_active="$1"
    local attempt

    (( was_active == 1 )) || return 0

    if systemctl is-active --quiet "${SERVICE_NAME}"; then
        log "Il servizio risulta già attivo."
        return 0
    fi

    log "Tentativo di ripristino dello stato attivo del servizio..."

    if ! systemctl start "${SERVICE_NAME}"; then
        PRESERVE_TEMP=1
        warn "Impossibile avviare il servizio durante il ripristino."
    fi

    for ((attempt = 1; attempt <= 30; attempt++)); do
        if systemctl is-active --quiet "${SERVICE_NAME}"; then
            log "Servizio ripristinato correttamente."
            return 0
        fi

        sleep 1
    done

    PRESERVE_TEMP=1
    return 1
}

require_root() {
    [[ "${EUID}" -eq 0 ]] || fail "Esegui questo comando come root (sudo)."
}

acquire_lock() {
    require_root
    command -v flock >/dev/null 2>&1 || fail "flock non disponibile."
    install -d -m 0755 /run/lock
    exec 9>"/run/lock/${APP_NAME}-updater.lock"
    flock -n 9 || fail "Un'altra operazione di aggiornamento o ripristino è già in corso."
}

get_local_version() {
    local version_file="${APP_DIR}/VERSION"

    # Consente di provare lo script direttamente nel repository di sviluppo.
    if [[ ! -f "${version_file}" && -f "${SCRIPT_DIR}/VERSION" ]]; then
        version_file="${SCRIPT_DIR}/VERSION"
    fi

    if [[ -f "${version_file}" ]]; then
        tr -d '[:space:]' < "${version_file}"
    else
        printf 'non installato\n'
    fi
}

get_latest_release() {
    local response

    command -v curl >/dev/null 2>&1 || fail "curl non disponibile."
    command -v python3 >/dev/null 2>&1 || fail "Python 3 non disponibile."

    response="$(curl \
        --fail \
        --silent \
        --show-error \
        --location \
        --proto '=https' \
        --tlsv1.2 \
        --connect-timeout 10 \
        --max-time 30 \
        --header "Accept: application/vnd.github+json" \
        --header "X-GitHub-Api-Version: 2022-11-28" \
        --user-agent "${APP_NAME}-updater" \
        "${API_URL}")" ||
        fail "Impossibile contattare GitHub o recuperare l'ultima release."

    python3 -c '
import json
import re
import sys

try:
    release = json.load(sys.stdin)
except Exception:
    print("ERRORE: risposta GitHub non valida.", file=sys.stderr)
    sys.exit(1)

tag = release.get("tag_name", "")
published = release.get("published_at") or "non disponibile"
url = release.get("html_url") or ""
tarball_url = release.get("tarball_url") or ""

if release.get("draft") or release.get("prerelease"):
    print("ERRORE: la release non è stabile.", file=sys.stderr)
    sys.exit(1)

if not re.fullmatch(r"v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)", tag):
    print("ERRORE: formato del tag non valido.", file=sys.stderr)
    sys.exit(1)

expected_url = f"https://github.com/tb3o3/davis-weather-collector/releases/tag/{tag}"
expected_tarball = f"https://api.github.com/repos/tb3o3/davis-weather-collector/tarball/{tag}"

if url != expected_url or tarball_url != expected_tarball:
    print("ERRORE: URL della release o dell archivio non valido.", file=sys.stderr)
    sys.exit(1)

print(tag)
print(published)
print(url)
print(tarball_url)
' <<< "${response}"
}

version_greater() {
    python3 - "$1" "$2" <<'PY'
import re
import sys

def parse_version(value):
    if not re.fullmatch(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)", value):
        raise ValueError(f"Versione non valida: {value}")
    return tuple(map(int, value.split(".")))

try:
    sys.exit(0 if parse_version(sys.argv[1]) > parse_version(sys.argv[2]) else 1)
except ValueError as error:
    print(f"ERRORE: {error}", file=sys.stderr)
    sys.exit(2)
PY
}

read_release_data() {
    local data="$1"
    LATEST_TAG="$(sed -n '1p' <<< "${data}")"
    LATEST_PUBLISHED="$(sed -n '2p' <<< "${data}")"
    LATEST_URL="$(sed -n '3p' <<< "${data}")"
    LATEST_TARBALL_URL="$(sed -n '4p' <<< "${data}")"
    LATEST_VERSION="${LATEST_TAG#v}"

    [[ -n "${LATEST_TAG}" && -n "${LATEST_TARBALL_URL}" ]] ||
        fail "Dati della release incompleti."
}

show_release_status() {
    local local_version="$1"

    printf '\n===== VERIFICA AGGIORNAMENTI =====\n'
    printf 'Versione locale:       %s\n' "${local_version}"
    printf 'Ultima release:        %s\n' "${LATEST_TAG}"
    printf 'Pubblicata il:          %s\n' "${LATEST_PUBLISHED}"
    printf 'Release GitHub:         %s\n' "${LATEST_URL}"
    printf 'Archivio sorgente:      %s\n' "${LATEST_TARBALL_URL}"
}

check_update() {
    local local_version
    local release_data

    local_version="$(get_local_version)"
    if [[ "${local_version}" != "non installato" ]] &&
       ! [[ "${local_version}" =~ ^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$ ]]; then
        fail "Versione locale non valida: ${local_version}"
    fi

    log "Controllo delle release GitHub..."
    release_data="$(get_latest_release)"
    read_release_data "${release_data}"
    show_release_status "${local_version}"

    if [[ "${local_version}" == "non installato" ]]; then
        log "Installazione locale non rilevata."
    elif [[ "${local_version}" == "${LATEST_VERSION}" ]]; then
        log "L'installazione è già aggiornata."
    elif version_greater "${LATEST_VERSION}" "${local_version}"; then
        log "È disponibile una nuova versione."
    elif version_greater "${local_version}" "${LATEST_VERSION}"; then
        log "La versione locale è successiva all'ultima release."
    else
        fail "Impossibile confrontare le versioni."
    fi

    log "Modalità di sola verifica: nessun file modificato."
}

create_backup() {
    local version
    local timestamp
    local archive
    local temp_archive
    local temp_checksum
    local staging
    local listing

    require_root

    [[ -d "${APP_DIR}" ]] || fail "Directory applicativa non trovata: ${APP_DIR}"
    [[ -f "${APP_DIR}/VERSION" ]] || fail "File VERSION non trovato."
    [[ -f "${APP_DIR}/app/config/config.yaml" ]] ||
        fail "Configurazione locale non trovata."
    [[ -f "${SYSTEMD_UNIT_FILE}" ]] ||
        fail "File systemd non trovato: ${SYSTEMD_UNIT_FILE}"

    version="$(tr -d '[:space:]' < "${APP_DIR}/VERSION")"
    [[ "${version}" =~ ^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$ ]] ||
        fail "Versione locale non valida: ${version}"

    for command_name in tar gzip sha256sum find cp install; do
        command -v "${command_name}" >/dev/null 2>&1 ||
            fail "Comando richiesto non disponibile: ${command_name}"
    done

    install -d -m 0700 "${BACKUP_DIR}"
    staging="$(mktemp -d "${BACKUP_DIR}/.staging.XXXXXX")"
    register_temp "${staging}"

    timestamp="$(date -u +%Y%m%d-%H%M%S)"
    archive="${BACKUP_DIR}/${APP_NAME}-${version}-${timestamp}.tar.gz"
    while [[ -e "${archive}" || -e "${archive}.sha256" ]]; do
        sleep 1
        timestamp="$(date -u +%Y%m%d-%H%M%S)"
        archive="${BACKUP_DIR}/${APP_NAME}-${version}-${timestamp}.tar.gz"
    done

    temp_archive="${archive}.tmp.$$"
    temp_checksum="${temp_archive}.sha256"
    register_temp "${temp_archive}"
    register_temp "${temp_checksum}"

    install -d "${staging}/opt/${APP_NAME}" \
               "${staging}/etc/systemd/system" \
               "${staging}/backup"

    log "Copia dell'applicazione e della configurazione..."
    cp -a "${APP_DIR}/." "${staging}/opt/${APP_NAME}/"

    find "${staging}/opt/${APP_NAME}" \
        -type d \( \
            -name ".venv" -o \
            -name "__pycache__" -o \
            -name ".pytest_cache" -o \
            -name ".git" \
        \) -prune -exec rm -rf {} +

    find "${staging}/opt/${APP_NAME}" \
        -type f \( -name "*.pyc" -o -name "*.pyo" \) -delete

    cp -a "${SYSTEMD_UNIT_FILE}" \
        "${staging}/etc/systemd/system/${SERVICE_NAME}"

    cat > "${staging}/backup/metadati.txt" <<EOF
Applicazione: ${APP_NAME}
Versione: ${version}
Data UTC: $(date -u --iso-8601=seconds)
Directory applicativa: ${APP_DIR}
Servizio systemd: ${SYSTEMD_UNIT_FILE}
Formato: tar.gz
EOF

    log "Creazione dell'archivio di backup..."
    tar -czf "${temp_archive}" -C "${staging}" opt etc backup ||
        fail "Creazione dell'archivio non riuscita."

    [[ -s "${temp_archive}" ]] || fail "Archivio di backup vuoto."

    listing="${staging}/elenco-archivio.txt"
    tar -tzf "${temp_archive}" > "${listing}" ||
        fail "Verifica dell'archivio TAR non riuscita."

    for required_path in \
        "opt/${APP_NAME}/VERSION" \
        "opt/${APP_NAME}/app/config/config.yaml" \
        "etc/systemd/system/${SERVICE_NAME}" \
        "backup/metadati.txt"; do
        grep -Fqx -- "${required_path}" "${listing}" ||
            fail "File richiesto assente dal backup: ${required_path}"
    done

    sha256sum "${temp_archive}" |
        awk -v name="$(basename "${archive}")" '{print $1 "  " name}' \
        > "${temp_checksum}" ||
        fail "Creazione del checksum non riuscita."

    mv -- "${temp_archive}" "${archive}" ||
        fail "Impossibile finalizzare l'archivio di backup."
    mv -- "${temp_checksum}" "${archive}.sha256" ||
        fail "Impossibile finalizzare il checksum del backup."

    BACKUP_ARCHIVE="${archive}"

    log "Backup completato."
    printf 'Archivio: %s\n' "${BACKUP_ARCHIVE}"
    printf 'SHA-256: %s\n' "${BACKUP_ARCHIVE}.sha256"
    printf 'Versione: %s\n' "${version}"
}

prune_backups() {
    local protected_one="${1:-}"
    local protected_two="${2:-}"
    local archive filename stem timestamp entry
    local removed=0
    local kept=0
    local regular_kept=0
    local protected_count=0
    local regular_keep=5
    local -a entries=()
    local -a sorted_entries=()

    [[ -d "${BACKUP_DIR}" ]] || return 0

    while IFS= read -r -d '' archive; do
        filename="${archive##*/}"
        stem="${filename%.tar.gz}"
        timestamp="${stem: -15}"
        [[ "${timestamp}" =~ ^[0-9]{8}-[0-9]{6}$ ]] || continue
        entries+=("${timestamp}|${archive}")
    done < <(
        find "${BACKUP_DIR}" -maxdepth 1 -type f \
            -name "${APP_NAME}-*.tar.gz" -print0
    )

    for entry in "${entries[@]}"; do
        archive="${entry#*|}"
        if [[ -n "${protected_one}" && "${archive}" == "${protected_one}" ]]; then
            protected_count=$((protected_count + 1))
        elif [[ -n "${protected_two}" && "${archive}" == "${protected_two}" ]]; then
            protected_count=$((protected_count + 1))
        fi
    done

    if [[ -n "${protected_one}" && "${protected_count}" -lt 1 ]]; then
        fail "Backup da conservare non trovato: ${protected_one}"
    fi
    if [[ -n "${protected_two}" && "${protected_count}" -lt 2 ]]; then
        fail "Secondo backup da conservare non trovato: ${protected_two}"
    fi

    if (( ${#entries[@]} <= 5 )); then
        log "Backup presenti: ${#entries[@]}. Nessuna rotazione necessaria."
        return 0
    fi

    regular_keep=$((5 - protected_count))
    mapfile -t sorted_entries < <(printf '%s\n' "${entries[@]}" | sort -r)

    for entry in "${sorted_entries[@]}"; do
        archive="${entry#*|}"

        if [[ ( -n "${protected_one}" && "${archive}" == "${protected_one}" ) ||
              ( -n "${protected_two}" && "${archive}" == "${protected_two}" ) ]]; then
            kept=$((kept + 1))
            continue
        fi

        if (( regular_kept < regular_keep )); then
            regular_kept=$((regular_kept + 1))
            kept=$((kept + 1))
            continue
        fi

        log "Elimino backup obsoleto: ${archive##*/}"
        rm -f -- "${archive}" "${archive}.sha256" ||
            fail "Impossibile eliminare il backup: ${archive}"
        removed=$((removed + 1))
    done

    log "Rotazione completata. Backup eliminati: ${removed}; conservati: ${kept}."
}

download_release() {
    local tag="$1"
    local tarball_url="$2"
    local archive
    local listing
    local source_dir

    [[ "${tag}" =~ ^v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$ ]] ||
        fail "Tag della release non valido: ${tag}"
    [[ "${tarball_url}" == "https://api.github.com/repos/${REPOSITORY}/tarball/${tag}" ]] ||
        fail "URL dell'archivio GitHub non valido."

    command -v curl >/dev/null 2>&1 || fail "curl non disponibile."
    command -v tar >/dev/null 2>&1 || fail "tar non disponibile."
    command -v python3 >/dev/null 2>&1 || fail "Python 3 non disponibile."

    install -d -m 0700 "${UPDATE_DIR}"
    RELEASE_WORK_DIR="$(mktemp -d "${UPDATE_DIR}/${APP_NAME}-${tag}.XXXXXX")"
    register_temp "${RELEASE_WORK_DIR}"

    archive="${RELEASE_WORK_DIR}/release.tar.gz"
    listing="${RELEASE_WORK_DIR}/archivio.txt"
    source_dir="${RELEASE_WORK_DIR}/sorgenti"
    install -d -m 0700 "${source_dir}"

    log "Download della release ${tag} da GitHub..."
    curl \
        --fail --location --silent --show-error \
        --proto '=https' --tlsv1.2 \
        --retry 2 --retry-delay 2 \
        --connect-timeout 10 --max-time 180 \
        --header "Accept: application/vnd.github+json" \
        --user-agent "${APP_NAME}-updater" \
        --output "${archive}" "${tarball_url}" ||
        fail "Download della release non riuscito."

    [[ -s "${archive}" ]] || fail "Archivio scaricato vuoto."

    log "Verifica della struttura e dei percorsi dell'archivio..."
    if ! python3 - "${archive}" <<'PY'
import sys
import tarfile
from pathlib import PurePosixPath

archive = sys.argv[1]
roots = set()

try:
    with tarfile.open(archive, "r:gz") as tf:
        members = tf.getmembers()
        if not members:
            raise ValueError("archivio vuoto")

        for member in members:
            path = PurePosixPath(member.name)
            if path.is_absolute() or ".." in path.parts:
                raise ValueError(f"percorso non sicuro: {member.name}")
            if not path.parts:
                raise ValueError("percorso vuoto")
            if not (member.isdir() or member.isfile()):
                raise ValueError(f"tipo di elemento non ammesso: {member.name}")
            if len(path.parts) == 1 and not member.isdir():
                raise ValueError(f"file fuori dalla directory principale: {member.name}")
            roots.add(path.parts[0])

        if len(roots) != 1:
            raise ValueError("l'archivio non contiene una sola directory principale")
except Exception as error:
    print(f"Archivio non valido: {error}", file=sys.stderr)
    sys.exit(1)
PY
    then
        fail "Archivio GitHub non valido o non sicuro."
    fi

    tar -tzf "${archive}" > "${listing}" ||
        fail "Impossibile leggere l'elenco dell'archivio."

    log "Estrazione dei sorgenti..."
    tar -xzf "${archive}" \
        --no-same-owner --no-same-permissions \
        --strip-components=1 -C "${source_dir}" ||
        fail "Estrazione della release non riuscita."

    for required_path in \
        "VERSION" \
        "update.sh" \
        "requirements.lock" \
        "app/collector/service.py" \
        "app/config/config.yaml.example" \
        "deploy/${SERVICE_NAME}"; do
        [[ -f "${source_dir}/${required_path}" ]] ||
            fail "File richiesto assente nella release: ${required_path}"
    done

    local expected_version downloaded_version
    expected_version="${tag#v}"
    downloaded_version="$(tr -d '[:space:]' < "${source_dir}/VERSION")"
    [[ "${downloaded_version}" == "${expected_version}" ]] ||
        fail "Versione nei sorgenti (${downloaded_version}) diversa dal tag (${tag})."

    RELEASE_SOURCE_DIR="${source_dir}"
    log "Release ${tag} scaricata e verificata."
    log "Sorgenti disponibili in: ${RELEASE_SOURCE_DIR}"
}


build_staged_application() {
    local source_dir="$1"
    local config_source="${2:-}"
    local app_parent
    local config_target

    [[ -d "${source_dir}" ]] || fail "Directory sorgente non trovata: ${source_dir}"
    [[ -f "${source_dir}/VERSION" ]] || fail "VERSION mancante nei sorgenti."
    [[ -f "${source_dir}/requirements.lock" ]] || fail "requirements.lock mancante."
    [[ -f "${source_dir}/app/config/config.yaml.example" ]] ||
        fail "Configurazione di esempio mancante."
    id "${SERVICE_USER}" >/dev/null 2>&1 ||
        fail "Utente di servizio non trovato: ${SERVICE_USER}"

    getent group "${SERVICE_GROUP}" >/dev/null 2>&1 ||
        fail "Gruppo di servizio non trovato: ${SERVICE_GROUP}"

    command -v runuser >/dev/null 2>&1 ||
        fail "Comando runuser non disponibile."

    app_parent="$(dirname -- "${APP_DIR}")"
    [[ -d "${app_parent}" ]] || fail "Directory superiore dell'applicazione inesistente."

    STAGED_APP_DIR="$(mktemp -d "${app_parent}/.${APP_NAME}-staging.XXXXXX")"
    register_temp "${STAGED_APP_DIR}"

    log "Copia dei sorgenti nella directory temporanea..."
    cp -a "${source_dir}/." "${STAGED_APP_DIR}/" ||
        fail "Copia dei sorgenti non riuscita."

    # L'updater è installato separatamente in /usr/local/sbin.
    rm -f -- "${STAGED_APP_DIR}/update.sh"

    rm -rf -- \
        "${STAGED_APP_DIR}/.git" \
        "${STAGED_APP_DIR}/.venv" \
        "${STAGED_APP_DIR}/tests" \
        "${STAGED_APP_DIR}/.pytest_cache"

    find "${STAGED_APP_DIR}" -type d -name "__pycache__" -prune -exec rm -rf {} +
    find "${STAGED_APP_DIR}" -type f \( -name "*.pyc" -o -name "*.pyo" \) -delete

    config_target="${STAGED_APP_DIR}/app/config/config.yaml"

    if [[ -n "${config_source}" ]]; then
        [[ -f "${config_source}" && ! -L "${config_source}" ]] ||
            fail "Configurazione da ripristinare non valida."

        rm -f -- "${config_target}"
        install -m 0640 "${config_source}" "${config_target}" ||
            fail "Copia della configurazione non riuscita."
    else
        [[ -f "${config_target}" ]] ||
            fail "Configurazione non presente nei file del backup."
    fi

    log "Creazione del virtual environment..."
    python3 -m venv "${STAGED_APP_DIR}/.venv" ||
        fail "Creazione del virtual environment non riuscita."

    log "Installazione delle dipendenze bloccate..."
    "${STAGED_APP_DIR}/.venv/bin/python" -m pip install \
        --disable-pip-version-check --no-input --no-cache-dir \
        -r "${STAGED_APP_DIR}/requirements.lock" ||
        fail "Installazione delle dipendenze non riuscita."

    "${STAGED_APP_DIR}/.venv/bin/python" -m pip check ||
        fail "Verifica delle dipendenze non riuscita."

    log "Compilazione dei moduli Python..."
    "${STAGED_APP_DIR}/.venv/bin/python" -m compileall -q "${STAGED_APP_DIR}/app" ||
        fail "Compilazione dei moduli Python non riuscita."

    log "Impostazione proprietà e permessi..."
    chown -R "root:${SERVICE_GROUP}" "${STAGED_APP_DIR}" ||
        fail "Assegnazione della proprietà dei file non riuscita."

    find "${STAGED_APP_DIR}" -type d -exec chmod 0750 {} + ||
        fail "Impostazione dei permessi delle directory non riuscita."

    find "${STAGED_APP_DIR}" -type f ! -perm /111 -exec chmod 0640 {} + ||
        fail "Impostazione dei permessi dei file non riuscita."

    find "${STAGED_APP_DIR}" -type f -perm /111 -exec chmod 0750 {} + ||
        fail "Impostazione dei permessi degli eseguibili non riuscita."

    # La configurazione è leggibile da root e dal gruppo del servizio.
    chmod 0640 "${config_target}" ||
        fail "Impostazione dei permessi della configurazione non riuscita."

    log "Verifica degli import con l'utente del servizio..."
    (
        cd "${STAGED_APP_DIR}"

        runuser -u "${SERVICE_USER}" -- \
            env PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="${STAGED_APP_DIR}" \
            "${STAGED_APP_DIR}/.venv/bin/python" -c '
import app.collector.connection
import app.collector.crc
import app.collector.loop2
import app.collector.main
import app.collector.sensors
import app.collector.service
import app.config.loader
import app.mqtt.publisher
import yaml
import paho.mqtt.client
print("Import dei moduli completato.")
'
    ) || fail "Verifica degli import con l'utente del servizio non riuscita."

    log "Applicazione temporanea preparata: ${STAGED_APP_DIR}"
}

prepare_staged_updater() {
    local source_file="$1"
    local updater_dir

    [[ -f "${source_file}" ]] ||
        fail "Updater della release non trovato: ${source_file}"

    updater_dir="$(dirname -- "${UPDATER_FILE}")"

    install -d -o root -g root -m 0755 "${updater_dir}" ||
        fail "Impossibile preparare la directory dell'updater."

    STAGED_UPDATER_FILE="$(mktemp "${updater_dir}/.${APP_NAME}-updater.XXXXXX")" ||
        fail "Impossibile creare il file temporaneo dell'updater."

    register_temp "${STAGED_UPDATER_FILE}"

    install -o root -g root -m 0755 "${source_file}" "${STAGED_UPDATER_FILE}" ||
        fail "Preparazione del nuovo updater non riuscita."

    bash -n "${STAGED_UPDATER_FILE}" ||
        fail "Il nuovo updater contiene errori di sintassi."

    [[ -x "${STAGED_UPDATER_FILE}" ]] ||
        fail "Il nuovo updater non risulta eseguibile."

    log "Nuovo updater preparato e verificato."
}

prepare_staged_unit() {
    local source_unit="$1"
    local staged_app="$2"
    local destination_dir="$3"
    local validation_unit
    local staged_python

    [[ -f "${source_unit}" ]] || fail "Unità systemd sorgente non trovata."
    command -v systemd-analyze >/dev/null 2>&1 ||
        fail "systemd-analyze non disponibile."

    staged_python="${staged_app}/.venv/bin/python"
    [[ -x "${staged_python}" ]] || fail "Python dell'ambiente temporaneo non eseguibile."

    install -d -m 0700 "${destination_dir}"
    STAGED_UNIT_FILE="${destination_dir}/${SERVICE_NAME}"
    validation_unit="${destination_dir}/verifica-${SERVICE_NAME}"

    install -m 0644 "${source_unit}" "${STAGED_UNIT_FILE}" ||
        fail "Copia dell'unità systemd non riuscita."

    grep -q '^WorkingDirectory=' "${STAGED_UNIT_FILE}" ||
        fail "Direttiva WorkingDirectory assente nell'unità."
    grep -q '^ExecStart=' "${STAGED_UNIT_FILE}" ||
        fail "Direttiva ExecStart assente nell'unità."

    sed \
        -e "s|^WorkingDirectory=.*|WorkingDirectory=${staged_app}|" \
        -e "s|^ExecStart=[^[:space:]]*|ExecStart=${staged_python}|" \
        "${STAGED_UNIT_FILE}" > "${validation_unit}" ||
        fail "Preparazione dell'unità temporanea di verifica non riuscita."

    systemd-analyze verify "${validation_unit}" ||
        fail "Verifica dell'unità systemd non riuscita."

    rm -f -- "${validation_unit}"
    log "Unità systemd preparata e verificata."
}

restore_transaction() {
    local previous_dir="$1"
    local failed_dir="$2"
    local old_unit="$3"
    local was_active="$4"

    local restore_failed=0
    local app_restored=0
    local unit_restored=0
    local reload_ok=0
    local unit_restore=""

    warn "Avvio del ripristino automatico..."

    if ! systemctl stop "${SERVICE_NAME}"; then
        warn "Impossibile arrestare il servizio: ripristino automatico interrotto."
        PRESERVE_TEMP=1
        warn "ERRORE CRITICO: verificare manualmente lo stato del servizio e delle directory."
        warn "Applicazione attiva: ${APP_DIR}"
        warn "Versione precedente: ${previous_dir}"
        warn "Nuova versione: ${failed_dir}"
        return 1
    fi

    # Sposta la nuova applicazione fuori dal percorso attivo.
    if [[ -e "${APP_DIR}" || -L "${APP_DIR}" ]]; then
        if [[ -e "${failed_dir}" || -L "${failed_dir}" ]]; then
            warn "Percorso temporaneo di recupero già esistente: ${failed_dir}"
            restore_failed=1
        elif mv -T -- "${APP_DIR}" "${failed_dir}"; then
            :
        else
            warn "Impossibile spostare la nuova applicazione fuori dal percorso attivo."
            restore_failed=1
        fi
    fi

    # Ripristina la precedente applicazione soltanto se il percorso
    # attivo è libero.
    if [[ -d "${previous_dir}" ]]; then
        if [[ -e "${APP_DIR}" || -L "${APP_DIR}" ]]; then
            warn "Il percorso applicativo è ancora occupato: impossibile ripristinare la versione precedente."
            restore_failed=1
        elif mv -T -- "${previous_dir}" "${APP_DIR}"; then
            app_restored=1
        else
            warn "Impossibile ripristinare la directory applicativa precedente."
            restore_failed=1
        fi
    else
        warn "Directory della versione precedente non trovata: ${previous_dir}"
        restore_failed=1
    fi

    # Ripristina l'unità systemd in modo atomico.
    if [[ -f "${old_unit}" ]]; then
        unit_restore="${SYSTEMD_UNIT_FILE}.restore.$$"

        if install -o root -g root -m 0644 "${old_unit}" "${unit_restore}" &&
           mv -fT -- "${unit_restore}" "${SYSTEMD_UNIT_FILE}"; then
            unit_restored=1
        else
            warn "Impossibile ripristinare l'unità systemd precedente."
            rm -f -- "${unit_restore}" || true
            restore_failed=1
        fi
    else
        warn "Copia dell'unità systemd precedente non trovata."
        restore_failed=1
    fi

    # Ricarica systemd soltanto dopo il ripristino dell'unità.
    if (( unit_restored == 1 )); then
        if systemctl daemon-reload; then
            reload_ok=1
        else
            warn "Ricaricamento della configurazione systemd non riuscito."
            restore_failed=1
        fi
    fi

    # Riavvia il servizio esclusivamente se applicazione e unità
    # precedenti sono state entrambe ripristinate.
    if (( was_active == 1 )); then
        if (( app_restored == 1 && unit_restored == 1 && reload_ok == 1 )); then
            if systemctl start "${SERVICE_NAME}"; then
                local attempt

                for attempt in {1..30}; do
                    systemctl is-active --quiet "${SERVICE_NAME}" && break
                    sleep 1
                done

                if ! systemctl is-active --quiet "${SERVICE_NAME}"; then
                    warn "Il servizio precedente non risulta attivo dopo il ripristino."
                    restore_failed=1
                fi
            else
                warn "Impossibile avviare il servizio precedente."
                restore_failed=1
            fi
        else
            warn "Servizio non riavviato: ripristino di applicazione o unità systemd incompleto."
            restore_failed=1
        fi
    fi

    if (( restore_failed == 0 )); then
        if [[ -e "${failed_dir}" || -L "${failed_dir}" ]]; then
            if ! rm -rf -- "${failed_dir}"; then
                warn "Versione precedente ripristinata, ma impossibile eliminare la directory temporanea: ${failed_dir}"
            fi
        fi

        log "Rollback automatico completato: versione precedente ripristinata."
        return 0
    fi

    PRESERVE_TEMP=1

    warn "ERRORE CRITICO: rollback incompleto."
    warn "Controllare manualmente:"
    warn "Applicazione attiva: ${APP_DIR}"
    warn "Versione precedente: ${previous_dir}"
    warn "Nuova versione: ${failed_dir}"
    warn "Unità systemd: ${SYSTEMD_UNIT_FILE}"

    return 1
}

activate_staged_application() {
    local staged_app="$1"
    local staged_unit="$2"
    local work_dir="$3"
    local was_active="$4"
    local staged_updater="${5:-}"

    local timestamp
    local old_unit
    local failed_dir
    local unit_temp
    local attempt

    [[ -d "${staged_app}" ]] || fail "Applicazione temporanea non trovata."
    [[ -f "${staged_unit}" ]] || fail "Unità systemd temporanea non trovata."
    [[ -d "${APP_DIR}" ]] || fail "Applicazione installata non trovata."
    [[ -f "${SYSTEMD_UNIT_FILE}" ]] || fail "Unità systemd installata non trovata."

    if [[ -n "${staged_updater}" ]]; then
        [[ -f "${staged_updater}" && -x "${staged_updater}" ]] ||
            fail "Nuovo updater temporaneo non valido."

        [[ -f "${UPDATER_FILE}" && ! -L "${UPDATER_FILE}" ]] ||
            fail "Updater installato non trovato o non valido."

        [[ "$(dirname -- "${staged_updater}")" == "$(dirname -- "${UPDATER_FILE}")" ]] ||
            fail "Updater temporaneo e destinazione non si trovano nella stessa directory."
    fi

    timestamp="$(date -u +%Y%m%d-%H%M%S)"
    PREVIOUS_APP_DIR="${APP_DIR}.previous-${timestamp}-$$"
    failed_dir="${APP_DIR}.failed-${timestamp}-$$"
    old_unit="${work_dir}/unita-precedente.service"
    unit_temp="${SYSTEMD_UNIT_FILE}.new.$$"
    register_temp "${unit_temp}"

    cp -a "${SYSTEMD_UNIT_FILE}" "${old_unit}" ||
        fail "Impossibile conservare temporaneamente l'unità systemd precedente."

    if (( was_active == 1 )); then
        log "Arresto del servizio prima dell'aggiornamento..."
        if ! systemctl stop "${SERVICE_NAME}"; then
            ensure_service_active_after_abort "${was_active}" ||
                fail "ERRORE CRITICO: impossibile ripristinare lo stato attivo del servizio dopo il fallimento dell'arresto."
            fail "Arresto del servizio non riuscito. Aggiornamento annullato."
        fi
    fi

    log "Conservazione della versione applicativa precedente..."
    if ! mv -T -- "${APP_DIR}" "${PREVIOUS_APP_DIR}"; then
        ensure_service_active_after_abort "${was_active}" ||
            fail "ERRORE CRITICO: impossibile ripristinare lo stato attivo del servizio dopo il fallimento dello spostamento."
        fail "Impossibile spostare l'applicazione precedente."
    fi

    log "Attivazione della nuova applicazione..."
    if ! mv -T -- "${staged_app}" "${APP_DIR}"; then
        restore_transaction "${PREVIOUS_APP_DIR}" "${failed_dir}" "${old_unit}" "${was_active}" ||
            fail "ERRORE CRITICO: attivazione fallita e rollback incompleto."
        fail "Attivazione della nuova applicazione non riuscita. Versione precedente ripristinata."
    fi

    log "Installazione della nuova unità systemd..."
    if ! install -m 0644 "${staged_unit}" "${unit_temp}" ||
       ! mv -f -- "${unit_temp}" "${SYSTEMD_UNIT_FILE}"; then
        restore_transaction "${PREVIOUS_APP_DIR}" "${failed_dir}" "${old_unit}" "${was_active}" ||
            fail "ERRORE CRITICO: aggiornamento fallito e rollback incompleto."
        fail "Installazione della nuova unità non riuscita. Versione precedente ripristinata."
    fi

    if ! systemctl daemon-reload; then
        restore_transaction "${PREVIOUS_APP_DIR}" "${failed_dir}" "${old_unit}" "${was_active}" ||
            fail "ERRORE CRITICO: aggiornamento fallito e rollback incompleto."
        fail "Ricaricamento di systemd non riuscito. Versione precedente ripristinata."
    fi

    if (( was_active == 1 )); then
        log "Riavvio del servizio..."
        if ! systemctl start "${SERVICE_NAME}"; then
            restore_transaction "${PREVIOUS_APP_DIR}" "${failed_dir}" "${old_unit}" "${was_active}" ||
                fail "ERRORE CRITICO: aggiornamento fallito e rollback incompleto."
            fail "Avvio della nuova versione non riuscito. Versione precedente ripristinata."
        fi

        for attempt in {1..30}; do
            systemctl is-active --quiet "${SERVICE_NAME}" && break
            sleep 1
        done

        if ! systemctl is-active --quiet "${SERVICE_NAME}"; then
            restore_transaction "${PREVIOUS_APP_DIR}" "${failed_dir}" "${old_unit}" "${was_active}" ||
                fail "ERRORE CRITICO: aggiornamento fallito e rollback incompleto."
            fail "Il servizio non è rimasto attivo. Versione precedente ripristinata."
        fi
    else
        log "Il servizio era fermo: rimane fermo anche dopo l'aggiornamento."
    fi

    if [[ -n "${staged_updater}" ]]; then
        log "Installazione atomica del nuovo updater..."

        if ! mv -fT -- "${staged_updater}" "${UPDATER_FILE}"; then
            restore_transaction "${PREVIOUS_APP_DIR}" "${failed_dir}" "${old_unit}" "${was_active}" ||
                fail "ERRORE CRITICO: sostituzione updater fallita e rollback incompleto."
            fail "Installazione del nuovo updater non riuscita. Versione precedente ripristinata."
        fi

        log "Nuovo updater installato correttamente."
    fi

    log "Aggiornamento applicativo attivato correttamente."

    rm -rf -- "${PREVIOUS_APP_DIR}" ||
        warn "Non è stato possibile eliminare la vecchia directory: ${PREVIOUS_APP_DIR}"
}

confirm_update() {
    local answer

    [[ -r /dev/tty ]] || fail "Conferma interattiva non disponibile. Aggiornamento annullato."
    printf '\nProcedere con l aggiornamento? [s/N] ' > /dev/tty
    IFS= read -r answer < /dev/tty || fail "Impossibile leggere la conferma."
    [[ "${answer}" == "s" || "${answer}" == "S" || "${answer}" == "si" || "${answer}" == "SI" ]] ||
        fail "Aggiornamento annullato dall'utente."
}

run_update() {
    local local_version
    local release_data
    local was_active=0
    local source_unit
    local source_updater

    acquire_lock

    [[ -d "${APP_DIR}" ]] || fail "Applicazione non installata in ${APP_DIR}."
    [[ -f "${SYSTEMD_UNIT_FILE}" ]] || fail "Unità systemd non trovata in ${SYSTEMD_UNIT_FILE}."

    [[ -f "${UPDATER_FILE}" && -x "${UPDATER_FILE}" && ! -L "${UPDATER_FILE}" ]] ||
        fail "Updater installato non trovato o non valido: ${UPDATER_FILE}"

    local_version="$(get_local_version)"
    [[ "${local_version}" != "non installato" ]] || fail "Installazione locale non rilevata."
    [[ "${local_version}" =~ ^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$ ]] ||
        fail "Versione locale non valida: ${local_version}"

    log "Controllo delle release GitHub..."
    release_data="$(get_latest_release)"
    read_release_data "${release_data}"
    show_release_status "${local_version}"

    if [[ "${local_version}" == "${LATEST_VERSION}" ]]; then
        log "L'installazione è già aggiornata."
        return 0
    fi

    if ! version_greater "${LATEST_VERSION}" "${local_version}"; then
        fail "La release remota non è più recente della versione installata. Nessun downgrade automatico."
    fi

    confirm_update

    systemctl is-active --quiet "${SERVICE_NAME}" && was_active=1

    create_backup

    download_release "${LATEST_TAG}" "${LATEST_TARBALL_URL}"

    build_staged_application \
        "${RELEASE_SOURCE_DIR}" \
        "${APP_DIR}/app/config/config.yaml"

    source_updater="${RELEASE_SOURCE_DIR}/update.sh"
    prepare_staged_updater "${source_updater}"

    source_unit="${RELEASE_SOURCE_DIR}/deploy/${SERVICE_NAME}"
    prepare_staged_unit "${source_unit}" "${STAGED_APP_DIR}" "${RELEASE_WORK_DIR}"

    activate_staged_application \
        "${STAGED_APP_DIR}" \
        "${STAGED_UNIT_FILE}" \
        "${RELEASE_WORK_DIR}" \
        "${was_active}" \
        "${STAGED_UPDATER_FILE}"

    prune_backups "${BACKUP_ARCHIVE}"

    log "Aggiornamento completato. Versione installata: ${LATEST_VERSION}"
}

select_backup_archive() {
    local requested="$1"
    local candidate
    local filename
    local backup_real
    local candidate_real

    install -d -m 0700 "${BACKUP_DIR}"
    backup_real="$(realpath -e "${BACKUP_DIR}")"

    if [[ "${requested}" == "--latest" ]]; then
        local newest

        newest="$(
            find "${backup_real}" -maxdepth 1 -type f \
                -name "${APP_NAME}-*.tar.gz" -printf '%f\n' |
            grep -E "^${APP_NAME}-[0-9]{8}-[0-9]{6}\.tar\.gz$" |
            sort -r || true
        )"

        newest="${newest%%$'\n'*}"

        [[ -n "${newest}" ]] ||
            fail "Nessun backup disponibile."

        filename="${newest}"
        candidate="${backup_real}/${filename}"
    else
        filename="${requested##*/}"

        [[ "${filename}" == "${requested}" || "${requested}" == "${BACKUP_DIR}/"* ]] ||
            fail "Indicare il nome del backup o un percorso nella directory dei backup."

        candidate="${backup_real}/${filename}"
    fi

    [[ -f "${candidate}" && ! -L "${candidate}" ]] ||
        fail "Archivio di backup non trovato o non valido: ${candidate}"

    candidate_real="$(realpath -e "${candidate}")"

    [[ "$(dirname -- "${candidate_real}")" == "${backup_real}" ]] ||
        fail "Il backup selezionato non si trova nella directory autorizzata."

    [[ -f "${candidate_real}.sha256" ]] ||
        fail "Checksum del backup non trovato."

    (
        cd "${backup_real}"
        sha256sum --status -c "${filename}.sha256"
    ) || fail "Checksum del backup non valido."

    printf '%s\n' "${candidate_real}"
}

validate_backup_archive() {
    local archive="$1"

    python3 - "${archive}" "${APP_NAME}" "${SERVICE_NAME}" <<'PY'
import sys
import tarfile
from pathlib import PurePosixPath

archive, app_name, service_name = sys.argv[1:]
required = {
    f"opt/{app_name}/VERSION",
    f"opt/{app_name}/requirements.lock",
    f"opt/{app_name}/app/config/config.yaml",
    f"etc/systemd/system/{service_name}",
    "backup/metadati.txt",
}
allowed_roots = {"opt", "etc", "backup"}
found = set()

try:
    with tarfile.open(archive, "r:gz") as tf:
        members = tf.getmembers()
        if not members:
            raise ValueError("archivio vuoto")
        roots = set()

        for member in members:
            path = PurePosixPath(member.name)
            if path.is_absolute() or ".." in path.parts or not path.parts:
                raise ValueError(f"percorso non sicuro: {member.name}")
            if not (member.isdir() or member.isfile()):
                raise ValueError(f"tipo di elemento non ammesso: {member.name}")
            roots.add(path.parts[0])
            found.add(str(path))

        if not roots.issubset(allowed_roots):
            raise ValueError(f"directory radice non autorizzate: {sorted(roots)}")
        missing = required - found
        if missing:
            raise ValueError(f"file richiesti mancanti: {sorted(missing)}")
except Exception as error:
    print(f"Backup non valido: {error}", file=sys.stderr)
    sys.exit(1)
PY
}

run_rollback() {
    local requested="$1"
    local selected_backup
    local filename
    local extract_dir
    local restored_app
    local restored_unit
    local restored_version
    local was_active=0
    local rollback_work

    acquire_lock

    [[ -d "${APP_DIR}" ]] || fail "Applicazione corrente non trovata."
    [[ -f "${SYSTEMD_UNIT_FILE}" ]] || fail "Unità systemd corrente non trovata."

    # Seleziona il backup prima di creare il backup di sicurezza corrente.
    selected_backup="$(select_backup_archive "${requested}")"
    filename="${selected_backup##*/}"

    systemctl is-active --quiet "${SERVICE_NAME}" && was_active=1

    create_backup
    local safety_backup
    safety_backup="${BACKUP_ARCHIVE}"

    install -d -m 0700 "${UPDATE_DIR}"
    rollback_work="$(mktemp -d "${UPDATE_DIR}/${APP_NAME}-rollback.XXXXXX")"
    register_temp "${rollback_work}"
    extract_dir="${rollback_work}/estratto"
    install -d -m 0700 "${extract_dir}"

    log "Verifica della struttura del backup..."
    validate_backup_archive "${selected_backup}" ||
        fail "Struttura del backup non valida."

    log "Estrazione del backup selezionato..."
    tar -xzf "${selected_backup}" --no-same-owner --no-same-permissions -C "${extract_dir}" ||
        fail "Estrazione del backup non riuscita."

    restored_app="${extract_dir}/opt/${APP_NAME}"
    restored_unit="${extract_dir}/etc/systemd/system/${SERVICE_NAME}"

    [[ -d "${restored_app}" && -f "${restored_app}/VERSION" ]] ||
        fail "Il backup non contiene l'applicazione attesa."
    [[ -f "${restored_app}/app/config/config.yaml" ]] ||
        fail "Configurazione non presente nel backup."
    [[ -f "${restored_app}/requirements.lock" ]] ||
        fail "requirements.lock non presente nel backup."
    [[ -f "${restored_unit}" ]] ||
        fail "Unità systemd non presente nel backup."

    restored_version="$(tr -d '[:space:]' < "${restored_app}/VERSION")"
    [[ "${restored_version}" =~ ^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$ ]] ||
        fail "Versione del backup non valida."

    build_staged_application "${restored_app}"
    prepare_staged_unit "${restored_unit}" "${STAGED_APP_DIR}" "${rollback_work}"

    log "Ripristino della versione ${restored_version}..."
    activate_staged_application "${STAGED_APP_DIR}" "${STAGED_UNIT_FILE}" "${rollback_work}" "${was_active}"

    prune_backups "${safety_backup}" "${selected_backup}"
    log "Rollback completato. Versione ripristinata: ${restored_version}"
    log "Backup di sicurezza della versione precedente: ${safety_backup}"
    log "Backup utilizzato: ${filename}"
}

show_status() {
    local version
    version="$(get_local_version)"

    printf '\n===== STATO %s =====\n' "${APP_NAME}"
    printf 'Versione locale: %s\n' "${version}"

    if command -v systemctl >/dev/null 2>&1; then
        if systemctl is-active --quiet "${SERVICE_NAME}"; then
            printf 'Servizio: attivo\n'
        elif systemctl is-enabled --quiet "${SERVICE_NAME}" 2>/dev/null; then
            printf 'Servizio: fermo (abilitato all avvio)\n'
        else
            printf 'Servizio: fermo o non abilitato\n'
        fi
    else
        printf 'Servizio: systemd non disponibile\n'
    fi
    printf '\n'
}

main() {
    case "${1:-}" in
        status)
            [[ $# -eq 1 ]] || fail "Uso: $0 status"
            show_status
            ;;
        update)
            if [[ $# -eq 2 && "${2}" == "--check" ]]; then
                check_update
            elif [[ $# -eq 1 ]]; then
                run_update
            else
                fail "Uso: $0 update [--check]"
            fi
            ;;
        backup)
            [[ $# -eq 2 && "${2}" == "--create" ]] ||
                fail "Uso: $0 backup --create"
            acquire_lock
            create_backup
            prune_backups "${BACKUP_ARCHIVE}"
            ;;
        rollback)
            [[ $# -eq 2 ]] || fail "Uso: $0 rollback <nome-backup.tar.gz|--latest>"
            run_rollback "$2"
            ;;
        *)
            printf 'Uso:\n'
            printf '  %s status\n' "$0"
            printf '  %s update --check\n' "$0"
            printf '  %s update\n' "$0"
            printf '  %s backup --create\n' "$0"
            printf '  %s rollback <nome-backup.tar.gz|--latest>\n' "$0"
            exit 1
            ;;
    esac
}

main "$@"
