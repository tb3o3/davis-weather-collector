#!/usr/bin/env bash
set -Eeuo pipefail

APP_NAME="davis-weather-collector"
REPOSITORY_RAW="https://raw.githubusercontent.com/tb3o3/davis-weather-collector/main"

DEFAULT_HOSTNAME="davis-weather"
DEFAULT_CORES=1
DEFAULT_MEMORY=512
DEFAULT_SWAP=512
DEFAULT_DISK="4"
DEFAULT_TEMPLATE_STORAGE="local"
DEFAULT_BRIDGE="vmbr0"

TMP_DIR=""
ROOT_PASSWORD=""
CONTAINER_CREATED="no"
INSTALLATION_COMPLETE="no"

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
    local exit_code=$?

    trap - EXIT

    if [[ "$exit_code" -ne 0 && "$CONTAINER_CREATED" == "yes" ]]; then
        echo
        echo "ATTENZIONE: installazione interrotta."
        echo "Il container $CTID potrebbe essere stato creato parzialmente."
        echo "Non è stato eliminato automaticamente."
        echo "Verificare lo stato con: pct status $CTID"
    fi

    if [[ "$exit_code" -eq 0 && "$INSTALLATION_COMPLETE" != "yes" ]]; then
        echo
        echo "Installazione terminata senza completare tutte le verifiche."
    fi

    if [[ -n "$TMP_DIR" ]]; then
        rm -rf -- "$TMP_DIR" || true
    fi

    unset ROOT_PASSWORD
    exit "$exit_code"
}

trap cleanup EXIT

ask_value() {
    local answer

    if ! read -r -p "$1 [$2]: " answer; then
        fail "Input interrotto. Installazione annullata."
    fi

    REPLY="${answer:-$2}"
}

ask_root_password() {
    local password confirmation

    while true; do
        password=""
        confirmation=""

        if ! read -r -s -p "Password root (almeno 12 caratteri): " password; then
            printf '\n' >&2
            fail "Impossibile leggere la password root."
        fi
        printf '\n'

        if [[ "${#password}" -lt 12 ]]; then
            echo "La password deve contenere almeno 12 caratteri." >&2
            unset password
            continue
        fi

        if ! read -r -s -p "Ripeti la password root: " confirmation; then
            printf '\n' >&2
            fail "Impossibile verificare la password root."
        fi
        printf '\n'

        if [[ "$password" != "$confirmation" ]]; then
            echo "Le password non coincidono. Riprovare." >&2
            unset password confirmation
            continue
        fi

        REPLY="$password"
        unset password confirmation
        return 0
    done
}

ask_yes_no() {
    local answer

    while true; do
        if ! read -r -p "$1 [s/N]: " answer; then
            fail "Impossibile leggere la risposta."
        fi

        answer="${answer:-n}"

        case "${answer,,}" in
            s|si|sì|y|yes)
                REPLY="yes"
                return 0
                ;;
            n|no)
                REPLY="no"
                return 0
                ;;
            *)
                echo "Risposta non valida. Inserire s oppure n." >&2
                ;;
        esac
    done
}

contains_value() {
    local needle="$1"
    shift

    local item

    for item in "$@"; do
        [[ "$item" == "$needle" ]] && return 0
    done

    return 1
}

