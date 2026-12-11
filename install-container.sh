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

# Versione Debian letta da /etc/os-release.
# shellcheck disable=SC1091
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
    openssh-server \
    python3 \
    python3-venv \
    python3-pip

for required_command in python3 git curl sshd ssh-keygen ip; do
    command -v "${required_command}" >/dev/null 2>&1 ||
        fail "Comando richiesto non disponibile: ${required_command}"
done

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

# Proprietario uniforme: root, gruppo del servizio.
chown -R root:"${SERVICE_GROUP}" "${INSTALL_DIR}"

# Directory attraversabili dall'utente del servizio.
find "${INSTALL_DIR}" \
    -type d \
    -exec chmod 0750 {} +

# File ordinari: lettura per root e gruppo.
find "${INSTALL_DIR}" \
    -type f \
    ! -perm /111 \
    -exec chmod 0640 {} +

# File eseguibili: esecuzione anche per il gruppo.
find "${INSTALL_DIR}" \
    -type f \
    -perm /111 \
    -exec chmod 0750 {} +

# Verifica esplicita dei permessi della configurazione.
chmod 0640 "${CONFIG_FILE}"
chown root:"${SERVICE_GROUP}" "${CONFIG_FILE}"

log "Verifica ambiente Python come utente del servizio"

command -v runuser >/dev/null 2>&1 ||
    fail "Comando runuser non disponibile."

runuser -u "${SERVICE_USER}" -- env \
    PYTHONPATH="${INSTALL_DIR}" \
    PYTHONDONTWRITEBYTECODE=1 \
    "${INSTALL_DIR}/.venv/bin/python" -c \
    "import yaml, paho.mqtt.client; import app.collector.service; print('Ambiente Python e applicazione OK')"

chmod 0644 "${EXAMPLE_CONFIG}"

# -------------------------------------------------------------------
# Configurazione SSH: accesso root tramite password, rete gestita dal firewall
# -------------------------------------------------------------------

log "Configurazione SSH per accesso root"

install -d -o root -g root -m 0755 /etc/ssh/sshd_config.d

cat > /etc/ssh/sshd_config.d/00-davis-weather-collector.conf <<'EOF'
# L'accesso SSH è gestito a livello di rete dal firewall.
PermitRootLogin yes
PasswordAuthentication yes
KbdInteractiveAuthentication no
PermitEmptyPasswords no
EOF

log "Generazione/verifica chiavi host SSH"

ssh-keygen -A

log "Verifica configurazione SSH"

sshd -t || fail "Configurazione SSH non valida."

SSHD_EFFECTIVE_CONFIG="$(sshd -T)"

grep -qx 'permitrootlogin yes' <<< "${SSHD_EFFECTIVE_CONFIG}" ||
    fail "SSH non consente l'accesso root come previsto."

grep -qx 'passwordauthentication yes' <<< "${SSHD_EFFECTIVE_CONFIG}" ||
    fail "Autenticazione SSH con password non attiva."

log "Abilitazione servizio SSH"

systemctl enable ssh
systemctl restart ssh

log "Configurazione autologin root sulla console Proxmox"

GETTY_CONFIGURED="no"
GETTY_OVERRIDE_FILES=()

# Le console pseudo-terminali LXC sono gestite dal template
# container-getty@.service e usano /dev/pts/%I, già associato da systemd.
if systemctl cat container-getty@.service >/dev/null 2>&1; then
    GETTY_OVERRIDE_DIR="/etc/systemd/system/container-getty@.service.d"
    install -d -o root -g root -m 0755 "${GETTY_OVERRIDE_DIR}"

    cat > "${GETTY_OVERRIDE_DIR}/override.conf" <<'EOF'
[Service]
ExecStart=
ExecStart=-/sbin/agetty --autologin root --noreset --noclear --keep-baud - $TERM
EOF

    chmod 0644 "${GETTY_OVERRIDE_DIR}/override.conf"
    GETTY_OVERRIDE_FILES+=("${GETTY_OVERRIDE_DIR}/override.conf")
    GETTY_CONFIGURED="yes"
fi

# La console principale del container usa /dev/console.
if systemctl cat console-getty.service >/dev/null 2>&1; then
    CONSOLE_GETTY_OVERRIDE_DIR="/etc/systemd/system/console-getty.service.d"
    install -d -o root -g root -m 0755 "${CONSOLE_GETTY_OVERRIDE_DIR}"

    cat > "${CONSOLE_GETTY_OVERRIDE_DIR}/override.conf" <<'EOF'
[Service]
ExecStart=
ExecStart=-/sbin/agetty --autologin root --noreset --noclear --keep-baud 115200,38400,9600 - $TERM
EOF

    chmod 0644 "${CONSOLE_GETTY_OVERRIDE_DIR}/override.conf"
    GETTY_OVERRIDE_FILES+=("${CONSOLE_GETTY_OVERRIDE_DIR}/override.conf")
    systemctl enable console-getty.service
    GETTY_CONFIGURED="yes"
