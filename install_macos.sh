#!/bin/bash
set -e

DEV_MODE=false
TARGET_VERSION=""

while [ $# -gt 0 ]; do
    case "$1" in
        --dev)
            DEV_MODE=true
            ;;
        --v|--version)
            if [ -z "${2:-}" ]; then
                echo "FEHLER: Nach $1 muss eine Versionsnummer angegeben werden, z.B.: bash install_macos.sh --dev --v 1.3.1"
                exit 1
            fi
            TARGET_VERSION="$2"
            shift
            ;;
        --v=*)
            TARGET_VERSION="${1#--v=}"
            if [ -z "$TARGET_VERSION" ]; then
                echo "FEHLER: Nach --v= muss eine Versionsnummer angegeben werden, z.B.: bash install_macos.sh --dev --v=1.3.1"
                exit 1
            fi
            ;;
        --version=*)
            TARGET_VERSION="${1#--version=}"
            if [ -z "$TARGET_VERSION" ]; then
                echo "FEHLER: Nach --version= muss eine Versionsnummer angegeben werden, z.B.: bash install_macos.sh --dev --version=1.3.1"
                exit 1
            fi
            ;;
    esac
    shift
done

if [ -n "$TARGET_VERSION" ] && [ "$DEV_MODE" != true ]; then
    echo "FEHLER: Die Option --v bzw. --version ist nur zusammen mit --dev erlaubt, z.B.: bash install_macos.sh --dev --v $TARGET_VERSION"
    exit 1
fi

# Betriebssystem prüfen
if [ "$(uname -s)" != "Darwin" ]; then
    echo "FEHLER: Dieses Installationsskript ist ausschließlich für macOS gedacht."
    echo "Für Linux/Raspberry Pi nutze bitte install_linux.sh, für Windows install_windows.bat."
    exit 1
fi

LOG_FILE="/tmp/alarmdurchsage_install.log"
exec > >(tee -i "$LOG_FILE") 2>&1

ARCH="$(uname -m)"
echo "====================================================="
echo " Alarmdurchsage - macOS Installer"
if [ -n "$TARGET_VERSION" ]; then
    echo " (Ziel-Version: $TARGET_VERSION)"
elif [ "$DEV_MODE" = true ]; then
    echo " (Branch: dev)"
else
    echo " (Modus: Neuestes Release)"
fi
if [ "$ARCH" = "arm64" ]; then
    echo " (Erkannt: Apple Silicon Mac / $ARCH)"
else
    echo " (Erkannt: Intel Mac / $ARCH)"
fi
echo "====================================================="
echo "Installationsprotokoll: $LOG_FILE"
echo ""

# Homebrew-Pfade für Apple Silicon und Intel ergänzen
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"

# 1. Homebrew prüfen / installieren
echo ">>> [1/5] Prüfe Homebrew..."
if ! command -v brew >/dev/null 2>&1; then
    echo "Homebrew wurde nicht gefunden. Installiere Homebrew..."
    /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
    if [ -x /opt/homebrew/bin/brew ]; then
        eval "$(/opt/homebrew/bin/brew shellenv)"
    elif [ -x /usr/local/bin/brew ]; then
        eval "$(/usr/local/bin/brew shellenv)"
    fi
fi

if ! command -v brew >/dev/null 2>&1; then
    echo "FEHLER: Homebrew konnte nicht eingerichtet werden."
    echo "Bitte installiere Homebrew manuell unter https://brew.sh und starte das Skript erneut."
    exit 1
fi

# 2. Basis-Werkzeuge installieren (git, python@3.11, ffmpeg)
echo ">>> [2/5] Prüfe Basis-Werkzeuge (Git, Python 3.11, FFmpeg)..."
BREW_PACKAGES=""
if ! command -v git >/dev/null 2>&1; then
    BREW_PACKAGES="$BREW_PACKAGES git"
fi
if ! command -v ffmpeg >/dev/null 2>&1; then
    BREW_PACKAGES="$BREW_PACKAGES ffmpeg"
fi
if [ ! -x /opt/homebrew/opt/python@3.11/bin/python3.11 ] && [ ! -x /usr/local/opt/python@3.11/bin/python3.11 ] && ! command -v python3.11 >/dev/null 2>&1; then
    BREW_PACKAGES="$BREW_PACKAGES python@3.11"
fi

if [ -n "$BREW_PACKAGES" ]; then
    echo "Installiere fehlende Pakete via Homebrew:$BREW_PACKAGES"
    brew install $BREW_PACKAGES
else
    echo "Alle Basis-Werkzeuge sind bereits installiert!"
fi

PYTHON_BIN=""
for CAND in /opt/homebrew/opt/python@3.11/bin/python3.11 /usr/local/opt/python@3.11/bin/python3.11 python3.11 python3.12 python3; do
    if command -v "$CAND" >/dev/null 2>&1; then
        PYTHON_BIN="$(command -v "$CAND")"
        break
    fi
