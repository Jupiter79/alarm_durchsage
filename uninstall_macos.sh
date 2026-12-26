#!/bin/bash

AUTO_MODE=false
DELETE_DIR=false
INSTALL_DIR=""
TARGET_PID=""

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
        *)
            shift
            ;;
    esac
done

if [ "$AUTO_MODE" = true ]; then
    LOG_FILE="/tmp/alarmdurchsage_uninstall.log"
    exec >> "$LOG_FILE" 2>&1
    echo "=== Starte automatische macOS-Deinstallation: $(date) ==="
fi

echo "====================================================="
echo " Alarmdurchsage - macOS Deinstallation"
echo "====================================================="

# Installationsverzeichnis ermitteln, falls nicht explizit übergeben
if [ -z "$INSTALL_DIR" ]; then
    SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" >/dev/null 2>&1 && pwd)"
    if [ -f "$SCRIPT_DIR/durchsage.py" ] || [ -f "$SCRIPT_DIR/config.json" ]; then
        INSTALL_DIR="$SCRIPT_DIR"
    else
        INSTALL_DIR="$HOME/alarm_durchsage"
    fi
fi

# Abschließenden Slash entfernen (außer bei "/")
if [ "$INSTALL_DIR" != "/" ]; then
    INSTALL_DIR="${INSTALL_DIR%/}"
fi

# Im interaktiven Modus nachfragen, ob Dateien ebenfalls gelöscht werden sollen
if [ "$AUTO_MODE" = false ] && [ "$DELETE_DIR" = false ]; then
    read -r -p "Möchtest du auch alle Programmdateien und Daten unter '$INSTALL_DIR' löschen? (j/N): " REPLY
    case "$REPLY" in
        j|J|y|Y)
            DELETE_DIR=true
            ;;
        *)
            DELETE_DIR=false
            ;;
    esac
fi

if [ "$AUTO_MODE" = true ]; then
    sleep 2
fi

# 1. LaunchAgent stoppen und entfernen
PLIST_PATH="$HOME/Library/LaunchAgents/at.alarmdurchsage.server.plist"
GUI_DOMAIN="gui/$(id -u)"
if [ -f "$PLIST_PATH" ]; then
    echo "Stoppe und entferne LaunchAgent ($PLIST_PATH)..."
    launchctl bootout "$GUI_DOMAIN" "$PLIST_PATH" >/dev/null 2>&1 || launchctl unload "$PLIST_PATH" >/dev/null 2>&1 || true
    rm -f "$PLIST_PATH"
fi

# 2. Laufenden Prozess beenden
if [ -n "$TARGET_PID" ] && kill -0 "$TARGET_PID" 2>/dev/null; then
    echo "Beende laufenden Prozess (PID: $TARGET_PID)..."
    kill -TERM "$TARGET_PID" 2>/dev/null || true
    sleep 1
    kill -9 "$TARGET_PID" 2>/dev/null || true
fi
pkill -f "alarm_durchsage/durchsage.py" >/dev/null 2>&1 || true

# 3. Optional Installationsverzeichnis sicher löschen
if [ "$DELETE_DIR" = true ] && [ -d "$INSTALL_DIR" ]; then
    SAFE_TO_DELETE=true
    case "$INSTALL_DIR" in
        ""|"/"|"/Users"|"/Applications"|"/System"|"/Library"|"/tmp"|"$HOME")
            echo "SICHERHEITSSTOPP: Ungültiger Pfad '$INSTALL_DIR' wird nicht gelöscht."
            SAFE_TO_DELETE=false
            ;;
    esac

    if [ "$SAFE_TO_DELETE" = true ]; then
        if [ -f "$INSTALL_DIR/durchsage.py" ] || [ -f "$INSTALL_DIR/config.json" ] || [ -f "$INSTALL_DIR/docker-compose.yml" ]; then
            echo "Lösche Installationsordner: $INSTALL_DIR"
            rm -rf "$INSTALL_DIR"
        else
            echo "SICHERHEITSSTOPP: Keine Projektdateien in '$INSTALL_DIR' gefunden – Löschen übersprungen."
        fi
    fi
else
    echo "Programmdateien unter '$INSTALL_DIR' wurden behalten."
fi

echo "Deinstallation abgeschlossen."
if [ "$AUTO_MODE" = true ]; then
    rm -f "$0"
fi
