#!/bin/bash

AUTO_MODE=false
DELETE_DIR=false
INSTALL_DIR=""
TARGET_PID=""
CONTAINER_ID=""
IMAGE_ID=""

while [ "$#" -gt 0 ]; do
    case "$1" in
        --auto)
            AUTO_MODE=true
            shift
            ;;
        --delete-dir)
            DELETE_DIR=true
            shift
            ;;
        --install-dir)
            INSTALL_DIR="$2"
            shift 2
            ;;
        --pid)
            TARGET_PID="$2"
            shift 2
            ;;
        --container-id)
            CONTAINER_ID="$2"
            shift 2
            ;;
        --image-id)
            IMAGE_ID="$2"
            shift 2
            ;;
        *)
            shift
            ;;
    esac
done

# Im automatischen Modus vollständig ins Logfile schreiben
if [ "$AUTO_MODE" = true ]; then
    LOG_FILE="/tmp/alarmdurchsage_uninstall.log"
    exec >> "$LOG_FILE" 2>&1
    echo "=== Starte automatische Deinstallation: $(date) ==="
fi

echo "====================================================="
echo " Alarmdurchsage - Deinstallation"
echo "====================================================="

# Sudo nur verwenden, wenn nicht root und sudo vorhanden ist
if [ "$(id -u)" -eq 0 ] || ! command -v sudo >/dev/null 2>&1; then
    SUDO=""
else
    SUDO="sudo"
fi

# Installationsverzeichnis ermitteln, falls nicht explizit übergeben
if [ -z "$INSTALL_DIR" ]; then
    SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" &>/dev/null && pwd)"
    if [ -f "$SCRIPT_DIR/docker-compose.yml" ] || [ -f "$SCRIPT_DIR/durchsage.py" ]; then
        INSTALL_DIR="$SCRIPT_DIR"
    else
        INSTALL_DIR="$HOME/alarm_durchsage"
    fi
fi

# Abschließenden Slash entfernen (außer bei "/")
if [ "$INSTALL_DIR" != "/" ]; then
    INSTALL_DIR="${INSTALL_DIR%/}"
fi

# Im automatischen Modus kurz warten, damit HTTP-Antwort / Helper-Container sauber enden
if [ "$AUTO_MODE" = true ]; then
    sleep 2
fi

# Native Python-PID sauber beenden (falls übergeben)
if [ -n "$TARGET_PID" ] && kill -0 "$TARGET_PID" 2>/dev/null; then
    echo "Beende laufenden Prozess (PID: $TARGET_PID)..."
    kill -TERM "$TARGET_PID" 2>/dev/null || true
    sleep 1
    kill -9 "$TARGET_PID" 2>/dev/null || true
fi

# Compose-Befehl ermitteln
COMPOSE_CMD=""
if command -v docker >/dev/null 2>&1 && docker compose version >/dev/null 2>&1; then
    COMPOSE_CMD="docker compose"
elif command -v docker-compose >/dev/null 2>&1; then
    COMPOSE_CMD="docker-compose"
elif command -v podman >/dev/null 2>&1 && podman compose version >/dev/null 2>&1; then
    COMPOSE_CMD="podman compose"
elif command -v podman-compose >/dev/null 2>&1; then
    COMPOSE_CMD="podman-compose"
fi

if [ -d "$INSTALL_DIR" ] && [ -n "$COMPOSE_CMD" ] && [ -f "$INSTALL_DIR/docker-compose.yml" ]; then
    echo "Stoppe Container und lösche Images via '$COMPOSE_CMD'..."
    cd "$INSTALL_DIR" 2>/dev/null || true
    $SUDO $COMPOSE_CMD --profile pi down --rmi all -v || true
    $SUDO $COMPOSE_CMD --profile windows down --rmi all -v || true
fi

# Fallback: Container und Images direkt über Docker / Podman entfernen
for RUNTIME in docker podman; do
    if command -v "$RUNTIME" >/dev/null 2>&1; then
        for CNAME in alarmdurchsage-pi alarmdurchsage $CONTAINER_ID; do
            if [ -n "$CNAME" ]; then
                $SUDO "$RUNTIME" rm -f "$CNAME" >/dev/null 2>&1 || true
            fi
        done
        for INAME in alarm_durchsage-alarmdurchsage-pi alarm_durchsage-alarmdurchsage $IMAGE_ID; do
            if [ -n "$INAME" ]; then
                $SUDO "$RUNTIME" rmi -f "$INAME" >/dev/null 2>&1 || true
            fi
        done
    fi
done

# Arbeitsverzeichnis aus INSTALL_DIR heraus wechseln, bevor ggf. gelöscht wird
cd /tmp 2>/dev/null || cd /

# Systemdienst (DietPi Network-Fix) entfernen, falls vorhanden
if command -v systemctl >/dev/null 2>&1; then
    echo "Entferne Systemdienst (Network-Fix) falls vorhanden..."
    $SUDO systemctl stop alarm-network-fix.service 2>/dev/null || true
    $SUDO systemctl disable alarm-network-fix.service 2>/dev/null || true
    $SUDO rm -f /etc/systemd/system/alarm-network-fix.service 2>/dev/null || true
    $SUDO systemctl daemon-reload 2>/dev/null || true
fi

# Optionales Löschen des Installationsverzeichnisses
SHOULD_DELETE="$DELETE_DIR"
if [ "$AUTO_MODE" = false ] && [ "$DELETE_DIR" = false ] && [ -d "$INSTALL_DIR" ]; then
    read -p "Möchtest du auch den Installationsordner ($INSTALL_DIR) restlos löschen? (j/N): " -r DEL_REPLY
    if [[ "$DEL_REPLY" =~ ^[jJyY]$ ]]; then
        SHOULD_DELETE=true
    fi
fi

if [ "$SHOULD_DELETE" = true ]; then
    SAFE_TO_DELETE=false
    if [ -n "$INSTALL_DIR" ] && [ -d "$INSTALL_DIR" ]; then
        case "$INSTALL_DIR" in
            /|/root|/home|/tmp|/var|/usr|/etc|"$HOME")
                SAFE_TO_DELETE=false
                ;;
            *)
                if [ -f "$INSTALL_DIR/durchsage.py" ] || [ -f "$INSTALL_DIR/docker-compose.yml" ]; then
                    SAFE_TO_DELETE=true
                fi
                ;;
        esac
    fi

    if [ "$SAFE_TO_DELETE" = true ]; then
        echo "Lösche Installationsverzeichnis: $INSTALL_DIR"
        $SUDO rm -rf "$INSTALL_DIR" || true
    else
        echo "HINWEIS: Verzeichnis '$INSTALL_DIR' wurde aus Sicherheitsgründen nicht gelöscht."
    fi
fi

echo "====================================================="
echo " Deinstallation abgeschlossen!"
if [ "$SHOULD_DELETE" = true ] && [ ! -d "$INSTALL_DIR" ]; then
    echo " Container, Images, Dienste und Ordner wurden entfernt."
else
    echo " Das Programm und die Images wurden entfernt."
    if [ -d "$INSTALL_DIR" ]; then
        echo " Um alle Dateien restlos zu entfernen, kannst du"
        echo " den Ordner mit folgendem Befehl löschen:"
        echo " rm -rf $INSTALL_DIR"
    fi
fi
echo "====================================================="

# Selbstlöschung, falls über /tmp/alarm_durchsage_uninstall.sh gestartet
SELF_PATH="$(realpath "$0" 2>/dev/null || echo "$0")"
if [ "$SELF_PATH" = "/tmp/alarm_durchsage_uninstall.sh" ]; then
    rm -f "$0"
fi