select_from_list() {
    local prompt="$1"
    local default="$2"
    shift 2

    local -a choices=("$@")
    local i default_index=1 choice

    ((${#choices[@]} > 0)) || fail "Nessuna opzione disponibile."

    for i in "${!choices[@]}"; do
        [[ "${choices[$i]}" != "$default" ]] || default_index=$((i + 1))
    done

    echo
    echo "$prompt"

    for i in "${!choices[@]}"; do
        printf '  %d) %s' "$((i + 1))" "${choices[$i]}"
        [[ "${choices[$i]}" != "$default" ]] || printf '  (predefinito)'
        echo
    done

    if ! read -r -p "Selezione [$default_index]: " choice; then
        fail "Input interrotto. Installazione annullata."
    fi

    choice="${choice:-$default_index}"

    [[ "$choice" =~ ^[0-9]+$ ]] || fail "Selezione non valida."
    ((choice >= 1 && choice <= ${#choices[@]})) || fail "Selezione fuori intervallo."

    REPLY="${choices[$((choice - 1))]}"
}

validate_positive_integer() {
    [[ "$1" =~ ^[1-9][0-9]*$ ]] || fail "$2 deve essere un intero positivo."
}

validate_static_network() {
    local address="$1"
    local gateway="$2"

    python3 - "$address" "$gateway" <<'PY'
import ipaddress
import sys

try:
    interface = ipaddress.IPv4Interface(sys.argv[1])
    gateway = ipaddress.IPv4Address(sys.argv[2])

    network = interface.network
    address = interface.ip

    if interface.network.prefixlen < 1 or interface.network.prefixlen > 30:
        raise ValueError("Il prefisso deve essere compreso tra /1 e /30.")

    if address == gateway:
        raise ValueError("IP e gateway non possono coincidere.")

    if address not in network:
        raise ValueError("Indirizzo IP non valido per la subnet.")

    if address in (network.network_address, network.broadcast_address):
        raise ValueError("L'indirizzo IP non può essere network o broadcast.")

    if gateway not in network:
        raise ValueError("Il gateway deve appartenere alla stessa subnet.")

    if gateway in (network.network_address, network.broadcast_address):
        raise ValueError("Gateway non valido.")

except ValueError as error:
    print(f"Configurazione di rete non valida: {error}", file=sys.stderr)
    sys.exit(1)

print("Configurazione di rete valida.")
PY
}

# -------------------------------------------------------------------
# Controlli preliminari
# -------------------------------------------------------------------

[[ "$EUID" -eq 0 ]] || fail "Esegui questo script come root sul nodo Proxmox."

for command_name in pveversion pct pvesm pvesh pveam curl python3 ip; do
    command -v "$command_name" >/dev/null 2>&1 ||
        fail "Comando richiesto non disponibile: $command_name"
done

NODE="$(hostname)"

log "Nodo Proxmox rilevato: $NODE"
pveversion

echo
echo "Modalità di installazione:"
echo "  1) Predefinita - impostazioni consigliate"
echo "  2) Avanzata - personalizzazione dei parametri"

read -r -p "Seleziona la modalità [1]: " INSTALL_MODE
INSTALL_MODE="${INSTALL_MODE:-1}"

case "$INSTALL_MODE" in
    1) INSTALL_MODE="default" ;;
    2) INSTALL_MODE="advanced" ;;
    *) fail "Modalità di installazione non valida." ;;
esac

TMP_DIR="$(mktemp -d)"

# -------------------------------------------------------------------
# Storage per i dischi LXC: deve supportare rootdir
# -------------------------------------------------------------------

log "Rilevamento storage compatibili"

mapfile -t ROOTDIR_STORAGES < <(
    pvesh get /storage --output-format json |
    python3 -c '
import json, sys

node = sys.argv[1]

for item in json.load(sys.stdin):
    content = item.get("content", "").split(",")
    nodes = item.get("nodes")

    if "rootdir" not in content:
        continue

    if nodes:
        allowed = nodes if isinstance(nodes, list) else str(nodes).split(",")
        if node not in allowed:
            continue

    print(item["storage"])
' "$NODE"
)

((${#ROOTDIR_STORAGES[@]} > 0)) ||
    fail "Nessuno storage compatibile con i container."

ACTIVE_STORAGES=()

for storage in "${ROOTDIR_STORAGES[@]}"; do
    if pvesm status --storage "$storage" 2>/dev/null |
        awk 'NR > 1 && $3 == "active" {found=1} END {exit !found}'; then
        ACTIVE_STORAGES+=("$storage")
    fi
done

((${#ACTIVE_STORAGES[@]} > 0)) ||
    fail "Nessuno storage rootdir attivo."

DEFAULT_SELECTED_STORAGE="${ACTIVE_STORAGES[0]}"

select_from_list \
    "Seleziona lo storage del container:" \
    "$DEFAULT_SELECTED_STORAGE" \
    "${ACTIVE_STORAGES[@]}"

CONTAINER_STORAGE="$REPLY"

log "Storage container selezionato: $CONTAINER_STORAGE"

# -------------------------------------------------------------------
# Storage template: selezione automatica
# -------------------------------------------------------------------

log "Rilevamento storage per template Debian"

mapfile -t TEMPLATE_STORAGES < <(
    pvesh get /storage --output-format json |
    python3 -c '
import json, subprocess, sys

node = sys.argv[1]

for item in json.load(sys.stdin):
    content = item.get("content", "").split(",")
    nodes = item.get("nodes")

    if "vztmpl" not in content:
        continue

    if nodes:
        allowed = nodes if isinstance(nodes, list) else str(nodes).split(",")
        if node not in allowed:
            continue

    storage = item["storage"]

    result = subprocess.run(
        ["pvesm", "status", "--storage", storage],
        capture_output=True,
        text=True,
    )

    if result.returncode != 0:
        continue

    lines = result.stdout.splitlines()

    if any(
        len(fields := line.split()) >= 3 and
        fields[0] == storage and
        fields[2] == "active"
        for line in lines[1:]
    ):
        print(storage)
' "$NODE"
)

((${#TEMPLATE_STORAGES[@]} > 0)) ||
    fail "Nessuno storage template attivo disponibile."

TEMPLATE_STORAGE="$DEFAULT_TEMPLATE_STORAGE"

if ! contains_value "$TEMPLATE_STORAGE" "${TEMPLATE_STORAGES[@]}"; then
    TEMPLATE_STORAGE="${TEMPLATE_STORAGES[0]}"
fi

if [[ "$INSTALL_MODE" == "advanced" ]]; then
    select_from_list \
        "Seleziona lo storage dei template Debian:" \
        "$TEMPLATE_STORAGE" \
        "${TEMPLATE_STORAGES[@]}"

    TEMPLATE_STORAGE="$REPLY"
else
    log "Storage template selezionato automaticamente: $TEMPLATE_STORAGE"
fi

# -------------------------------------------------------------------
# Configurazione rete
# -------------------------------------------------------------------

STATIC_IP=""
NETWORK_CONFIG="ip=dhcp,ip6=auto"

if [[ "$INSTALL_MODE" == "advanced" ]]; then
    echo
    echo "Configurazione rete IPv4:"
    echo "  1) DHCP (predefinito)"
    echo "  2) Indirizzo IP statico"

    read -r -p "Seleziona la modalità di rete [1]: " NETWORK_MODE
    NETWORK_MODE="${NETWORK_MODE:-1}"

    case "$NETWORK_MODE" in
        1)
            NETWORK_CONFIG="ip=dhcp,ip6=auto"
            ;;
        2)
            ask_value "Indirizzo IPv4 e prefisso CIDR (es. 192.0.2.10/25)" ""
            STATIC_IP="$REPLY"

            ask_value "Gateway IPv4" ""
            STATIC_GATEWAY="$REPLY"

            validate_static_network "$STATIC_IP" "$STATIC_GATEWAY" ||
                fail "Configurazione IPv4 statica non valida."

            NETWORK_CONFIG="ip=${STATIC_IP},gw=${STATIC_GATEWAY},ip6=auto"
            ;;
        *)
            fail "Modalità di rete non valida."
            ;;
    esac
fi

# Bridge di rete
# -------------------------------------------------------------------

log "Rilevamento bridge di rete"

mapfile -t BRIDGES < <(
    ip -o link show type bridge |
    awk -F': ' '{print $2}' |
    cut -d@ -f1 |
    grep -Ev '^(fwbr|fwpr|fwln)' || true
)

((${#BRIDGES[@]} > 0)) || fail "Nessun bridge utilizzabile trovato."

DEFAULT_SELECTED_BRIDGE="$DEFAULT_BRIDGE"

if ! contains_value "$DEFAULT_SELECTED_BRIDGE" "${BRIDGES[@]}"; then
    DEFAULT_SELECTED_BRIDGE="${BRIDGES[0]}"
fi

if [[ "$INSTALL_MODE" == "advanced" ]]; then
    select_from_list \
        "Seleziona il bridge di rete:" \
        "$DEFAULT_SELECTED_BRIDGE" \
        "${BRIDGES[@]}"

    NETWORK_BRIDGE="$REPLY"
else
    NETWORK_BRIDGE="$DEFAULT_SELECTED_BRIDGE"
    log "Bridge selezionato automaticamente: $NETWORK_BRIDGE"
fi

# -------------------------------------------------------------------
# Parametri container
# -------------------------------------------------------------------

log "Ricerca CTID libero"

NEXT_CTID="$(pvesh get /cluster/nextid)"

if [[ "$INSTALL_MODE" == "advanced" ]]; then
    ask_value "CTID del container" "$NEXT_CTID"
    CTID="$REPLY"

    ask_value "Hostname" "$DEFAULT_HOSTNAME"
    HOSTNAME_VALUE="$REPLY"

    ask_value "Core CPU" "$DEFAULT_CORES"
    CORES="$REPLY"

    ask_value "Memoria RAM (MB)" "$DEFAULT_MEMORY"
    MEMORY="$REPLY"

    ask_value "Swap (MB)" "$DEFAULT_SWAP"
    SWAP="$REPLY"

    ask_value "Dimensione disco" "$DEFAULT_DISK"
    DISK_SIZE="$REPLY"
else
    CTID="$NEXT_CTID"

    ask_value "Hostname del container" "$DEFAULT_HOSTNAME"
    HOSTNAME_VALUE="$REPLY"

    ask_value "Dimensione disco (GB)" "$DEFAULT_DISK"
    DISK_SIZE="$REPLY"

    CORES="$DEFAULT_CORES"
    MEMORY="$DEFAULT_MEMORY"
    SWAP="$DEFAULT_SWAP"

    log "Utilizzo dei parametri predefiniti del container."
fi

# Validazione parametri

[[ "$CTID" =~ ^[1-9][0-9]*$ ]] || fail "CTID non valido."

if ! CLUSTER_RESOURCES="$(pvesh get /cluster/resources --type vm --output-format json)"; then
    fail "Impossibile verificare gli identificativi utilizzati nel cluster Proxmox."
fi

if ! python3 -c '
import json, sys

requested = int(sys.argv[1])
resources = json.load(sys.stdin)

if any(int(item.get("vmid", -1)) == requested for item in resources):
    sys.exit(1)
' "$CTID" <<< "$CLUSTER_RESOURCES"; then
    fail "Il CTID $CTID è già utilizzato oppure non è stato possibile verificare il cluster."
fi

[[ "$HOSTNAME_VALUE" =~ ^[a-zA-Z0-9]([a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?$ ]] ||
    fail "Hostname non valido. Usa 1-63 caratteri alfanumerici e trattini, senza trattini iniziali o finali."

validate_positive_integer "$CORES" "CPU"
validate_positive_integer "$MEMORY" "RAM"

[[ "$SWAP" =~ ^[0-9]+$ ]] || fail "Swap non valido."

if [[ ! "$DISK_SIZE" =~ ^[1-9][0-9]*$ ]]; then
    fail "Dimensione disco non valida. Inserire un numero intero di GB, ad esempio 4."
fi

# -------------------------------------------------------------------
# Template Debian 13 AMD64
# -------------------------------------------------------------------

log "Ricerca template Debian 13 AMD64"

TEMPLATE_NAME="$(
    pveam available --section system |
    awk '$2 ~ /^debian-13-standard_.*_amd64\.tar\.zst$/ {print $2}' |
    sort -V |
    tail -n 1
)"

[[ -n "$TEMPLATE_NAME" ]] ||
    fail "Template Debian 13 AMD64 non trovato."

# -------------------------------------------------------------------
# Riepilogo
# -------------------------------------------------------------------

if [[ "$INSTALL_MODE" == "default" ]]; then
    INSTALL_MODE_LABEL="Predefinita"
else
    INSTALL_MODE_LABEL="Avanzata"
fi

if [[ "$NETWORK_CONFIG" == "ip=dhcp,ip6=auto" ]]; then
    NETWORK_DESCRIPTION="DHCP"
else
    NETWORK_DESCRIPTION="Statico: ${STATIC_IP} - Gateway: ${STATIC_GATEWAY}"
fi

cat <<SUMMARY

========================================
 CONFIGURAZIONE DAVIS WEATHER COLLECTOR
========================================

 Modalità:           $INSTALL_MODE_LABEL

 Nodo Proxmox:       $NODE
 CTID:               $CTID
 Hostname:           $HOSTNAME_VALUE

 Sistema:            Debian 13 AMD64
 Template:           $TEMPLATE_NAME
 Storage template:   $TEMPLATE_STORAGE
 Storage container:  $CONTAINER_STORAGE

 Bridge:             $NETWORK_BRIDGE
 Configurazione IPv4: $NETWORK_DESCRIPTION
 IPv6:               Automatico

 Container:          Non privilegiato
 CPU:                $CORES core
 RAM:                $MEMORY MB
 Swap:               $SWAP MB
 Disco:              $DISK_SIZE

 Autostart LXC:      Sì
 Autostart collector:No
 SSH root:           Abilitato con password
 Console Proxmox:    Accesso automatico root

========================================

SUMMARY

ask_yes_no "Confermi la creazione del container?"
[[ "$REPLY" == "yes" ]] ||
    fail "Operazione annullata. Nessun container creato."

log "Impostazione credenziali di accesso"
ask_root_password
ROOT_PASSWORD="$REPLY"
REPLY=""

# -------------------------------------------------------------------
# Download template
# -------------------------------------------------------------------

log "Verifica template Debian"

if ! pveam list "$TEMPLATE_STORAGE" |
    awk -v template="$TEMPLATE_NAME" '
        NR > 1 {
            name = $1
            sub(/^.*\//, "", name)
            if (name == template) found = 1
        }
        END {exit !found}
    '; then

    log "Download template su $TEMPLATE_STORAGE"
    pveam download "$TEMPLATE_STORAGE" "$TEMPLATE_NAME"
else
    log "Template già presente."
fi

TEMPLATE_VOLUME="${TEMPLATE_STORAGE}:vztmpl/${TEMPLATE_NAME}"

# -------------------------------------------------------------------
# Creazione LXC
# -------------------------------------------------------------------

log "Creazione container $CTID"

CONTAINER_CREATED="yes"

if ! pct create "$CTID" "$TEMPLATE_VOLUME" \
    --hostname "$HOSTNAME_VALUE" \
    --ostype debian \
    --arch amd64 \
    --cores "$CORES" \
    --memory "$MEMORY" \
    --swap "$SWAP" \
    --rootfs "${CONTAINER_STORAGE}:${DISK_SIZE}" \
    --net0 "name=eth0,bridge=${NETWORK_BRIDGE},${NETWORK_CONFIG},type=veth" \
    --unprivileged 1 \
    --onboot 1; then
    fail "Creazione del container non riuscita. Verificare se il CTID $CTID è stato creato parzialmente."
fi

log "Avvio container"

pct start "$CTID"

log "Rilevamento fuso orario del nodo Proxmox"

HOST_TIMEZONE="$(timedatectl show --property=Timezone --value 2>/dev/null)" ||
    fail "Impossibile rilevare il fuso orario del nodo Proxmox."

[[ -n "$HOST_TIMEZONE" && -f "/usr/share/zoneinfo/${HOST_TIMEZONE}" ]] ||
    fail "Fuso orario del nodo Proxmox non valido: ${HOST_TIMEZONE:-non rilevato}."

log "Configurazione fuso orario del container: ${HOST_TIMEZONE}"

pct exec "$CTID" -- ln -snf \
    "/usr/share/zoneinfo/${HOST_TIMEZONE}" \
    /etc/localtime

printf '%s\n' "$HOST_TIMEZONE" |
    pct exec "$CTID" -- tee /etc/timezone >/dev/null

log "Impostazione password root nel container"

if ! printf 'root:%s\n' "$ROOT_PASSWORD" | pct exec "$CTID" -- chpasswd; then
    unset ROOT_PASSWORD
    fail "Impostazione della password root non riuscita."
fi

unset ROOT_PASSWORD

# -------------------------------------------------------------------
# Attesa rete
# -------------------------------------------------------------------

log "Attesa disponibilità DNS"

NETWORK_READY="no"

for ((attempt = 1; attempt <= 60; attempt++)); do
    if pct exec "$CTID" -- getent hosts github.com >/dev/null 2>&1; then
        NETWORK_READY="yes"
        break
    fi

    sleep 2
done

[[ "$NETWORK_READY" == "yes" ]] ||
    fail "Container avviato, ma DNS non disponibile. Verificare la rete."

# -------------------------------------------------------------------
# Download e installazione applicazione
# -------------------------------------------------------------------

log "Download installer applicativo"

curl -fL --retry 3 --connect-timeout 15 \
    "${REPOSITORY_RAW}/install-container.sh" \
    -o "${TMP_DIR}/install-container.sh"

bash -n "${TMP_DIR}/install-container.sh" ||
    fail "Errore di sintassi nell'installer applicativo."

log "Trasferimento installer nel container"

pct push "$CTID" \
    "${TMP_DIR}/install-container.sh" \
    /root/install-container.sh

pct exec "$CTID" -- chmod 0700 /root/install-container.sh

log "Installazione applicazione"

pct exec "$CTID" -- /bin/bash /root/install-container.sh

pct exec "$CTID" -- rm -f /root/install-container.sh

# -------------------------------------------------------------------
# Verifica finale
# -------------------------------------------------------------------

log "Verifica finale"

pct status "$CTID"

echo
pct config "$CTID" |
    grep -E '^(hostname|cores|memory|swap|net0|onboot|unprivileged|rootfs):' || true

echo

IP_ADDRESSES="$(
    pct exec "$CTID" -- ip -o -4 addr show dev eth0 scope global 2>/dev/null |
        awk '{sub(/\/.*/, "", $4); print $4}' | xargs || true
)"

if [[ -n "$STATIC_IP" ]]; then
    echo "Indirizzo IPv4 configurato: ${STATIC_IP%/*}"
elif [[ -n "$IP_ADDRESSES" ]]; then
    echo "Indirizzo IPv4 assegnato automaticamente: $IP_ADDRESSES"
else
    echo "Indirizzo IPv4 non ancora rilevato."
fi

INSTALLATION_COMPLETE="yes"

echo
echo "Installazione completata nel container $CTID."
echo "Autostart container: abilitato."
echo "Servizio Davis: NON avviato."
echo "Servizio Davis: NON abilitato."
echo "SSH: abilitato per root con password."
echo "Console Proxmox: autologin root configurato."
echo "Password root: impostata (non visualizzata)."
echo "Nessuna acquisizione WeatherLink eseguita."
