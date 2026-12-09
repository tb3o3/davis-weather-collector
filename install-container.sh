#!/usr/bin/env bash
set -Eeuo pipefail

APP_NAME="davis-weather-collector"
INSTALL_DIR="/opt/${APP_NAME}"
SERVICE_NAME="${APP_NAME}.service"
SERVICE_USER="davis"
SERVICE_GROUP="davis"

REPOSITORY_URL="https://github.com/tb3o3/davis-weather-collector.git"
REPOSITORY_BRANCH="main"

TMP_DIR=""

log() {
    echo
    echo "[${APP_NAME}] $*"
}

fail() {
    echo
    echo "ERRORE: $*" >&2
    exit 1
}

cleanup() {
    if [[ -n "${TMP_DIR}" && -d "${TMP_DIR}" ]]; then
        rm -rf "${TMP_DIR}"
    fi
}

trap cleanup EXIT

if [[ "${EUID}" -ne 0 ]]; then
    fail "Esegui lo script come root."
fi

if [[ ! -f /etc/debian_version ]]; then
    fail "Questo installer è destinato a Debian 13."
fi

DEBIAN_VERSION="$(. /etc/os-release && echo "${VERSION_ID:-}")"

if [[ "${DEBIAN_VERSION%%.*}" != "13" ]]; then
    fail "Sistema non supportato. È richiesto Debian 13."
fi

log "Aggiornamento Debian"

export DEBIAN_FRONTEND=noninteractive

log "Aggiornamento indici dei pacchetti"
apt-get update

log "Aggiornamento completo del sistema"
apt-get full-upgrade -y

log "Verifica stato dei pacchetti Debian"

if ! dpkg --audit; then
    fail "Impossibile verificare lo stato dei pacchetti Debian."
fi

if [[ -n "$(dpkg --audit)" ]]; then
    fail "Sono presenti pacchetti con configurazione incompleta."
fi

log "Installazione dipendenze di sistema"

apt-get install -y \
    ca-certificates \
    curl \
    git \
    python3 \
    python3-venv \
    python3-pip

command -v python3 >/dev/null 2>&1 ||
    fail "Python 3 non disponibile."

command -v git >/dev/null 2>&1 ||
    fail "Git non disponibile."

command -v curl >/dev/null 2>&1 ||
    fail "Curl non disponibile."

log "Sistema Debian aggiornato e dipendenze installate"

log "Download repository pubblico"

TMP_DIR="$(mktemp -d)"

git clone \
    --depth 1 \
    --branch "${REPOSITORY_BRANCH}" \
    "${REPOSITORY_URL}" \
    "${TMP_DIR}/source"

SOURCE_DIR="${TMP_DIR}/source"

for required in \
    "requirements.txt" \
    "requirements.lock" \
    "update.sh" \
    "app/config/config.yaml.example" \
    "app/collector/service.py" \
    "deploy/${SERVICE_NAME}"
do
    [[ -f "${SOURCE_DIR}/${required}" ]] ||
        fail "File richiesto non trovato nel repository: ${required}"
done

log "Creazione utente di sistema"

if ! getent group "${SERVICE_GROUP}" >/dev/null; then
    groupadd --system "${SERVICE_GROUP}"
fi

if ! id "${SERVICE_USER}" >/dev/null 2>&1; then
    useradd \
        --system \
        --gid "${SERVICE_GROUP}" \
        --home-dir "${INSTALL_DIR}" \
        --no-create-home \
        --shell /usr/sbin/nologin \
        "${SERVICE_USER}"
fi

log "Preparazione directory di installazione"

install -d \
    -o root \
    -g "${SERVICE_GROUP}" \
    -m 0750 \
    "${INSTALL_DIR}"

install -d \
    -o root \
    -g "${SERVICE_GROUP}" \
    -m 0750 \
    "${INSTALL_DIR}/app/config"

log "Copia dei file applicativi"

# Esclude configurazioni locali, Git, ambienti virtuali e cache.
# La configurazione personale non viene mai sovrascritta.

tar \
    --exclude='./.git' \
    --exclude='./.venv' \
    --exclude='./tests' \
    --exclude='./__pycache__' \
    --exclude='*/__pycache__' \
    --exclude='*.pyc' \
    --exclude='./app/config/config.yaml' \
    --exclude='./update.sh' \
    -C "${SOURCE_DIR}" \
    -cf - . |
tar -C "${INSTALL_DIR}" -xf -

CONFIG_FILE="${INSTALL_DIR}/app/config/config.yaml"
EXAMPLE_CONFIG="${INSTALL_DIR}/app/config/config.yaml.example"

if [[ ! -f "${CONFIG_FILE}" ]]; then
    [[ -f "${EXAMPLE_CONFIG}" ]] ||
        fail "Configurazione di esempio non trovata."

    cp "${EXAMPLE_CONFIG}" "${CONFIG_FILE}"
    log "Creata configurazione iniziale"
else
    log "Configurazione esistente conservata"
fi

log "Creazione ambiente virtuale Python"

if [[ ! -x "${INSTALL_DIR}/.venv/bin/python" ]]; then
    python3 -m venv "${INSTALL_DIR}/.venv"
fi

log "Installazione dipendenze Python bloccate"

"${INSTALL_DIR}/.venv/bin/python" -m pip install \
    --disable-pip-version-check \
    --upgrade pip

"${INSTALL_DIR}/.venv/bin/python" -m pip install \
    --disable-pip-version-check \
    --requirement "${INSTALL_DIR}/requirements.lock"

log "Installazione servizio systemd"

install \
    -o root \
    -g root \
    -m 0644 \
    "${SOURCE_DIR}/deploy/${SERVICE_NAME}" \
    "/etc/systemd/system/${SERVICE_NAME}"

log "Installazione comando di aggiornamento"

install \
    -o root \
    -g root \
    -m 0755 \
    "${SOURCE_DIR}/update.sh" \
    "/usr/local/sbin/${APP_NAME}"

log "Impostazione permessi"

chown -R root:"${SERVICE_GROUP}" "${INSTALL_DIR}"

find "${INSTALL_DIR}" \
    -type d \
    -exec chmod 0750 {} +

chmod 0640 "${CONFIG_FILE}"
chown root:"${SERVICE_GROUP}" "${CONFIG_FILE}"

chmod 0644 "${EXAMPLE_CONFIG}"

log "Ricaricamento configurazione systemd"

systemctl daemon-reload

log "Verifica ambiente Python"

"${INSTALL_DIR}/.venv/bin/python" -c \
    "import yaml, paho.mqtt.client; print('Dipendenze Python OK')"

log "Verifica file di servizio"

systemd-analyze verify \
    "/etc/systemd/system/${SERVICE_NAME}"

log "Installazione completata"

echo
echo "Directory:       ${INSTALL_DIR}"
echo "Configurazione:  ${CONFIG_FILE}"
echo "Servizio:        ${SERVICE_NAME}"
echo
echo "Il servizio NON è stato avviato."
echo "Il servizio NON è stato abilitato all'avvio."
echo "Nessuna acquisizione WeatherLink è stata eseguita."
echo
echo "Prima di avviare il collector occorre verificare la configurazione."