done

if [ -z "$PYTHON_BIN" ]; then
    echo "FEHLER: Python 3 wurde nicht gefunden."
    exit 1
fi
echo "Verwende Python: $PYTHON_BIN"

# Hilfsfunktionen für Release-Ermittlung, Versionsauflösung und Benutzerdaten-Sicherung
resolve_latest_release() {
    local latest=""
    latest=$(curl -fsSL --max-time 15 "https://api.github.com/repos/Jupiter79/alarm_durchsage/releases/latest" 2>/dev/null \
        | sed -n 's/.*"tag_name"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' | head -n 1 || true)
    if [ -z "$latest" ]; then
        latest=$(git tag --sort=-v:refname 2>/dev/null | head -n 1 || true)
    fi
    if [ -z "$latest" ]; then
        latest="main"
    fi
    echo "$latest"
}

resolve_target_ref() {
    local ver="$1"
    if git rev-parse --verify "refs/tags/$ver" >/dev/null 2>&1; then
        echo "$ver"
        return 0
    fi
    case "$ver" in
        v*) ;;
        *)
            if git rev-parse --verify "refs/tags/v$ver" >/dev/null 2>&1; then
                echo "v$ver"
                return 0
            fi
            ;;
    esac
    if git rev-parse --verify "${ver}^{commit}" >/dev/null 2>&1; then
        echo "$ver"
        return 0
    fi
    if git rev-parse --verify "origin/${ver}^{commit}" >/dev/null 2>&1; then
        echo "origin/$ver"
        return 0
    fi
    return 1
}

