#!/usr/bin/env bash
set -Eeuo pipefail

APP_NAME="davis-weather-collector"
REPOSITORY_RAW="https://raw.githubusercontent.com/tb3o3/davis-weather-collector/main"

DEFAULT_HOSTNAME="davis-weather"
DEFAULT_CORES=1
DEFAULT_MEMORY=512
DEFAULT_SWAP=512
DEFAULT_DISK="4G"
DEFAULT_STORAGE="vgvm"
DEFAULT_TEMPLATE_STORAGE="local"
DEFAULT_BRIDGE="vmbr0"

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
    [[ -z "${TMP_DIR}" ]] || rm -rf "${TMP_DIR}"
}

trap cleanup EXIT

ask_value() {
    local answer

    if ! read -r -p "$1 [$2]: " answer; then
        fail "Input interrotto. Installazione annullata."
    fi

    REPLY="${answer:-$2}"
}

ask_yes_no() {
    local answer

    if ! read -r -p "$1 [$2]: " answer; then
        fail "Input interrotto. Installazione annullata."
    fi

    answer="${answer:-$2}"

    case "${answer,,}" in
        s|si|sì|y|yes) REPLY="yes" ;;
        n|no) REPLY="no" ;;
        *) fail "Risposta non valida." ;;
    esac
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

DEFAULT_SELECTED_STORAGE="$DEFAULT_STORAGE"

if ! contains_value "$DEFAULT_SELECTED_STORAGE" "${ACTIVE_STORAGES[@]}"; then
    DEFAULT_SELECTED_STORAGE="${ACTIVE_STORAGES[0]}"
fi

select_from_list \
    "Seleziona lo storage del container:" \
    "$DEFAULT_SELECTED_STORAGE" \
    "${ACTIVE_STORAGES[@]}"

CONTAINER_STORAGE="$REPLY"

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

TEMPLATE_STORAGE=""

for storage in "${TEMPLATE_STORAGES[@]}"; do
    if [[ "$storage" == "$DEFAULT_TEMPLATE_STORAGE" ]]; then
        TEMPLATE_STORAGE="$storage"
        break
    fi
done

if [[ -z "$TEMPLATE_STORAGE" ]]; then
    TEMPLATE_STORAGE="${TEMPLATE_STORAGES[0]}"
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

select_from_list \
    "Seleziona il bridge di rete:" \
    "$DEFAULT_SELECTED_BRIDGE" \
    "${BRIDGES[@]}"

NETWORK_BRIDGE="$REPLY"

# -------------------------------------------------------------------
# Parametri container
# -------------------------------------------------------------------

log "Ricerca CTID libero"

NEXT_CTID="$(pvesh get /cluster/nextid)"

ask_value "CTID del container" "$NEXT_CTID"
CTID="$REPLY"

[[ "$CTID" =~ ^[1-9][0-9]*$ ]] || fail "CTID non valido."

if pvesh get /cluster/resources --type vm --output-format json |
    python3 -c '
import json, sys

requested = int(sys.argv[1])
resources = json.load(sys.stdin)

sys.exit(0 if any(int(item.get("vmid", -1)) == requested for item in resources) else 1)
' "$CTID"; then
    fail "Il CTID $CTID è già utilizzato da un container o da una macchina virtuale nel cluster."
fi

ask_value "Hostname" "$DEFAULT_HOSTNAME"
HOSTNAME_VALUE="$REPLY"

[[ "$HOSTNAME_VALUE" =~ ^[a-zA-Z0-9]([a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?$ ]] ||
    fail "Hostname non valido. Usa 1-63 caratteri alfanumerici e trattini, senza trattini iniziali o finali."

ask_value "Core CPU" "$DEFAULT_CORES"
CORES="$REPLY"
validate_positive_integer "$CORES" "CPU"

ask_value "Memoria RAM (MB)" "$DEFAULT_MEMORY"
MEMORY="$REPLY"
validate_positive_integer "$MEMORY" "RAM"

ask_value "Swap (MB)" "$DEFAULT_SWAP"
SWAP="$REPLY"
[[ "$SWAP" =~ ^[0-9]+$ ]] || fail "Swap non valido."

ask_value "Dimensione disco" "$DEFAULT_DISK"
DISK_SIZE="$REPLY"

[[ "$DISK_SIZE" =~ ^[1-9][0-9]*[KMGTP]?$ ]] ||
    fail "Dimensione disco non valida. Esempio: 4G."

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

cat <<SUMMARY

========================================
 CONFIGURAZIONE DAVIS WEATHER COLLECTOR
========================================

 Nodo Proxmox:       $NODE
 CTID:               $CTID
 Hostname:           $HOSTNAME_VALUE

 Sistema:            Debian 13 AMD64
 Template:           $TEMPLATE_NAME
 Storage template:   $TEMPLATE_STORAGE
 Storage container:  $CONTAINER_STORAGE

 Bridge:             $NETWORK_BRIDGE
 IPv4:               DHCP
 IPv6:               automatico

 Container:          non privilegiato
 CPU:                $CORES core
 RAM:                $MEMORY MB
 Swap:               $SWAP MB
 Disco:              $DISK_SIZE

 Autostart LXC:      sì
 Autostart collector:no

========================================

SUMMARY

ask_yes_no "Confermi la creazione del container?" "n"
[[ "$REPLY" == "yes" ]] ||
    fail "Operazione annullata. Nessun container creato."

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

pct create "$CTID" "$TEMPLATE_VOLUME" \
    --hostname "$HOSTNAME_VALUE" \
    --ostype debian \
    --arch amd64 \
    --cores "$CORES" \
    --memory "$MEMORY" \
    --swap "$SWAP" \
    --rootfs "${CONTAINER_STORAGE}:${DISK_SIZE}" \
    --net0 "name=eth0,bridge=${NETWORK_BRIDGE},ip=dhcp,ip6=auto,type=veth" \
    --unprivileged 1 \
    --onboot 1

log "Avvio container"

pct start "$CTID"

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
    pct exec "$CTID" -- hostname -I 2>/dev/null | xargs || true
)"

if [[ -n "$IP_ADDRESSES" ]]; then
    echo "Indirizzo assegnato automaticamente: $IP_ADDRESSES"
else
    echo "Indirizzo DHCP non ancora rilevato."
fi

echo
echo "Installazione completata nel container $CTID."
echo "Autostart container: abilitato."
echo "Servizio Davis: NON avviato."
echo "Servizio Davis: NON abilitato."
echo "Nessuna acquisizione WeatherLink eseguita."