fi

[[ "${GETTY_CONFIGURED}" == "yes" ]] ||
    fail "Nessun servizio getty compatibile con la console LXC è disponibile."

systemctl daemon-reload

# Riavvia solo le istanze container-getty già attive: non forziamo
# l'avvio di pseudo-terminali che il container manager non ha creato.
mapfile -t ACTIVE_CONTAINER_GETTYS < <(
    systemctl list-units \
        --type=service \
        --state=active \
        --no-legend \
        --plain \
        'container-getty@*.service' |
        awk '{print $1}'
)

for getty_unit in "${ACTIVE_CONTAINER_GETTYS[@]}"; do
    [[ -n "${getty_unit}" ]] || continue
    systemctl restart "${getty_unit}"
done

if systemctl is-active --quiet console-getty.service; then
    systemctl restart console-getty.service
fi

log "Installazione banner di accesso"

cat > /etc/profile.d/davis-weather-collector.sh <<'EOF'
# Banner mostrato esclusivamente nelle shell interattive.
case "$-" in
    *i*) ;;
    *) return ;;
esac

if [ -n "${DAVIS_WEATHER_BANNER_SHOWN:-}" ]; then
    return
fi
DAVIS_WEATHER_BANNER_SHOWN=1
export DAVIS_WEATHER_BANNER_SHOWN

BANNER_HOSTNAME="$(hostname 2>/dev/null || printf 'sconosciuto')"
BANNER_OS="$(. /etc/os-release 2>/dev/null; printf '%s' "${PRETTY_NAME:-Debian}")"
BANNER_IP="$(ip -o -4 addr show dev eth0 scope global 2>/dev/null | awk '{sub(/\/.*/, "", $4); printf "%s%s", separator, $4; separator=" "}')"
BANNER_VERSION="$(cat /opt/davis-weather-collector/VERSION 2>/dev/null || printf 'non disponibile')"

[ -n "$BANNER_IP" ] || BANNER_IP="non rilevato"

printf '\n'
printf '%s\n' '============================================================'
printf '%s\n' '             Davis Weather Collector LXC Container'
printf '%s\n' '============================================================'
printf '%s\n' 'Provided by: tb3o3 | GitHub: https://github.com/tb3o3/davis-weather-collector'
printf 'Sistema:    %s\n' "$BANNER_OS"
printf 'Hostname:   %s\n' "$BANNER_HOSTNAME"
printf 'Indirizzo:  %s\n' "$BANNER_IP"
printf 'Versione:   %s\n' "$BANNER_VERSION"
printf '%s\n\n' '============================================================'

unset BANNER_HOSTNAME BANNER_OS BANNER_IP BANNER_VERSION
EOF

chmod 0644 /etc/profile.d/davis-weather-collector.sh

log "Ricaricamento configurazione systemd"

systemctl daemon-reload

log "Verifica fuso orario del sistema"

TIMEZONE="$(timedatectl show --property=Timezone --value 2>/dev/null || true)"

if [[ -z "$TIMEZONE" ]]; then
    TIMEZONE="$(cat /etc/timezone 2>/dev/null || true)"
fi

[[ -n "$TIMEZONE" && -f "/usr/share/zoneinfo/${TIMEZONE}" ]] ||
    fail "Impossibile rilevare un fuso orario Debian valido."

ln -snf "/usr/share/zoneinfo/${TIMEZONE}" /etc/localtime
printf '%s\n' "$TIMEZONE" > /etc/timezone

log "Fuso orario configurato: ${TIMEZONE}"

log "Verifica ambiente Python"

"${INSTALL_DIR}/.venv/bin/python" -c \
    "import yaml, paho.mqtt.client; print('Dipendenze Python OK')"

log "Verifica file di servizio"

systemd-analyze verify \
    "/etc/systemd/system/${SERVICE_NAME}"

log "Verifica configurazione autologin console"

((${#GETTY_OVERRIDE_FILES[@]} > 0)) ||
    fail "Nessuna configurazione autologin console è stata creata."

for getty_override in "${GETTY_OVERRIDE_FILES[@]}"; do
    [[ -s "${getty_override}" ]] ||
        fail "Configurazione autologin console non trovata: ${getty_override}"
done

log "Installazione completata"

echo
echo "Directory:       ${INSTALL_DIR}"
echo "Configurazione:  ${CONFIG_FILE}"
echo "Servizio:        ${SERVICE_NAME}"
echo "SSH:             abilitato (accesso root tramite password)"
echo "Console:         autologin root configurato per la console LXC"
echo "Banner:          console e sessioni SSH interattive"
echo
echo "Il servizio NON è stato avviato."
echo "Il servizio NON è stato abilitato all'avvio."
echo "Nessuna acquisizione WeatherLink è stata eseguita."
echo
echo "Verificare la configurazione meteo prima di avviare il collector."