checkout_repo_target() {
    local cfg_bak="/tmp/alarm_install_config.bak.$$"
    local log_bak="/tmp/alarm_install_log.bak.$$"
    local gongs_bak="/tmp/alarm_install_gongs.bak.$$"
    local resolved_ref=""
    local is_dev_branch_checkout=false

    if [ -f "config.json" ]; then
        cp -p "config.json" "$cfg_bak"
    fi
    if [ -f "log.json" ]; then
        cp -p "log.json" "$log_bak"
    fi
    if [ -d "gongs" ]; then
        rm -rf "$gongs_bak"
        mkdir -p "$gongs_bak"
        cp -pR gongs/. "$gongs_bak/" 2>/dev/null || true
    fi

    git fetch --all --tags --force || true

    if [ -n "$TARGET_VERSION" ]; then
        if ! resolved_ref=$(resolve_target_ref "$TARGET_VERSION"); then
            echo "FEHLER: Version '$TARGET_VERSION' wurde im Repository nicht gefunden!"
            echo "Verfügbare Releases:"
            git tag --sort=-v:refname | head -n 15
            rm -rf "$cfg_bak" "$log_bak" "$gongs_bak"
            exit 1
        fi
        echo "Wechsle auf angegebene Version: $resolved_ref..."
        git reset --hard
        git checkout "$resolved_ref"
    elif [ "$DEV_MODE" = true ]; then
        is_dev_branch_checkout=true
        resolved_ref="dev"
        echo "Wechsle auf Branch 'dev' und hole Updates..."
        git fetch origin dev
        git reset --hard
        git checkout dev || git checkout -b dev origin/dev
        git reset --hard origin/dev
    else
        resolved_ref=$(resolve_latest_release)
        echo "Wechsle auf neuestes Release: $resolved_ref..."
        git reset --hard
        git checkout "$resolved_ref"
    fi

    if [ -f "$cfg_bak" ]; then
        cp -p "$cfg_bak" "config.json"
        rm -f "$cfg_bak"
        if [ "$is_dev_branch_checkout" = false ] && [ -n "$resolved_ref" ] && [ "$resolved_ref" != "main" ]; then
            RESOLVED_REF_ENV="$resolved_ref" "$PYTHON_BIN" -c '
import json, os
ref = os.environ.get("RESOLVED_REF_ENV", "")
if ref:
    try:
        with open("config.json", "r", encoding="utf-8") as f:
            cfg = json.load(f)
        cfg["version"] = ref
        with open("config.json", "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=4, ensure_ascii=False)
    except Exception:
        pass
' || true
        fi
    fi

    if [ -f "$log_bak" ]; then
        cp -p "$log_bak" "log.json"
        rm -f "$log_bak"
    fi

    if [ -d "$gongs_bak" ]; then
        mkdir -p "gongs"
        cp -pR "$gongs_bak/." "gongs/" 2>/dev/null || true
        rm -rf "$gongs_bak"
    fi
}

# 3. Projektverzeichnis ermitteln / klonen
echo ">>> [3/5] Prüfe Projektverzeichnis..."
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" >/dev/null 2>&1 && pwd)"

if [ -f "$SCRIPT_DIR/durchsage.py" ] && [ -f "$SCRIPT_DIR/requirements.txt" ]; then
    INSTALL_DIR="$SCRIPT_DIR"
    echo "Installationsskript wird direkt im Projektordner ausgeführt: $INSTALL_DIR"
    if [ -d "$INSTALL_DIR/.git" ]; then
        cd "$INSTALL_DIR"
        checkout_repo_target
    fi
else
    INSTALL_DIR="$HOME/alarm_durchsage"
    if [ ! -d "$INSTALL_DIR" ]; then
        echo "Klone Projekt nach $INSTALL_DIR..."
        git clone https://github.com/Jupiter79/alarm_durchsage.git "$INSTALL_DIR"
    else
        echo "Verzeichnis existiert bereits. Aktualisiere Installation..."
    fi
    cd "$INSTALL_DIR"
    checkout_repo_target
fi

cd "$INSTALL_DIR"

# Logs und .env vorbereiten
[ -d system.log ] && rm -rf system.log 2>/dev/null || true
[ -d log.json ] && rm -rf log.json 2>/dev/null || true
[ -f system.log ] || touch system.log
[ -f log.json ] || touch log.json
echo "NETWORK_MANAGEMENT_DISABLED=true" > .env
echo "INSTALL_TYPE=macos" >> .env

# 4. Python-Umgebung (.venv) einrichten & Pakete installieren
echo ">>> [4/5] Richte Python-Umgebung (.venv) ein und installiere Pakete..."
if [ ! -x "$INSTALL_DIR/.venv/bin/python" ]; then
    "$PYTHON_BIN" -m venv "$INSTALL_DIR/.venv"
fi

"$INSTALL_DIR/.venv/bin/python" -m pip install --upgrade pip
"$INSTALL_DIR/.venv/bin/python" -m pip install -r "$INSTALL_DIR/requirements.txt"

# 5. Autostart über macOS launchd (LaunchAgent) einrichten & starten
echo ">>> [5/5] Richte automatischen Hintergrundstart (launchd) ein..."
LAUNCH_AGENTS_DIR="$HOME/Library/LaunchAgents"
PLIST_LABEL="at.alarmdurchsage.server"
PLIST_PATH="$LAUNCH_AGENTS_DIR/${PLIST_LABEL}.plist"
mkdir -p "$LAUNCH_AGENTS_DIR"

# Vorherige Instanz sauber entladen, falls vorhanden
GUI_DOMAIN="gui/$(id -u)"
if [ -f "$PLIST_PATH" ]; then
    launchctl bootout "$GUI_DOMAIN" "$PLIST_PATH" >/dev/null 2>&1 || launchctl unload "$PLIST_PATH" >/dev/null 2>&1 || true
fi

cat << EOF > "$PLIST_PATH"
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>${PLIST_LABEL}</string>
    <key>ProgramArguments</key>
    <array>
        <string>${INSTALL_DIR}/.venv/bin/python</string>
        <string>${INSTALL_DIR}/durchsage.py</string>
    </array>
    <key>WorkingDirectory</key>
    <string>${INSTALL_DIR}</string>
    <key>EnvironmentVariables</key>
    <dict>
        <key>PATH</key>
        <string>/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin</string>
        <key>NETWORK_MANAGEMENT_DISABLED</key>
        <string>true</string>
        <key>INSTALL_TYPE</key>
        <string>macos</string>
    </dict>
    <key>RunAtLoad</key>
    <true/>
    <key>KeepAlive</key>
    <true/>
    <key>StandardOutPath</key>
    <string>/tmp/alarmdurchsage_stdout.log</string>
    <key>StandardErrorPath</key>
    <string>/tmp/alarmdurchsage_stderr.log</string>
</dict>
</plist>
EOF

launchctl bootstrap "$GUI_DOMAIN" "$PLIST_PATH" >/dev/null 2>&1 || launchctl load -w "$PLIST_PATH"

IP_ADDR="$(ipconfig getifaddr en0 2>/dev/null || ipconfig getifaddr en1 2>/dev/null || echo "localhost")"

echo ""
echo "====================================================="
echo " INSTALLATION ABGESCHLOSSEN!"
echo "====================================================="
echo " Der Alarmdurchsage-Server läuft nun im Hintergrund"
echo " und startet beim Anmelden automatisch mit."
echo ""
echo " Die Weboberfläche ist erreichbar unter:"
echo " -> http://localhost:8122"
echo " -> http://${IP_ADDR}:8122"
echo ""
echo " Hinweis: Beim ersten Zugriff auf Audio oder Netzwerk"
echo " fragt macOS ggf. einmalig nach einer Berechtigung."
echo "====================================================="
