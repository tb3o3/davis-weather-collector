
#!/usr/bin/env bash
set -Eeuo pipefail

APP_NAME="davis-weather-collector"
INSTALL_DIR="/opt/${APP_NAME}"
SERVICE_NAME="${APP_NAME}.service"
SERVICE_USER="davis"
SERVICE_GROUP="davis"

SOURCE_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"

log() {
    echo
    echo "[${APP_NAME}] $*"
}

fail() {
    echo
    echo "ERRORE: $*" >&2
    exit 1
}

if [[ "${EUID}" -ne 0 ]]; then
    fail "Esegui lo script come root: sudo ./install.sh"
fi

if [[ "${SOURCE_DIR}" == "${INSTALL_DIR}" ]]; then
    fail "Esegui l'installer dalla cartella sorgente, non dalla cartella di installazione."
fi

for required in \
    "requirements.txt" \
    "app/config/config.yaml.example" \
    "app/collector/service.py" \
    "deploy/${SERVICE_NAME}"
do
    [[ -f "${SOURCE_DIR}/${required}" ]] ||
        fail "File richiesto non trovato: ${required}"
done

log "Installazione dipendenze di sistema"

export DEBIAN_FRONTEND=noninteractive

apt-get update
apt-get install -y \
    python3 \
    python3-venv \
    python3-pip \
    ca-certificates

command -v python3 >/dev/null 2>&1 ||
    fail "Python 3 non disponibile."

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

install -d -o root -g "${SERVICE_GROUP}" -m 0750 "${INSTALL_DIR}"

install -d -o root -g "${SERVICE_GROUP}" -m 0750 \
    "${INSTALL_DIR}/app/config"

# Copia il progetto senza ambiente virtuale, Git e cache Python.
# Il file di configurazione personale non viene mai sovrascritto.
tar \
    --exclude='./.git' \
    --exclude='./.venv' \
    --exclude='./__pycache__' \
    --exclude='*/__pycache__' \
    --exclude='*.pyc' \
    --exclude='./app/config/config.yaml' \
    -C "${SOURCE_DIR}" \
    -cf - . |
tar -C "${INSTALL_DIR}" -xf -

CONFIG_FILE="${INSTALL_DIR}/app/config/config.yaml"
EXAMPLE_CONFIG="${INSTALL_DIR}/app/config/config.yaml.example"

if [[ ! -f "${CONFIG_FILE}" ]]; then
    [[ -f "${EXAMPLE_CONFIG}" ]] ||
        fail "Configurazione di esempio non trovata."

    cp "${EXAMPLE_CONFIG}" "${CONFIG_FILE}"
    log "Creata configurazione iniziale da config.yaml.example"
else
    log "Configurazione esistente conservata"
fi

log "Creazione ambiente virtuale Python"

if [[ ! -x "${INSTALL_DIR}/.venv/bin/python" ]]; then
    python3 -m venv "${INSTALL_DIR}/.venv"
fi

"${INSTALL_DIR}/.venv/bin/python" -m pip install \
    --disable-pip-version-check \
    --upgrade pip

"${INSTALL_DIR}/.venv/bin/python" -m pip install \
    --disable-pip-version-check \
    -r "${INSTALL_DIR}/requirements.txt"

log "Installazione servizio systemd"

install \
    -o root \
    -g root \
    -m 0644 \
    "${SOURCE_DIR}/deploy/${SERVICE_NAME}" \
    "/etc/systemd/system/${SERVICE_NAME}"

log "Impostazione permessi"

chown -R root:"${SERVICE_GROUP}" "${INSTALL_DIR}"

chmod 0750 "${INSTALL_DIR}"
chmod 0750 "${INSTALL_DIR}/app"
chmod 0750 "${INSTALL_DIR}/app/config"

chmod 0640 "${CONFIG_FILE}"

chown root:"${SERVICE_GROUP}" "${CONFIG_FILE}"

if [[ -f "${EXAMPLE_CONFIG}" ]]; then
    chmod 0644 "${EXAMPLE_CONFIG}"
fi

log "Ricaricamento configurazione systemd"

systemctl daemon-reload

log "Verifica ambiente Python"

"${INSTALL_DIR}/.venv/bin/python" -c \
    "import yaml, paho.mqtt.client; print('Dipendenze Python OK')"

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
