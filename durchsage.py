import threading
import time
import os
import json
import asyncio
import queue
import signal
import sys
import re
import secrets
import shutil
from datetime import datetime, timedelta
from typing import Optional, Any, Dict, Union
import logging
from logging.handlers import TimedRotatingFileHandler
from contextlib import asynccontextmanager

import subprocess
import platform

import requests
import socketio
import urllib.request
import wave
import importlib
import inspect
import tempfile
import uuid
import uvicorn
from pydub import AudioSegment
import pygame
from fastapi import FastAPI, HTTPException, Header, Depends, status, Form, Body, Request, Cookie, Response, UploadFile, File
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict
import webbrowser


# =============================================================================
# 1. KONFIGURATION & SETUP
# =============================================================================

CONFIG_FILE = "config.json"

DEFAULT_EXTERNAL_VOICE = "de-DE-KillianNeural"
DEFAULT_EXTERNAL_RATE = "-10%"
DEFAULT_LOCAL_VOICE = "de_DE-thorsten-medium"
DEFAULT_LOCAL_RATE = "-30%"
DEFAULT_LOCAL_SENTENCE_SILENCE = 0.4
DEFAULT_LOCAL_NOISE_SCALE = 0.667
DEFAULT_LOCAL_NOISE_W_SCALE = 0.8
DEFAULT_LOCAL_NORMALIZE_AUDIO = True
TELEMETRY_URL = "https://ff-spittal.at/intern/durchsage_stats/api.php"
TELEMETRY_INTERVAL_SECONDS = 900  # alle 15 Minuten
SERVER_START_TIME = time.time()
SERVER_BOOT_ID = secrets.token_hex(8)
UPDATE_STATUS_FILE = "update_status.json"
_update_status_lock = threading.Lock()
VALID_PIPER_VOICES = [
    "de_DE-thorsten-medium",
    "de_DE-thorsten-high",
    "de_DE-thorsten-low",
    "de_DE-kerstin-low",
    "de_DE-pavoque-low",
    "de_DE-ramona-low",
    "de_DE-karlsson-low",
    "de_DE-eva_k-x_low"
]

def _clamp_float(val, default: float, min_val: float, max_val: float) -> float:
    try:
        parsed = float(val)
    except (TypeError, ValueError):
        return default
    return max(min_val, min(max_val, parsed))

def load_config():
    if not os.path.exists(CONFIG_FILE):
        default_cfg = {
            "repeatAlert": [1.5, 3, 4.5],
            "server": {"host": "0.0.0.0"},
            "ui": {"port": 8122, "password": "122", "user_hash": "", "password_changed": False, "alarm_mode": "full"},
            "credentials": {"base_url": "https://feuerwehr.einsatz.or.at", "username": "", "password": ""},
            "connection": {"reconnect_hours": 19},
            "audio": {
                "tts_mode": "local",
                "tts_mode_selected": False,
                "voice": DEFAULT_LOCAL_VOICE,
                "rate": DEFAULT_LOCAL_RATE,
                "external_voice": DEFAULT_EXTERNAL_VOICE,
                "external_rate": DEFAULT_EXTERNAL_RATE,
                "local_voice": DEFAULT_LOCAL_VOICE,
                "local_rate": DEFAULT_LOCAL_RATE,
                "local_sentence_silence": DEFAULT_LOCAL_SENTENCE_SILENCE,
                "local_noise_scale": DEFAULT_LOCAL_NOISE_SCALE,
                "local_noise_w_scale": DEFAULT_LOCAL_NOISE_W_SCALE,
                "local_normalize_audio": DEFAULT_LOCAL_NORMALIZE_AUDIO,
                "gain_db": 9,
                "gong_pause_sec": 1,
                "output_device": ""
            },
            "logging": {"file": "log.json", "retention_days": 365},
            "gongs": [
                {"id": 1, "name": "Einsatz", "is_alarm": True},
                {"id": 2, "name": "Folgeeinsatz", "is_alarm": True},
                {"id": 3, "name": "Jugend-Einsatz", "is_alarm": True},
                {"id": 4, "name": "Durchsage", "is_alarm": False},
                {"id": 5, "name": "Durchsage (ÖBB)", "is_alarm": False}
            ],
            "text_processing": {
                "abbreviations": {
                    "Pol": "Polizei", "verm.": "vermutlich", "vmlt.": "vermutlich", "EO": "Einsatzort",
                    "EL": "Einsatzleiter", ".OG": "Obergeschoss", "RD": "Rettungsdienst", "RK": "Rotes Kreuz",
                    "BMA": "Brandmeldeanlage", "med.": "medizinischer", "OG": "Obergeschoss", "GH": "Gasthaus",
                    "KH": "Krankenhaus", "kg": "Kilogramm", "TP": "Treffpunkt"
                },
                "keyword_mapping": {
                    "BMA": "Brandmeldealarm", "T UNWETTER": "Unwettereinsatz", "T SCHADSTOFF": "Schadstoffeinsatz",
                    "T VU": "Verkehrsunfall", "T PERSON": "Technischer Einsatz, Person in Gefahr",
                    "WASSER": "Wasserdiensteinsatz", "FLUGNOT": "Notlage Luftfahrzeug",
                    "T WASSER": "Technischer Einsatz auf Gewässer", "T PERSON WASSER": "Personenrettung auf Gewässer"
                },
                "address_replacements": {
                    ">": "Fahrtrichtung", "UFT": "Unterflurtrasse", "AS": "Anschlussstelle", "Km": "Kilometer"
                }
            },
            "webhook": {"url": ""},
            "wake_on_lan": {"macs": "", "port": 9},
            "telemetry": {"enabled": True, "instance_id": str(uuid.uuid4())}
        }
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(default_cfg, f, indent=4, ensure_ascii=False)
        logger.info(f"{CONFIG_FILE} wurde mit Standardwerten erstellt.")

    with open(CONFIG_FILE, "r", encoding="utf-8") as f:
        c = json.load(f)

    config_changed = False

    if "audio" not in c or not isinstance(c["audio"], dict):
        c["audio"] = {}
        config_changed = True
    audio = c["audio"]

    # Upgrade/Migration für Sprachmodus: bisher laufende Konfiguration beibehalten
    voice = str(audio.get("voice", "") or "").strip()
    if "tts_mode" not in audio or audio.get("tts_mode") not in ("external", "local"):
        if not voice or voice in VALID_PIPER_VOICES or voice.startswith("de_DE-") or voice.endswith(".onnx"):
            audio["tts_mode"] = "local"
        else:
            audio["tts_mode"] = "external"
        config_changed = True

    if "tts_mode_selected" not in audio:
        audio["tts_mode_selected"] = False
        config_changed = True

    if not audio.get("external_voice"):
        audio["external_voice"] = voice if (audio["tts_mode"] == "external" and voice and not voice.startswith("de_DE-")) else DEFAULT_EXTERNAL_VOICE
        config_changed = True
    if not audio.get("external_rate"):
        audio["external_rate"] = audio.get("rate", DEFAULT_EXTERNAL_RATE) if audio["tts_mode"] == "external" else DEFAULT_EXTERNAL_RATE
        config_changed = True

    if not audio.get("local_voice") or audio.get("local_voice") not in VALID_PIPER_VOICES:
        base_voice = voice[:-5] if voice.endswith(".onnx") else voice
        audio["local_voice"] = base_voice if (base_voice in VALID_PIPER_VOICES) else DEFAULT_LOCAL_VOICE
        config_changed = True
    if not audio.get("local_rate"):
        audio["local_rate"] = audio.get("rate", DEFAULT_LOCAL_RATE) if audio["tts_mode"] == "local" else DEFAULT_LOCAL_RATE
        config_changed = True

    if "local_sentence_silence" not in audio:
        audio["local_sentence_silence"] = DEFAULT_LOCAL_SENTENCE_SILENCE
        config_changed = True
    if "local_noise_scale" not in audio:
        audio["local_noise_scale"] = DEFAULT_LOCAL_NOISE_SCALE
        config_changed = True
    if "local_noise_w_scale" not in audio:
        audio["local_noise_w_scale"] = DEFAULT_LOCAL_NOISE_W_SCALE
        config_changed = True
    if "local_normalize_audio" not in audio:
        audio["local_normalize_audio"] = DEFAULT_LOCAL_NORMALIZE_AUDIO
        config_changed = True

    if audio["tts_mode"] == "local":
        base_voice = voice[:-5] if voice.endswith(".onnx") else voice
        if base_voice not in VALID_PIPER_VOICES:
            audio["voice"] = audio["local_voice"] if audio["local_voice"] in VALID_PIPER_VOICES else DEFAULT_LOCAL_VOICE
            config_changed = True
    else:
        if not voice or voice.startswith("de_DE-"):
            audio["voice"] = audio["external_voice"] or DEFAULT_EXTERNAL_VOICE
            config_changed = True

    if "rate" not in audio:
        audio["rate"] = audio["external_rate"] if audio["tts_mode"] == "external" else audio["local_rate"]
        config_changed = True

    if "telemetry" not in c or not isinstance(c["telemetry"], dict):
        c["telemetry"] = {"enabled": True, "instance_id": str(uuid.uuid4())}
        config_changed = True
    else:
        if "enabled" not in c["telemetry"]:
            c["telemetry"]["enabled"] = True
            config_changed = True
        raw_iid = str(c["telemetry"].get("instance_id") or "").strip()
        try:
            uuid.UUID(raw_iid)
        except Exception:
            c["telemetry"]["instance_id"] = str(uuid.uuid4())
            config_changed = True

    if "version" not in c:
        try:
            cwd = os.path.dirname(os.path.abspath(__file__))
            tag = subprocess.check_output(
                ["git", "-c", "safe.directory=*", "describe", "--tags", "--abbrev=0"],
                cwd=cwd,
                text=True,
                stderr=subprocess.DEVNULL,
                timeout=5,
            ).strip()
            c["version"] = tag if tag else "v1.0.0"
        except Exception:
            c["version"] = "v1.0.0"
        config_changed = True

    if config_changed:
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(c, f, indent=4, ensure_ascii=False)

    return c

def save_config(cfg_data):
    global cfg
    cfg = cfg_data
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg_data, f, indent=4, ensure_ascii=False)

cfg = load_config()

LOG_FILE = cfg["logging"]["file"]
TTS_TEMP_FILE = "tts_temp.wav"

logger = logging.getLogger("durchsage")
logger.setLevel(logging.DEBUG)
syslog_formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
syslog_handler = TimedRotatingFileHandler("system.log", when="midnight", interval=1, backupCount=30, encoding="utf-8")
syslog_handler.setFormatter(syslog_formatter)
logger.addHandler(syslog_handler)
console_handler = logging.StreamHandler()
console_handler.setFormatter(syslog_formatter)
logger.addHandler(console_handler)

# Globale Exception-Hooks für absolute Sicherheit, dass nichts ungeloggt bleibt
def handle_exception(exc_type, exc_value, exc_traceback):
    if issubclass(exc_type, KeyboardInterrupt):
        sys.__excepthook__(exc_type, exc_value, exc_traceback)
        return
    logger.critical("Uncaught exception", exc_info=(exc_type, exc_value, exc_traceback))

sys.excepthook = handle_exception

def handle_unraisable(unraisable):
    logger.critical(f"Unraisable exception: {unraisable.err_msg}", exc_info=(unraisable.exc_type, unraisable.exc_value, unraisable.exc_traceback))

sys.unraisablehook = handle_unraisable

def handle_thread_exception(args):
    logger.critical(f"Uncaught exception in thread {args.thread.name}", exc_info=(args.exc_type, args.exc_value, args.exc_traceback))

threading.excepthook = handle_thread_exception

# =============================================================================
# 0. SYSTEM TRAY (WINDOWS ONLY)
# =============================================================================
tray_icon = None

if platform.system() == "Windows":
    try:
        import pystray
        from PIL import Image, ImageDraw

        def create_tray_image(color):
            img = Image.new('RGBA', (64, 64), color=(0, 0, 0, 0))
            dc = ImageDraw.Draw(img)
            dc.ellipse((8, 8, 56, 56), fill=color)
            return img

        def stop_from_tray(icon, item):
            logger.info("System Tray: Beenden angefordert.")
            icon.stop()
            os._exit(0)
            
        def open_web_from_tray(icon, item):
            try:
                # Port is normally loaded from config, we'll try to read it later or use a default
                port = 8122
                try:
                    with open("config.json", "r", encoding="utf-8") as f:
                        c = json.load(f)
                        if "ui" in c and "port" in c["ui"]:
                            port = c["ui"]["port"]
                except: pass
                webbrowser.open(f"http://localhost:{port}")
            except Exception as e:
                logger.error(f"Fehler beim Öffnen des Web-Interfaces: {e}")

        tray_menu = pystray.Menu(
            pystray.MenuItem('Web-Interface öffnen', open_web_from_tray),
            pystray.MenuItem('Beenden', stop_from_tray)
        )
        
        tray_icon = pystray.Icon("AlarmDurchsageServer", create_tray_image("orange"), "Alarm Durchsage Server (Startet...)", menu=tray_menu)
        tray_icon.run_detached()
        
    except ImportError:
        logger.warning("pystray oder Pillow fehlt. System Tray Icon wird nicht angezeigt.")
    except Exception as e:
        logger.error(f"Fehler beim Starten des System Tray Icons: {e}")

def update_tray_status(color, text):
    if tray_icon is not None:
        try:
            tray_icon.icon = create_tray_image(color)
            tray_icon.title = f"Alarm Durchsage Server ({text})"
        except Exception as e:
            logger.error(f"Fehler beim Update des Tray Icons: {e}")

@asynccontextmanager
async def lifespan(app: FastAPI):
    cfg_live = load_config()
    yield
    logger.info("Lifespan Shutdown: Beende Audio...")
    if pygame and pygame.mixer.get_init():
        try: pygame.mixer.quit()
        except Exception as e:
            logger.exception("Unhandled exception ignored:")

app = FastAPI(title="Alarmdurchsage Server Web UI", lifespan=lifespan)

@app.exception_handler(Exception)
async def global_fastapi_exception_handler(request: Request, exc: Exception):
    logger.exception(f"Unhandled FastAPI Exception on {request.url}")
    return Response(status_code=500, content="Internal Server Error")

# Globale Objekte & Locks
alarm_queue = queue.Queue()
stop_event = threading.Event()
reconnect_wakeup_event = threading.Event()
http_session = requests.Session()
sio = socketio.Client(logger=False, engineio_logger=False, reconnection=True)
last_disconnect_time = None
connection_error_msg = None

log_lock = threading.Lock()
timers_lock = threading.Lock()
auth_lock = threading.Lock()
tts_pkg_lock = threading.Lock()
edge_tts_upgrade_lock = threading.Lock()
last_edge_tts_upgrade_ts = 0.0
active_timers = []
processed_alarm_ids = set()
processed_alarm_ids_lock = threading.Lock()
last_alarm_lock = threading.Lock()
last_alarm_info = {"id": None, "timestamp": 0}
test_alarm_active_until = 0

# Simple Auth Token Management
active_sessions = {}

# =============================================================================
# 2. AUDIO INITIALISIERUNG
# =============================================================================

def ensure_mixer():
    if not pygame.mixer.get_init():
        pygame.mixer.pre_init(44100, -16, 2, 4096)
        try:
            cfg_live = load_config()
            audio_device = cfg_live.get("audio", {}).get("output_device", "").strip()
            if audio_device:
                try:
                    pygame.mixer.init(devicename=audio_device)
                except Exception as e:
                    logger.exception(f"Audio Init mit Device '{audio_device}' fehlgeschlagen (), versuche Standard...")
                    pygame.mixer.init()
            else:
                pygame.mixer.init()
            # Pygame mixer volume for sounds
            logger.info(f"Audio-System initialisiert. Device: {audio_device or 'Standard'}")
        except Exception as e:
            logger.exception(f"Audio Init endgültig fehlgeschlagen: ")

ensure_mixer()

# =============================================================================
# 3. HELPER: NETZWERK & API
# =============================================================================

def has_fwei_credentials(cfg_live=None) -> bool:
    if cfg_live is None:
        cfg_live = load_config()
    creds = cfg_live.get("credentials", {})
    username = str(creds.get("username", "") or "").strip()
    password = str(creds.get("password", "") or "").strip()
    return bool(username and password)

def robust_api_get(url):
    if not has_fwei_credentials():
        return None
    try:
        resp = http_session.get(url, timeout=5)
        if resp.status_code == 401:
            logger.warning("401 Unauthorized bei LAWZ API erkannt. Starte Re-Login...")
            with auth_lock:
                if login_external():
                    logger.info("Re-Login erfolgreich. Wiederhole Request...")
                    resp = http_session.get(url, timeout=5)
                else:
                    logger.error("Re-Login fehlgeschlagen!")
                    return None
        resp.raise_for_status()
        return resp.json()
    except Exception as e:
        logger.exception(f"Fehler bei {url}: ")
        return None

def get_department_status_data():
    cfg_live = load_config()
    if not has_fwei_credentials(cfg_live):
        return None
    ts = int(time.time() * 1000)
    base_url = cfg_live.get("credentials", {}).get("base_url", "https://feuerwehr.einsatz.or.at").rstrip("/")
    url = f"{base_url}/status/resources?_t={ts}"
    data = robust_api_get(url)
    if data:
        try:
            return data["data"][0]["department"]
        except (KeyError, IndexError):
            pass
    return None

def fetch_single_mission_details(mission_id):
    cfg_live = load_config()
    if not has_fwei_credentials(cfg_live):
        return None
    ts = int(time.time() * 1000)
    base_url = cfg_live.get("credentials", {}).get("base_url", "https://feuerwehr.einsatz.or.at").rstrip("/")
    url = f"{base_url}/alert?alertId={mission_id}&_={ts}"
    logger.info(f"Hole Update von LAWZ für Einsatz ID {mission_id}...")
    return robust_api_get(url)

# =============================================================================
# 4. SOCKET.IO EVENT HANDLER
# =============================================================================

@sio.event
def connect():
    global last_disconnect_time, connection_error_msg
    last_disconnect_time = None
    connection_error_msg = None
    logger.info(f"Socket.io Verbunden. Session ID: {sio.sid}")
    sio.emit("refresh")

@sio.event
def disconnect():
    global last_disconnect_time
    if last_disconnect_time is None:
        last_disconnect_time = time.time()
    logger.info("Socket.io Verbindung getrennt.")

@sio.on("update")
def socket_update(data):
    sio.emit("refresh")

@sio.on("action")
def socket_action(data):
    if not isinstance(data, dict): return
    if not data.get("externalId"): return
    if "übung" in data.get("type", "").lower(): return

    try:
        process_alarm_logic(data)
    except Exception as e:
        logger.exception(f"Fehler bei Verarbeitung des Socket Actions: ")

# =============================================================================
# 5. LOGGING
# =============================================================================

class EinsatzPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: Union[int, str]
    type: Optional[str] = None
    description: Optional[str] = None
    placeLAWZ: Optional[str] = None
    additionalAddressInfo: Optional[str] = None

def clean_old_logs(logs):
    cfg_live = load_config()
    try:
        retention = int(cfg_live.get("logging", {}).get("retention_days", 365))
    except Exception:
        retention = 365
    
    if retention == -1:
        return logs
        
    cutoff = datetime.now() - timedelta(days=retention)
    clean = []
    for entry in logs:
        try:
            ts_str = entry.get("detectionTime")
            if ts_str:
                dt = datetime.fromisoformat(ts_str)
                if dt > cutoff: clean.append(entry)
            else: clean.append(entry)
        except ValueError: clean.append(entry)
    return clean

def log_event(data):
    if isinstance(data, BaseModel):
        data = data.model_dump()

    with log_lock:
        logs = []
        if os.path.exists(LOG_FILE):
            try:
                with open(LOG_FILE, "r", encoding="utf-8") as f:
                    logs = json.load(f)
            except Exception: logs = []

        data["detectionTime"] = datetime.now().isoformat()
        logs.append(data)
        logs = clean_old_logs(logs)

        with open(LOG_FILE, "w", encoding="utf-8") as f:
            json.dump(logs, f, indent=4, ensure_ascii=False)

def is_event_processed(einsatz_id):
    if not einsatz_id: return False
    with log_lock:
        if not os.path.exists(LOG_FILE): return False
        try:
            with open(LOG_FILE, "r", encoding="utf-8") as f:
                logs = json.load(f)
                for entry in logs:
                    if str(entry.get("id")) == str(einsatz_id):
                        return True
        except Exception: return False
    return False

# =============================================================================
# 6. TEXT & TTS
# =============================================================================

def expand_units(text: str) -> str:
    if not text: return ""
    text = re.sub(r'(\d+(?:[.,]\d+)?)\s*t\b', lambda m: m.group(1).replace('.', ',') + " Tonnen", text)
    text = re.sub(r'(\d+(?:[.,]\d+)?)\s*L\b', lambda m: m.group(1).replace('.', ',') + " Liter", text)
    text = re.sub(r'(\d+(?:[.,]\d+)?)\s*km\b', lambda m: m.group(1).replace('.', ',') + " Kilometer", text)
    text = re.sub(r'(\d+(?:[.,]\d+)?)\s*m\b', lambda m: m.group(1).replace('.', ',') + " Meter", text)
    return text

def normalize_text(text: str) -> str:
    if not text: return ""
    text = re.sub(r"(\+?\d{1,3}[\s\-]?)?(\(?\d{2,4}\)?[\s\-]?)(\d{2,4}[\s\-]?){2,4}", "", text)
    
    cfg_live = load_config()
    abbreviations = cfg_live.get("text_processing", {}).get("abbreviations", {})
    for abk, ersatz in abbreviations.items():
        text = re.sub(rf"\b{re.escape(abk)}(?!\w)", ersatz, text, flags=re.IGNORECASE)
    
    return " ".join(expand_units(text).split())

# Globale Variablen für das geladene Piper-Sprachmodell & Bibliotheks-Management
global_voice = None
global_voice_name = None

def ensure_tts_library(mode: str) -> bool:
    """Stellt sicher, dass die benötigte TTS-Bibliothek (edge-tts oder piper-tts) installiert ist."""
    with tts_pkg_lock:
        if mode == "external":
            try:
                import edge_tts  # noqa: F401
                return True
            except ImportError:
                logger.info("Paket 'edge-tts' fehlt. Installiere automatisch...")
                try:
                    subprocess.run(
                        [sys.executable, "-m", "pip", "install", "--upgrade", "--no-cache-dir", "edge-tts"],
                        check=True,
                        timeout=120,
                    )
                    importlib.invalidate_caches()
                    import edge_tts  # noqa: F401
                    logger.info("Paket 'edge-tts' erfolgreich installiert.")
                    return True
                except Exception as e:
                    logger.error(f"Fehler beim Installieren von 'edge-tts': {e}")
                    return False
        else:
            try:
                from piper.voice import PiperVoice  # noqa: F401
                from piper.config import SynthesisConfig  # noqa: F401
                return True
            except ImportError:
                logger.info("Paket 'piper-tts' fehlt. Installiere automatisch...")
                try:
                    subprocess.run(
                        [sys.executable, "-m", "pip", "install", "--no-cache-dir", "piper-tts"],
                        check=True,
                        timeout=180,
                    )
                    importlib.invalidate_caches()
                    from piper.voice import PiperVoice  # noqa: F401
                    from piper.config import SynthesisConfig  # noqa: F401
                    logger.info("Paket 'piper-tts' erfolgreich installiert.")
                    return True
                except Exception as e:
                    logger.error(f"Fehler beim Installieren von 'piper-tts': {e}")
                    return False

def upgrade_edge_tts_and_reload(force: bool = False) -> bool:
    """Aktualisiert edge-tts per pip und lädt das Modul live im laufenden Prozess neu."""
    global last_edge_tts_upgrade_ts
    with edge_tts_upgrade_lock:
        now = time.time()
        if not force and (now - last_edge_tts_upgrade_ts) < 600:
            logger.info("edge-tts Update wurde erst vor Kurzem versucht (Rate-Limit aktiv). Überspringe erneutes Update.")
            return False
        last_edge_tts_upgrade_ts = now
        logger.warning("edge-tts Fehler erkannt. Versuche automatisches Update von 'edge-tts'...")
        try:
            subprocess.run(
                [sys.executable, "-m", "pip", "install", "--upgrade", "--no-cache-dir", "edge-tts"],
                check=True,
                timeout=120,
            )
            for mod_name in [m for m in list(sys.modules.keys()) if m == "edge_tts" or m.startswith("edge_tts.")]:
                sys.modules.pop(mod_name, None)
            importlib.invalidate_caches()
            import edge_tts
            logger.info(f"edge-tts erfolgreich aktualisiert und neu geladen (Version: {getattr(edge_tts, '__version__', 'unbekannt')}).")
            return True
        except Exception as e:
            logger.error(f"Automatisches Update von 'edge-tts' fehlgeschlagen: {e}")
            return False

def get_piper_voice(model_name: str):
    global global_voice, global_voice_name
    if not ensure_tts_library("local"):
        raise RuntimeError("piper-tts ist nicht verfügbar.")
    from piper.voice import PiperVoice
    if global_voice is None or global_voice_name != model_name:
        logger.info(f"Lade Sprachmodell {model_name} in den Arbeitsspeicher...")
        global_voice = PiperVoice.load(model_name)
        global_voice_name = model_name
    return global_voice

def format_stichwort(original: str) -> str:
    if not original: return ""
    
    # Fix für "VU", da Piper es als "Wu" ausspricht. Ersetzt es durch "Fau U"
    # Das Stichwort ist der Teil vor dem Komma (z.B. "T VU 3, ...")
    parts = original.split(",", 1)
    if parts:
        stichwort_words = parts[0].strip().split()
        if len(stichwort_words) >= 2 and stichwort_words[1].upper() == "VU":
            stichwort_words[1] = "Fau U"
            parts[0] = " ".join(stichwort_words)
            original = ", ".join(parts)
            
    o = " ".join(original.split())
    u = o.upper()
    
    kategorie = "Einsatz!" 
    cfg_live = load_config()
    mapping = cfg_live.get("text_processing", {}).get("keyword_mapping", {})
    found_mapping = False
    
    for key, klartext in mapping.items():
        if u.startswith(key.upper()): 
            kategorie = f"{klartext}!"
            found_mapping = True
            break
    
    if not found_mapping:
        if re.match(r"^[BF]\d*", u): 
            kategorie = "Brandeinsatz!"
        elif u.startswith("T"): 
            kategorie = "Technischer Einsatz!"
            
    return expand_units(f"{kategorie} {o}!")


def create_announcement_text(data: dict) -> str:
    stichwort = format_stichwort(data.get("type", ""))
    
    adresse_raw = data.get("additionalAddressInfo", "")
    desc = normalize_text(data.get("description", ""))
    gemeinde = data.get("placeLAWZ", "")

    addr = adresse_raw
    cfg_live = load_config()
    addr_replacements = cfg_live.get("text_processing", {}).get("address_replacements", {})
    if addr:
        for search, replace in addr_replacements.items():
            addr = addr.replace(search, replace)
        lines = [l.strip() for l in addr.splitlines() if l.strip()]
        addr_full = ", ".join(lines)
    else:
        addr_full = ""

    parts = []
    if stichwort: parts.append(stichwort)
    if addr_full: parts.append(addr_full + "!")
    if gemeinde: parts.append(f"Gemeinde {gemeinde}!")
    if desc: parts.append(f"Information: {desc}")

    return " ".join(parts)

def ensure_tts_model(voice_setting=None):
    if not voice_setting:
        cfg_live = load_config()
        voice_setting = cfg_live.get("audio", {}).get("voice", "de_DE-thorsten-medium")
        
    model_name = voice_setting + ".onnx" if not voice_setting.endswith(".onnx") else voice_setting
    json_name = model_name + ".json"
    
    # Pruefen ob die endgueltigen Dateien schon da sind
    if os.path.exists(model_name) and os.path.exists(json_name):
        return True
        
    if os.path.exists(model_name + ".tmp"):
        logger.info("Download läuft bereits in einem anderen Thread. Warte...")
        for _ in range(120):
            time.sleep(1)
            if os.path.exists(model_name) and os.path.exists(json_name):
                return True

    # Parse voice id and quality
    base_name = model_name.replace(".onnx", "")
    parts = base_name.split("-")
    if len(parts) >= 3:
        voice_id = parts[1]
        quality = parts[2]
    else:
        voice_id = "thorsten"
        quality = "medium"
        
    logger.info(f"Downloading Piper TTS model {model_name}... Bitte warten.")
    try:
        import ssl
        import certifi
        try:
            # Verwende die von pip installierte Zertifikatsdatenbank (certifi) fuer alle Downloads
            ssl._create_default_https_context = lambda: ssl.create_default_context(cafile=certifi.where())
        except Exception as e:
            logger.warning(f"Konnte Zertifikatsdatenbank nicht laden: {e}")
            
        # Lade in temporaere Dateien herunter
        urllib.request.urlretrieve(f"https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/de/de_DE/{voice_id}/{quality}/{model_name}", model_name + ".tmp")
        urllib.request.urlretrieve(f"https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/de/de_DE/{voice_id}/{quality}/{json_name}", json_name + ".tmp")
        
        # Umbenennen nach erfolgreichem Download (verhindert korrupte Modelle bei parallelem Zugriff)
        os.rename(model_name + ".tmp", model_name)
        os.rename(json_name + ".tmp", json_name)
        
        logger.info("Download abgeschlossen.")
        
        # Modell direkt in den RAM vorladen
        try:
            get_piper_voice(model_name)
        except:
            pass
            
        return True
    except Exception as e:
        logger.error(f"Fehler beim Herunterladen des Sprachmodells: {e}")
        if os.path.exists(model_name + ".tmp"): os.remove(model_name + ".tmp")
        if os.path.exists(json_name + ".tmp"): os.remove(json_name + ".tmp")
        return False

async def _generate_piper_tts(text, filename, cfg_live, voice_override=None, rate_override=None):
    if not ensure_tts_library("local"):
        logger.error("piper-tts Bibliothek konnte nicht geladen/installiert werden.")
        return None
    from piper.config import SynthesisConfig

    audio_cfg = cfg_live.get("audio", {})
    voice_setting = voice_override or audio_cfg.get("local_voice") or audio_cfg.get("voice") or DEFAULT_LOCAL_VOICE
    if voice_setting not in VALID_PIPER_VOICES:
        voice_setting = DEFAULT_LOCAL_VOICE
    if not ensure_tts_model(voice_setting):
        return None

    model_name = voice_setting + ".onnx" if not voice_setting.endswith(".onnx") else voice_setting

    # Sprechgeschwindigkeit berechnen (-10% bedeutet 10% langsamer)
    rate_str = rate_override or audio_cfg.get("rate") or audio_cfg.get("local_rate") or DEFAULT_LOCAL_RATE
    rate_val = 0
    if isinstance(rate_str, str) and "%" in rate_str:
        try:
            rate_val = int(rate_str.replace("%", "").replace("+", "").strip())
        except ValueError:
            pass

    speed_factor = 1.0 + (rate_val / 100.0)
    if speed_factor <= 0.1:
        speed_factor = 0.1
    length_scale = 1.0 / speed_factor

    sentence_silence = _clamp_float(audio_cfg.get("local_sentence_silence", DEFAULT_LOCAL_SENTENCE_SILENCE), DEFAULT_LOCAL_SENTENCE_SILENCE, 0.0, 5.0)
    noise_scale = _clamp_float(audio_cfg.get("local_noise_scale", DEFAULT_LOCAL_NOISE_SCALE), DEFAULT_LOCAL_NOISE_SCALE, 0.0, 1.0)
    noise_w_scale = _clamp_float(audio_cfg.get("local_noise_w_scale", DEFAULT_LOCAL_NOISE_W_SCALE), DEFAULT_LOCAL_NOISE_W_SCALE, 0.0, 1.0)
    normalize_audio = bool(audio_cfg.get("local_normalize_audio", DEFAULT_LOCAL_NORMALIZE_AUDIO))

    syn_params = inspect.signature(SynthesisConfig).parameters
    syn_kwargs = {"length_scale": length_scale}
    if "noise_scale" in syn_params:
        syn_kwargs["noise_scale"] = noise_scale
    if "noise_w_scale" in syn_params:
        syn_kwargs["noise_w_scale"] = noise_w_scale
    if "normalize_audio" in syn_params:
        syn_kwargs["normalize_audio"] = normalize_audio
    has_sentence_silence_param = "sentence_silence" in syn_params
    if has_sentence_silence_param:
        syn_kwargs["sentence_silence"] = sentence_silence
    syn_config = SynthesisConfig(**syn_kwargs)

    fd, temp_wav = tempfile.mkstemp(suffix=".wav")
    os.close(fd)
    try:
        try:
            voice = get_piper_voice(model_name)
        except Exception as e:
            logger.warning(f"Sprachmodell {model_name} ist defekt oder unvollständig. Erzwinge Neu-Download... ({e})")
            for p in (model_name, model_name + ".json"):
                if os.path.exists(p):
                    try:
                        os.remove(p)
                    except OSError:
                        pass
            ensure_tts_model(voice_setting)
            global global_voice, global_voice_name
            global_voice = None
            global_voice_name = None
            voice = get_piper_voice(model_name)

        with wave.open(temp_wav, "wb") as wav_file:
            if has_sentence_silence_param or sentence_silence <= 0.0:
                voice.synthesize_wav(text, wav_file, syn_config=syn_config)
            else:
                wav_file.setframerate(voice.config.sample_rate)
                wav_file.setsampwidth(2)
                wav_file.setnchannels(1)
                silence_bytes = b"\x00" * (int(voice.config.sample_rate * sentence_silence) * 2)
                for idx, audio_chunk in enumerate(voice.synthesize(text, syn_config=syn_config)):
                    if idx > 0 and silence_bytes:
                        wav_file.writeframes(silence_bytes)
                    wav_file.writeframes(audio_chunk.audio_int16_bytes)

        if os.path.exists(temp_wav) and os.path.getsize(temp_wav) > 0:
            sound = AudioSegment.from_file(temp_wav)
            sound += audio_cfg.get("gain_db", 9)
            sound.export(filename, format="wav")
            return filename
    except Exception:
        logger.exception("FFmpeg fehlt oder Pydub/Piper Fehler! Verarbeitung abgebrochen.")
    finally:
        if os.path.exists(temp_wav):
            try:
                os.remove(temp_wav)
            except OSError:
                pass
    return None

async def _generate_edge_tts(text, filename, cfg_live):
    if not ensure_tts_library("external"):
        return None

    audio_cfg = cfg_live.get("audio", {})
    voice = str(audio_cfg.get("voice") or audio_cfg.get("external_voice") or DEFAULT_EXTERNAL_VOICE).strip()
    if not voice or voice.startswith("de_DE-"):
        voice = str(audio_cfg.get("external_voice") or DEFAULT_EXTERNAL_VOICE).strip()
    rate = str(audio_cfg.get("rate") or audio_cfg.get("external_rate") or DEFAULT_EXTERNAL_RATE).strip()

    async def _attempt_save(target_mp3: str):
        import edge_tts
        communicate = edge_tts.Communicate(text=text, voice=voice, rate=rate)
        await asyncio.wait_for(communicate.save(target_mp3), timeout=20.0)
        if not os.path.exists(target_mp3) or os.path.getsize(target_mp3) == 0:
            raise RuntimeError("Leere Audio-Datei von edge-tts erhalten.")

    fd, temp_mp3 = tempfile.mkstemp(suffix=".mp3")
    os.close(fd)
    try:
        try:
            await _attempt_save(temp_mp3)
        except Exception as first_err:
            logger.warning(f"edge-tts Aufruf fehlgeschlagen ({type(first_err).__name__}: {first_err}). Prüfe Update...")
            upgraded = await asyncio.to_thread(upgrade_edge_tts_and_reload)
            if not upgraded:
                logger.warning("Starte einmaligen Retry ohne Update...")
            await _attempt_save(temp_mp3)

        sound = AudioSegment.from_file(temp_mp3)
        sound += audio_cfg.get("gain_db", 9)
        sound.export(filename, format="wav")
        return filename
    except Exception:
        logger.exception("edge-tts Generierung endgültig fehlgeschlagen:")
        return None
    finally:
        if os.path.exists(temp_mp3):
            try:
                os.remove(temp_mp3)
            except OSError:
                pass

async def generate_tts(text, filename):
    if not text or not text.strip():
        return None

    if os.path.exists(filename):
        try:
            os.remove(filename)
        except Exception:
            logger.exception("Unhandled exception ignored:")

    cfg_live = load_config()
    tts_mode = cfg_live.get("audio", {}).get("tts_mode", "local")
    try:
        if tts_mode == "external":
            res = await _generate_edge_tts(text, filename, cfg_live)
            if res:
                return res
            # Sicherheits-Fallback: Falls extern fehlschlägt und lokal bereits ein Modell liegt
            local_voice = cfg_live.get("audio", {}).get("local_voice", DEFAULT_LOCAL_VOICE)
            local_model = local_voice + ".onnx" if not local_voice.endswith(".onnx") else local_voice
            if os.path.exists(local_model) and os.path.exists(local_model + ".json"):
                logger.warning(f"Externes TTS nicht erreichbar — nutze einmaligen Offline-Fallback mit lokalem Modell '{local_voice}'.")
                return await _generate_piper_tts(
                    text,
                    filename,
                    cfg_live,
                    voice_override=local_voice,
                    rate_override=cfg_live.get("audio", {}).get("local_rate", DEFAULT_LOCAL_RATE),
                )
            return None
        return await _generate_piper_tts(text, filename, cfg_live)
    except Exception:
        logger.exception("TTS Fehler:")
        return None

# =============================================================================
# 7. AUDIO WORKER
# =============================================================================

def play_file_blocking(filepath):
    if stop_event.is_set() or not os.path.exists(filepath):
        return
    ensure_mixer()
    if not pygame.mixer.get_init():
        return
    try:
        # Verwende Sound anstelle von music, um das Audio komplett in den RAM zu laden.
        # Dies verhindert abgehakte Wiedergabe (Stottern) auf schwachen Systemen (z.B. Raspberry Pi)
        # wenn die CPU / SD-Karte ausgelastet ist.
        sound = pygame.mixer.Sound(filepath)
        channel = sound.play()
        while channel.get_busy():
            if stop_event.is_set():
                channel.stop()
                break
            time.sleep(0.05)
    except Exception:
        logger.exception(f"Playback Fehler bei {filepath}: ")

def worker_loop():
    logger.info("Audio-Warteschlange (Worker) gestartet.")
    
    while True:
        try:
            item = alarm_queue.get()
            stop_event.clear()

            if item == "CLEAR":
                if pygame.mixer.get_init(): pygame.mixer.stop()
                alarm_queue.task_done()
                continue
            
            # sound_mode: "full", "gong_only", "speech_only", "mute"
            text, gong_id, sound_mode = item
            
            cfg_live = load_config()
            pause_sec = cfg_live["audio"].get("gong_pause_sec", 1.0)

            if sound_mode == "mute":
                logger.info("Modus 'Stumm'. Überspringe Audio-Ausgabe komplett.")
                alarm_queue.task_done()
                continue

            tts_file = "tts.wav"
            play_file = None
            
            def run_tts():
                nonlocal play_file
                play_file = asyncio.run(generate_tts(text, tts_file))
                
            tts_thread = None
            if sound_mode in ["full", "speech_only"] and text:
                logger.info(f"Starte TTS-Generierung asynchron für Text: {text}")
                tts_thread = threading.Thread(target=run_tts)
                tts_thread.start()

            if stop_event.is_set():
                alarm_queue.task_done()
                continue

            # Gong abspielen (während TTS im Hintergrund generiert wird)
            if str(gong_id) not in ["0", "-1"] and sound_mode != "speech_only":
                gong_file = os.path.join("gongs", f"{gong_id}.mp3")
                if os.path.exists(gong_file):
                    logger.info(f"Spiele Gong Datei: {gong_file}")
                    play_file_blocking(gong_file)
                
                if stop_event.wait(pause_sec):
                    alarm_queue.task_done()
                    continue
                
            if tts_thread:
                # Warten, bis TTS-Generierung abgeschlossen ist, bevor die Durchsage startet
                tts_thread.join()

            if stop_event.is_set():
                alarm_queue.task_done()
                continue

            # Durchsage abspielen
            if sound_mode in ["full", "speech_only"] and text and play_file:
                logger.info(f"Spiele TTS Durchsage Datei: {play_file}")
                play_file_blocking(play_file)
            elif sound_mode in ["full", "speech_only"] and text and not play_file:
                logger.error("Überspringe Sprachausgabe, da TTS Datei nicht fehlerfrei generiert werden konnte (FFmpeg fehlt?).")

            alarm_queue.task_done()

        except Exception as e:
            logger.exception(f"Fehler im Audio-Worker-Ablauf: ")
            alarm_queue.task_done()

threading.Thread(target=worker_loop, daemon=True).start()

# =============================================================================
# 8. LOGIK & WIEDERHOLUNGEN
# =============================================================================

def get_test_alarm_payload(mission_id: str) -> dict:
    return {
        "id": mission_id,
        "type": "T SONDERLAGE,\nTest Einsatz",
        "additionalAddressInfo": "Burgplatz 1! Musterstadt",
        "placeLAWZ": "Musterstadt",
        "description": "Test der Alarmdurchsage.",
        "is_test": True
    }

def execute_repeated_announcement(mission_id, initial_payload=None, initial_text=None):
    global active_timers
    with timers_lock:
        active_timers = [t for t in active_timers if t.is_alive()]

    if stop_event.is_set():
        logger.info(f"Wiederholung für Einsatz ID {mission_id} abgebrochen (Stop-Event aktiv).")
        return

    fresh_data = None
    if str(mission_id).startswith("test_alarm"):
        fresh_data = get_test_alarm_payload(mission_id)
    else:
        try:
            fresh_data = fetch_single_mission_details(mission_id)
            if fresh_data and isinstance(fresh_data.get("data"), dict):
                fresh_data = fresh_data["data"]
        except Exception as e:
            logger.warning(f"Konnte Update von LAWZ für Einsatz ID {mission_id} nicht abrufen: {e}")

    text = None
    if fresh_data and isinstance(fresh_data, dict) and fresh_data.get("type"):
        text = create_announcement_text(fresh_data)

    if not text:
        if initial_text:
            text = initial_text
        elif initial_payload:
            text = create_announcement_text(initial_payload)

    if text:
        logger.info(f"Spiele REPEAT Durchsage für ID {mission_id}: {text}")
        cfg_live = load_config()
        alarm_mode = cfg_live.get("ui", {}).get("alarm_mode", "full")
        alarm_queue.put((text, -1, alarm_mode)) # -1 für keinen Gong bei Wiederholung
    else:
        logger.warning(f"Kein Text für REPEAT Durchsage ID {mission_id} ermittelbar.")

def process_alarm_logic(data_dict: dict):
    stop_event.clear()
    einsatz_id = data_dict.get("id")
    
    if einsatz_id:
        einsatz_id_str = str(einsatz_id)
        with processed_alarm_ids_lock:
            if einsatz_id_str in processed_alarm_ids or is_event_processed(einsatz_id):
                processed_alarm_ids.add(einsatz_id_str)
                logger.info(f"Alarm mit ID {einsatz_id} ignoriert, da bereits verarbeitet (Duplikat).")
                return {"status": "Duplicate", "id": einsatz_id}
            processed_alarm_ids.add(einsatz_id_str)

    logger.info(f"Verarbeite neuen Einsatz: ID {einsatz_id}, Typ: {data_dict.get('type')}")
    text = create_announcement_text(data_dict)
    
    # -------------------------------------------------------------------------
    # Statuscode- & Gong-Ermittlung (Neueinsatz [Gong 1] vs Folgeeinsatz [Gong 2])
    # -------------------------------------------------------------------------
    is_test = data_dict.get("is_test", False)
    is_followup = False

    if not is_test:
        dept_info = get_department_status_data()
        
        # Methode 1: Falls die Feuerwehr Zugriff auf das Statuscode-Feature hat bzw. das aktiviert ist
        if dept_info and "state" in dept_info:
            dept_state = dept_info.get("state")
            # State 2 = Einsatzbereit im Rüsthaus (kein aktiver Einsatz) -> Neueinsatz
            # State != 2 (z.B. 3, 4) = Bereits im Einsatz -> Folgeeinsatz
            if dept_state != 2:
                is_followup = True
            logger.info(f"[Methode 1 - FWEI Statuscode aktiv] Department State ist {dept_state}. Einsatz ID {einsatz_id} als {'Folgeeinsatz' if is_followup else 'Neueinsatz'} gewertet.")
        else:
            # Methode 2: Für Feuerwehren, die noch nicht das Statusmeldesystem nutzen (60-Minuten-Zeitfenster)
            # Der 1. Einsatz gilt als Neueinsatz, alle weiteren Einsätze innerhalb von 60 Minuten als Folgeeinsatz
            now = time.time()
            with last_alarm_lock:
                if last_alarm_info["timestamp"] and (now - last_alarm_info["timestamp"] < 3600) and str(last_alarm_info["id"]) != str(einsatz_id):
                    is_followup = True
                elif not last_alarm_info["timestamp"]:
                    try:
                        with log_lock:
                            if os.path.exists(LOG_FILE):
                                with open(LOG_FILE, "r", encoding="utf-8") as f:
                                    logs = json.load(f)
                                    for entry in reversed(logs):
                                        if entry.get("detectionTime") and str(entry.get("id")) != str(einsatz_id) and not entry.get("is_test", False):
                                            dt = datetime.fromisoformat(entry["detectionTime"])
                                            if (datetime.now() - dt).total_seconds() < 3600:
                                                is_followup = True
                                            break
                    except Exception:
                        pass

            logger.info(f"[Methode 2 - Kein Statusmeldesystem aktiv] Verwende 60min-Zeitfenster: Einsatz ID {einsatz_id} als {'Folgeeinsatz (innerhalb 60min)' if is_followup else 'Neueinsatz'} gewertet.")

        # Aktualisiere Zeitstempel des letzten realen Einsatzes
        with last_alarm_lock:
            last_alarm_info["id"] = einsatz_id
            last_alarm_info["timestamp"] = time.time()

    gong_id = 2 if is_followup else 1
    logger.info(f"Ausgewählter Gong für Einsatz ID {einsatz_id}: Gong {gong_id} ({'Folgeeinsatz' if is_followup else 'Einsatz'})")

    data_dict["durchsage_text"] = text
    data_dict["gong_used"] = gong_id
    
    # 1. Abspielen
    cfg_live = load_config()
    alarm_mode = cfg_live.get("ui", {}).get("alarm_mode", "full")
    alarm_queue.put((text, gong_id, alarm_mode))
    
    # 2. Loggen
    log_event(data_dict)
    
    # 3. Webhook Aufruf (bei jedem Einsatz)
    webhook_url = cfg_live.get("webhook", {}).get("url", "")
    if webhook_url:
        def call_webhook(url):
            try:
                logger.info(f"Rufe Webhook auf: {url}")
                requests.get(url, timeout=5)
            except Exception as e:
                logger.exception(f"Fehler beim Webhook-Aufruf: ")
        threading.Thread(target=call_webhook, args=(webhook_url,), daemon=True).start()

    # 4. Wake on LAN (bei jedem Einsatz)
    wol_macs = cfg_live.get("wake_on_lan", {}).get("macs", "")
    if wol_macs:
        def send_wol(mac_str):
            import socket
            import binascii
            
            # Ermittle Broadcast Adresse
            broadcast_ip = "255.255.255.255"
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                s.connect(("8.8.8.8", 80))
                local_ip = s.getsockname()[0]
                s.close()
                parts = local_ip.split('.')
                if len(parts) == 4:
                    broadcast_ip = f"{parts[0]}.{parts[1]}.{parts[2]}.255"
            except Exception:
                pass
                
            port = int(cfg_live.get("wake_on_lan", {}).get("port", 9))
            
            for mac in mac_str.split(","):
                mac_clean = mac.strip().replace(':', '').replace('-', '')
                if len(mac_clean) == 12:
                    try:
                        data = b'FF' * 6 + (mac_clean * 16).encode()
                        send_data = binascii.unhexlify(data)
                        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
                        sock.sendto(send_data, (broadcast_ip, port))
                        sock.close()
                        logger.info(f"WoL Magic Packet gesendet an: {mac.strip()} (IP: {broadcast_ip}:{port})")
                    except Exception as e:
                        logger.exception(f"Fehler beim Senden des WoL Packets an {mac.strip()}: ")
        threading.Thread(target=send_wol, args=(wol_macs,), daemon=True).start()

    # 5. Wiederholungen planen (für jeden realen oder Test-Einsatz)
    repeats = cfg_live.get("repeatAlert", []) 
    if isinstance(repeats, str):
        repeats = [x.strip() for x in repeats.split(",") if x.strip()]
    if repeats and isinstance(repeats, list):
        for minuten in repeats:
            try:
                min_val = float(minuten)
                delay_sec = min_val * 60
                if delay_sec > 0:
                    t = threading.Timer(delay_sec, execute_repeated_announcement, args=(einsatz_id, data_dict, text))
                    t.daemon = True
                    with timers_lock:
                        active_timers.append(t)
                    t.start()
                    logger.info(f"Wiederholung für Einsatz ID {einsatz_id} in {min_val} Minute(n) ({int(delay_sec)}s) geplant.")
            except (ValueError, TypeError) as e:
                logger.warning(f"Ungültiger Wiederholungs-Wert '{minuten}': {e}")

    return {"status": "Processed", "gong": gong_id, "text": text}

# =============================================================================
# 9. SERVER & ENDPOINTS
# =============================================================================

def scheduled_reconnect_loop():
    cfg_live = load_config()
    hours = 19
    interval_seconds = hours * 3600
    
    while True:
        time.sleep(interval_seconds)
        if sio.connected:
            try:
                sio.disconnect()
            except Exception as e:
                logger.exception("Unhandled exception ignored:")

def login_external():
    cfg_live = load_config()
    if not has_fwei_credentials(cfg_live):
        return False
    try:
        resp = http_session.post(
            f"{cfg_live['credentials']['base_url']}/login",
            data={
                "username": cfg_live["credentials"]["username"],
                "password": cfg_live["credentials"]["password"],
                "persistent": "true",
                "sessionName": "DurchsageServer"
            },
            timeout=30
        )
        resp.raise_for_status()
        return True
    except Exception as e:
        logger.exception(f"Login failed: {e}")
        return False

# --- WEB UI API ENDPOINTS ---

class LoginData(BaseModel):
    password: str

async def verify_session(session_token: Optional[str] = Cookie(None)):
    if session_token not in active_sessions:
        raise HTTPException(status_code=401, detail="Unauthorized")
    return True

async def verify_admin_session(session_token: Optional[str] = Cookie(None)):
    if session_token not in active_sessions or active_sessions[session_token] != "admin":
        raise HTTPException(status_code=401, detail="Unauthorized (Admin only)")
    return True

@app.post("/api/login")
def api_login(data: LoginData, response: Response):
    cfg_live = load_config()
    user_hash = cfg_live["ui"].get("user_hash", "")
    audio_cfg = cfg_live.get("audio", {})
    
    if data.password == cfg_live["ui"]["password"]:
        token = secrets.token_hex(32)
        active_sessions[token] = "admin"
        response.set_cookie(key="session_token", value=token, httponly=True, samesite='lax')
        return {
            "status": "ok",
            "password_changed": cfg_live["ui"]["password_changed"],
            "role": "admin",
            "tts_mode_selected": bool(audio_cfg.get("tts_mode_selected", False)),
            "tts_mode": audio_cfg.get("tts_mode", "local"),
        }
    elif user_hash and data.password == user_hash:
        token = secrets.token_hex(32)
        active_sessions[token] = "user"
        response.set_cookie(key="session_token", value=token, httponly=True, samesite='lax')
        return {
            "status": "ok",
            "password_changed": True,
            "role": "user",
            "tts_mode_selected": True,
            "tts_mode": audio_cfg.get("tts_mode", "local"),
        }
        
    raise HTTPException(status_code=401, detail="Falsches Passwort")

@app.post("/api/logout")
def api_logout(response: Response, session_token: Optional[str] = Cookie(None)):
    if session_token in active_sessions:
        del active_sessions[session_token]
    response.delete_cookie("session_token")
    return {"status": "ok"}

@app.get("/api/auth_status")
def api_auth_status(session_token: Optional[str] = Cookie(None)):
    cfg_live = load_config()
    audio_cfg = cfg_live.get("audio", {})
    if session_token in active_sessions:
        role = active_sessions[session_token]
        return {
            "authenticated": True,
            "password_changed": cfg_live["ui"]["password_changed"],
            "role": role,
            "tts_mode_selected": bool(audio_cfg.get("tts_mode_selected", False)) if role == "admin" else True,
            "tts_mode": audio_cfg.get("tts_mode", "local"),
            "boot_id": SERVER_BOOT_ID,
        }
    return {"authenticated": False, "boot_id": SERVER_BOOT_ID}

def _get_git_branch(cwd: str) -> str:
    try:
        return subprocess.check_output(
            ["git", "-c", "safe.directory=*", "rev-parse", "--abbrev-ref", "HEAD"],
            cwd=cwd,
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=5,
        ).strip()
    except Exception:
        return ""


@app.get("/api/update_check")
def api_update_check(session_token: Optional[str] = Cookie(None)):
    if session_token not in active_sessions or active_sessions.get(session_token) != "admin":
        raise HTTPException(status_code=401, detail="Unauthorized (Admin only)")
    
    cfg_live = load_config()
    current_version = cfg_live.get("version", "v1.0.0")
    cwd = os.path.dirname(os.path.abspath(__file__))

    if _get_git_branch(cwd) == "dev":
        try:
            local_sha = subprocess.check_output(
                ["git", "-c", "safe.directory=*", "rev-parse", "HEAD"],
                cwd=cwd,
                text=True,
                stderr=subprocess.DEVNULL,
                timeout=5,
            ).strip()
            local_short = local_sha[:7] if local_sha else "unknown"

            remote_sha = ""
            commit_message = ""
            try:
                resp = requests.get("https://api.github.com/repos/Jupiter79/alarm_durchsage/commits/dev", timeout=15)
                if resp.status_code == 200:
                    c_data = resp.json()
                    remote_sha = str(c_data.get("sha", "") or "").strip()
                    commit_message = str(c_data.get("commit", {}).get("message", "") or "").strip()
            except Exception:
                pass

            if not remote_sha:
                try:
                    ls_out = subprocess.check_output(
                        ["git", "-c", "safe.directory=*", "ls-remote", "origin", "refs/heads/dev"],
                        cwd=cwd,
                        text=True,
                        stderr=subprocess.DEVNULL,
                        timeout=10,
                    ).strip()
                    if ls_out:
                        remote_sha = ls_out.split()[0].strip()
                except Exception:
                    pass

            if remote_sha and local_sha and remote_sha != local_sha:
                # Prüfen, ob remote_sha bereits in lokalem HEAD enthalten ist (z. B. wenn lokal unpushte Commits existieren)
                already_in_head = subprocess.run(
                    ["git", "-c", "safe.directory=*", "merge-base", "--is-ancestor", remote_sha, "HEAD"],
                    cwd=cwd,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=5,
                ).returncode == 0
                update_available = not already_in_head
                notes = commit_message
                if update_available:
                    try:
                        cmp_resp = requests.get(
                            f"https://api.github.com/repos/Jupiter79/alarm_durchsage/compare/{local_sha}...dev",
                            timeout=15,
                        )
                        if cmp_resp.status_code == 200:
                            commits = cmp_resp.json().get("commits", [])
                            if isinstance(commits, list) and commits:
                                commits_desc = list(reversed(commits))
                                if len(commits_desc) == 1:
                                    single_msg = str(commits_desc[0].get("commit", {}).get("message", "") or "").strip()
                                    if single_msg:
                                        notes = single_msg
                                else:
                                    lines = [f"Neue Änderungen auf dev ({len(commits_desc)} Commits):", ""]
                                    for c_item in commits_desc:
                                        c_sha = str(c_item.get("sha", "") or "")[:7]
                                        c_msg = str(c_item.get("commit", {}).get("message", "") or "").strip()
                                        if not c_msg:
                                            continue
                                        msg_lines = c_msg.splitlines()
                                        lines.append(f"- {c_sha}: {msg_lines[0]}")
                                        for extra_line in msg_lines[1:]:
                                            lines.append(f"  {extra_line}" if extra_line.strip() else "")
                                    notes = "\n".join(lines).strip()
                    except Exception:
                        pass
                return {
                    "current": f"dev ({local_short})",
                    "latest": f"dev ({remote_sha[:7]})",
                    "update_available": update_available,
                    "branch": "dev",
                    "notes": notes,
                }

            return {
                "current": f"dev ({local_short})",
                "latest": f"dev ({(remote_sha or local_sha)[:7]})",
                "update_available": False,
                "branch": "dev",
                "notes": commit_message,
            }
        except Exception:
            logger.exception("Fehler beim Prüfen auf dev-Updates:")
            return {"current": current_version, "latest": current_version, "update_available": False, "branch": "dev"}

    # Simple SemVer comparison (v1.0.1 -> (1, 0, 1))
    def parse_ver(v):
        try: return tuple(map(int, str(v).lstrip('v').split('.')))
        except: return (0,0,0)

    def _format_release_block(r_item, include_header: bool):
        tag = str(r_item.get("tag_name", "") or "").strip()
        r_name = str(r_item.get("name", "") or "").strip()
        r_body = str(r_item.get("body", "") or "").strip()
        if not include_header:
            if r_name and r_name != tag and r_body:
                return f"{r_name}\n\n{r_body}"
            return r_body or r_name or tag
        if r_body:
            first_line = r_body.splitlines()[0]
            if tag and tag in first_line:
                return r_body
            header = r_name if (r_name and tag in r_name) else (tag or r_name)
            return f"{header}\n\n{r_body}" if header else r_body
        return r_name or tag

    try:
        cur_tuple = parse_ver(current_version)
        resp = requests.get("https://api.github.com/repos/Jupiter79/alarm_durchsage/releases?per_page=30", timeout=15)
        if resp.status_code == 200:
            releases = resp.json()
            if isinstance(releases, list):
                valid_releases = [
                    r for r in releases
                    if isinstance(r, dict)
                    and not r.get("draft")
                    and not r.get("prerelease")
                    and str(r.get("tag_name", "") or "").strip().startswith("v")
                ]
                valid_releases.sort(key=lambda r: parse_ver(r.get("tag_name", "")), reverse=True)
                if valid_releases:
                    latest_version = str(valid_releases[0].get("tag_name", current_version) or current_version).strip()
                    newer_releases = [r for r in valid_releases if parse_ver(r.get("tag_name", "")) > cur_tuple]
                    update_available = bool(newer_releases)
                    if len(newer_releases) > 1:
                        blocks = [_format_release_block(r, True) for r in newer_releases]
                        release_notes = "\n\n----------------------------------------\n\n".join(b for b in blocks if b)
                    elif len(newer_releases) == 1:
                        release_notes = _format_release_block(newer_releases[0], False)
                    else:
                        release_notes = _format_release_block(valid_releases[0], False)
                    return {
                        "current": current_version,
                        "latest": latest_version,
                        "update_available": update_available,
                        "notes": release_notes,
                    }

        # Fallback auf /releases/latest
        resp = requests.get("https://api.github.com/repos/Jupiter79/alarm_durchsage/releases/latest", timeout=15)
        if resp.status_code == 200:
            r_data = resp.json()
            latest_version = str(r_data.get("tag_name", current_version) or current_version).strip()
            release_notes = _format_release_block(r_data, False)
            is_newer = parse_ver(latest_version) > cur_tuple
            update_available = (is_newer and latest_version.startswith("v"))
            return {"current": current_version, "latest": latest_version, "update_available": update_available, "notes": release_notes}
    except Exception as e:
        logger.exception(f"Fehler beim Prüfen auf Updates: ")
    return {"current": current_version, "latest": current_version, "update_available": False}

def _detect_install_type(cwd: str) -> str:
    env_type = str(os.environ.get("INSTALL_TYPE", "") or "").strip().lower()
    if not env_type:
        env_path = os.path.join(cwd, ".env")
        if os.path.exists(env_path):
            try:
                with open(env_path, "r", encoding="utf-8", errors="ignore") as f:
                    for line in f:
                        if line.strip().startswith("INSTALL_TYPE="):
                            env_type = line.split("=", 1)[1].strip().strip('"').strip("'").lower()
                            break
            except Exception:
                pass
    if env_type:
        return re.sub(r"[^a-z0-9_-]", "", env_type)[:32] or "unknown"
    if os.path.exists("/run/.containerenv"):
        return "linux_podman"
    if os.path.exists("/.dockerenv"):
        return "linux_docker"
    sys_name = platform.system()
    if sys_name == "Windows":
        return "windows_portable" if "python-embed" in str(sys.executable or "").lower() else "windows_native"
    if sys_name == "Linux":
        return "linux_native"
    return "other"


def _build_telemetry_payload(cfg_live: dict) -> dict:
    cwd = os.path.dirname(os.path.abspath(__file__))
    audio = cfg_live.get("audio", {}) if isinstance(cfg_live.get("audio"), dict) else {}
    ui = cfg_live.get("ui", {}) if isinstance(cfg_live.get("ui"), dict) else {}
    creds = cfg_live.get("credentials", {}) if isinstance(cfg_live.get("credentials"), dict) else {}
    webhook = cfg_live.get("webhook", {}) if isinstance(cfg_live.get("webhook"), dict) else {}
    wol = cfg_live.get("wake_on_lan", {}) if isinstance(cfg_live.get("wake_on_lan"), dict) else {}
    tel = cfg_live.get("telemetry", {}) if isinstance(cfg_live.get("telemetry"), dict) else {}
    repeats = cfg_live.get("repeatAlert", [])
    gongs = cfg_live.get("gongs", [])

    branch = _get_git_branch(cwd)
    channel = "dev" if branch == "dev" else "release"
    version_str = str(cfg_live.get("version", "unknown") or "unknown").strip()
    if channel == "dev" and not version_str.startswith("dev-"):
        try:
            short_sha = subprocess.check_output(
                ["git", "-c", "safe.directory=*", "rev-parse", "--short", "HEAD"],
                cwd=cwd,
                text=True,
                stderr=subprocess.DEVNULL,
                timeout=5,
            ).strip()
            if short_sha:
                version_str = f"dev-{short_sha}"
        except Exception:
            pass
    if isinstance(repeats, list):
        repeat_count = len(repeats)
    elif isinstance(repeats, str):
        repeat_count = len([x for x in repeats.split(",") if x.strip()])
    else:
        repeat_count = 0
    raw_voice = str(audio.get("voice", "") or "").strip()
    safe_voice = re.sub(r"[^A-Za-z0-9._-]", "", raw_voice)[:64]
    raw_rate = str(audio.get("rate", "") or "").strip()
    safe_rate = re.sub(r"[^A-Za-z0-9+%-]", "", raw_rate)[:16]
    alarm_mode = str(ui.get("alarm_mode", "full") or "full").strip().lower()
    if alarm_mode not in ("full", "gong_only", "speech_only", "mute"):
        alarm_mode = "full"
    tts_mode = str(audio.get("tts_mode", "local") or "local").strip().lower()
    if tts_mode not in ("external", "local"):
        tts_mode = "local"

    return {
        "instance_id": str(tel.get("instance_id", "") or "").strip(),
        "version": version_str[:32],
        "channel": channel,
        "os": platform.system().lower()[:24],
        "arch": platform.machine().lower()[:24],
        "install_type": _detect_install_type(cwd),
        "python_version": platform.python_version()[:16],
        "tts_mode": tts_mode,
        "tts_mode_selected": bool(audio.get("tts_mode_selected", False)),
        "tts_voice": safe_voice,
        "tts_rate": safe_rate,
        "alarm_mode": alarm_mode,
        "gain_db": _clamp_float(audio.get("gain_db", 9), 9.0, -30.0, 40.0),
        "gong_pause_sec": _clamp_float(audio.get("gong_pause_sec", 1), 1.0, 0.0, 30.0),
        "gong_count": len(gongs) if isinstance(gongs, list) else 0,
        "repeat_count": repeat_count,
        "has_credentials": bool(str(creds.get("username", "") or "").strip() and str(creds.get("password", "") or "").strip()),
        "has_webhook": bool(str(webhook.get("url", "") or "").strip()),
        "has_wol": bool(str(wol.get("macs", "") or "").strip()),
        "has_custom_output_device": bool(str(audio.get("output_device", "") or "").strip()),
        "password_changed": bool(ui.get("password_changed", False)),
        "network_management_enabled": (
            platform.system() == "Linux"
            and shutil.which("nmcli") is not None
            and os.environ.get("NETWORK_MANAGEMENT_DISABLED", "false").lower() != "true"
        ),
        "local_normalize_audio": bool(audio.get("local_normalize_audio", DEFAULT_LOCAL_NORMALIZE_AUDIO)),
        "local_sentence_silence": _clamp_float(audio.get("local_sentence_silence", DEFAULT_LOCAL_SENTENCE_SILENCE), DEFAULT_LOCAL_SENTENCE_SILENCE, 0.0, 5.0),
        "uptime_hours": round(max(0.0, (time.time() - SERVER_START_TIME) / 3600.0), 2),
    }


def send_telemetry_heartbeat(cfg_override: Optional[dict] = None) -> bool:
    try:
        cfg_live = cfg_override if isinstance(cfg_override, dict) else load_config()
        tel = cfg_live.get("telemetry", {})
        if not isinstance(tel, dict) or not bool(tel.get("enabled", True)):
            return False
        if not tel.get("instance_id"):
            return False
        payload = _build_telemetry_payload(cfg_live)
        resp = requests.post(
            TELEMETRY_URL,
            json=payload,
            timeout=15,
            headers={
                "Content-Type": "application/json",
                "User-Agent": f"AlarmDurchsage/{payload.get('version', 'unknown')}",
            },
        )
        if resp.status_code != 200:
            logger.debug(f"Telemetrie-Heartbeat abgelehnt (HTTP {resp.status_code}): {resp.text[:200]}")
            return False
        return True
    except Exception as e:
        logger.debug(f"Telemetrie-Heartbeat übersprungen: {e}")
        return False


def telemetry_loop():
    time.sleep(15)
    while True:
        send_telemetry_heartbeat()
        time.sleep(TELEMETRY_INTERVAL_SECONDS)


def _resolve_latest_release_tag(cwd: str) -> str:
    try:
        resp = requests.get("https://api.github.com/repos/Jupiter79/alarm_durchsage/releases/latest", timeout=15)
        if resp.status_code == 200:
            tag = str(resp.json().get("tag_name") or "").strip()
            if tag:
                return tag
        else:
            logger.warning(f"GitHub Release-Abfrage lieferte HTTP {resp.status_code}, prüfe Git-Tags als Fallback...")
    except Exception as req_err:
        logger.warning(f"GitHub Release-Abfrage fehlgeschlagen ({req_err}), prüfe Git-Tags als Fallback...")

    # Fallback: neuester SemVer-Tag vom Remote
    try:
        ls_out = subprocess.check_output(
            ["git", "-c", "safe.directory=*", "ls-remote", "--tags", "--refs", "https://github.com/Jupiter79/alarm_durchsage.git"],
            cwd=cwd,
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=15,
        ).splitlines()
        tags = []
        for line in ls_out:
            parts = line.split("\t")
            if len(parts) == 2 and parts[1].startswith("refs/tags/"):
                tags.append(parts[1].replace("refs/tags/", "").strip())
        def _ver_key(v):
            nums = re.findall(r"\d+", v)
            return tuple(int(n) for n in nums[:4]) if nums else (0,)
        if tags:
            tags.sort(key=_ver_key, reverse=True)
            logger.info(f"Verwende neuesten Remote-Git-Tag als Release-Fallback: {tags[0]}")
            return tags[0]
    except Exception:
        pass

    # Sekundärer Fallback: lokaler Git-Tag
    try:
        tag_out = subprocess.check_output(
            ["git", "-c", "safe.directory=*", "tag", "--sort=-v:refname"],
            cwd=cwd,
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=10,
        ).splitlines()
        for t in tag_out:
            t = t.strip()
            if t:
                logger.info(f"Verwende neuesten lokalen Git-Tag als Release-Fallback: {t}")
                return t
    except Exception:
        pass

    raise RuntimeError("Konnte keine aktuelle Release-Version ermitteln.")


def _read_update_status(cwd: str) -> dict:
    path = os.path.join(cwd, UPDATE_STATUS_FILE)
    if not os.path.exists(path):
        return {
            "state": "idle",
            "percent": 0,
            "step": "",
            "target_version": "",
            "error": "",
            "logs": [],
            "boot_id": SERVER_BOOT_ID,
        }
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            raise ValueError("Invalid update status JSON")
        data.setdefault("state", "idle")
        data.setdefault("percent", 0)
        data.setdefault("step", "")
        data.setdefault("target_version", "")
        data.setdefault("error", "")
        data.setdefault("logs", [])
        data["boot_id"] = SERVER_BOOT_ID
        return data
    except Exception:
        return {
            "state": "idle",
            "percent": 0,
            "step": "",
            "target_version": "",
            "error": "",
            "logs": [],
            "boot_id": SERVER_BOOT_ID,
        }


def _write_update_status(
    cwd: str,
    state: str,
    percent: int,
    step: str,
    target_version: Optional[str] = None,
    error: str = "",
    log_line: Optional[str] = None,
    reset: bool = False,
):
    with _update_status_lock:
        path = os.path.join(cwd, UPDATE_STATUS_FILE)
        now_ts = time.time()
        stamp = datetime.now().strftime("%H:%M:%S")
        prev = {}
        if not reset and os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    prev = json.load(f)
                if not isinstance(prev, dict):
                    prev = {}
            except Exception:
                prev = {}
        logs = [] if reset else list(prev.get("logs", []))
        msg = (log_line if log_line is not None else step).strip()
        if msg:
            entry = f"[{stamp}] {msg}"
            if not logs or not logs[-1].endswith(f"] {msg}"):
                logs.append(entry)
            if len(logs) > 30:
                logs = logs[-30:]

        payload = {
            "state": state,
            "percent": max(0, min(100, int(percent))),
            "step": step,
            "target_version": target_version if target_version is not None else prev.get("target_version", ""),
            "started_at": now_ts if reset else prev.get("started_at", now_ts),
            "updated_at": now_ts,
            "error": error,
            "logs": logs,
            "boot_id": SERVER_BOOT_ID,
        }
        tmp_path = path + ".tmp"
        try:
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2, ensure_ascii=False)
            os.replace(tmp_path, path)
        except Exception as e:
            logger.debug(f"Konnte update_status.json nicht schreiben: {e}")


@app.get("/api/update_status")
def api_update_status(session_token: Optional[str] = Cookie(None)):
    if session_token not in active_sessions or active_sessions.get(session_token) != "admin":
        raise HTTPException(status_code=401, detail="Unauthorized (Admin only)")
    cwd = os.path.dirname(os.path.abspath(__file__))
    status_data = _read_update_status(cwd)
    try:
        cfg_live = load_config()
        status_data["current_version"] = cfg_live.get("version", "unknown")
    except Exception:
        status_data["current_version"] = "unknown"
    return status_data


def _prepare_clean_update_staging(cwd: str, staging_dir: str, is_dev_branch: bool, progress_cb=None) -> str:
    if os.path.exists(staging_dir):
        shutil.rmtree(staging_dir, ignore_errors=True)

    repo_url = "https://github.com/Jupiter79/alarm_durchsage.git"
    logger.info(f"Erstelle saubere Neu-Installation im Staging-Ordner: {staging_dir}")
    if progress_cb:
        progress_cb(20, "Lade aktuelle Version von GitHub herunter (frischer Klon)...", None)
    subprocess.run(
        ["git", "-c", "safe.directory=*", "clone", repo_url, staging_dir],
        check=True,
        capture_output=True,
        text=True,
        timeout=180,
    )

    def run_staging_git(args):
        subprocess.run(
            ["git", "-c", "safe.directory=*"] + args,
            check=True,
            cwd=staging_dir,
            capture_output=True,
            text=True,
            timeout=120,
        )

    if is_dev_branch:
        if progress_cb:
            progress_cb(35, "Wechsle auf Branch 'dev'...", "dev")
        run_staging_git(["fetch", "origin", "dev"])
        run_staging_git(["checkout", "dev"])
        run_staging_git(["reset", "--hard", "origin/dev"])
        short_sha = subprocess.check_output(
            ["git", "-c", "safe.directory=*", "rev-parse", "--short", "HEAD"],
            cwd=staging_dir,
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=10,
        ).strip()
        resolved_version = f"dev-{short_sha}" if short_sha else "dev"
    else:
        if progress_cb:
            progress_cb(32, "Ermittle neuestes Release...", None)
        target_tag = _resolve_latest_release_tag(cwd)
        if progress_cb:
            progress_cb(38, f"Wechsle auf Release {target_tag}...", target_tag)
        run_staging_git(["fetch", "--tags", "--force"])
        run_staging_git(["checkout", target_tag])
        resolved_version = target_tag

    # Einheitliche Dateirechte für bessere Docker-Build-Cache-Treffer
    for cache_rel in ("requirements.txt", "Dockerfile", "docker-compose.yml"):
        fp = os.path.join(staging_dir, cache_rel)
        if os.path.exists(fp):
            try:
                os.chmod(fp, 0o644)
            except Exception:
                pass

    # Integritätsprüfung vor dem Ersetzen der Live-Installation
    required_files = [
        "durchsage.py",
        "requirements.txt",
        os.path.join("static", "app.js"),
        os.path.join("static", "index.html"),
    ]
    for rel in required_files:
        if not os.path.exists(os.path.join(staging_dir, rel)):
            raise RuntimeError(f"Unvollständiger Update-Download: '{rel}' fehlt im Staging-Ordner.")

    return resolved_version


def _copy_user_data_to_staging(src_dir: str, staging_dir: str, memory_cfg: Optional[dict], memory_log: Any, new_version: Optional[str]):
    # 1. config.json übernehmen (mit neuer Version)
    target_cfg = os.path.join(staging_dir, CONFIG_FILE)
    if isinstance(memory_cfg, dict):
        cfg_out = json.loads(json.dumps(memory_cfg))
        if new_version:
            cfg_out["version"] = new_version
        with open(target_cfg, "w", encoding="utf-8") as f:
            json.dump(cfg_out, f, indent=4, ensure_ascii=False)
    elif os.path.exists(os.path.join(src_dir, CONFIG_FILE)):
        shutil.copy2(os.path.join(src_dir, CONFIG_FILE), target_cfg)

    # 2. log.json übernehmen
    target_log = os.path.join(staging_dir, "log.json")
    if memory_log is not None:
        with open(target_log, "w", encoding="utf-8") as f:
            json.dump(memory_log, f, indent=4, ensure_ascii=False)
    elif os.path.exists(os.path.join(src_dir, "log.json")) and os.path.isfile(os.path.join(src_dir, "log.json")):
        shutil.copy2(os.path.join(src_dir, "log.json"), target_log)

    # 3. Eigene / angepasste Gongs vollständig übernehmen (neue Default-Gongs bleiben erhalten)
    src_gongs = os.path.join(src_dir, "gongs")
    dst_gongs = os.path.join(staging_dir, "gongs")
    if os.path.isdir(src_gongs):
        os.makedirs(dst_gongs, exist_ok=True)
        for entry in os.listdir(src_gongs):
            sp = os.path.join(src_gongs, entry)
            dp = os.path.join(dst_gongs, entry)
            if os.path.isfile(sp):
                shutil.copy2(sp, dp)

    # 4. Logs, Piper-Sprachmodelle und .env übernehmen
    for name in os.listdir(src_dir):
        sp = os.path.join(src_dir, name)
        dp = os.path.join(staging_dir, name)
        if not os.path.isfile(sp):
            continue
        if (
            name == "system.log"
            or name.startswith("system.log.")
            or name.endswith(".onnx")
            or name.endswith(".onnx.json")
            or name == ".env"
        ):
            shutil.copy2(sp, dp)

    # 5. .gitignore absichern (log.json / system.log niemals tracken)
    gitignore_path = os.path.join(staging_dir, ".gitignore")
    ignore_content = ""
    if os.path.exists(gitignore_path):
        with open(gitignore_path, "r", encoding="utf-8", errors="ignore") as f:
            ignore_content = f.read()
    additions = []
    if "log.json" not in ignore_content:
        additions.append("log.json")
    if "system.log" not in ignore_content:
        additions.append("system.log")
    if UPDATE_STATUS_FILE not in ignore_content:
        additions.append(UPDATE_STATUS_FILE)
    if additions:
        with open(gitignore_path, "a", encoding="utf-8") as f:
            f.write("\n" + "\n".join(additions) + "\n")

    # log.json im Staging aus dem Git-Index nehmen
    subprocess.run(
        ["git", "-c", "safe.directory=*", "rm", "--cached", "log.json"],
        cwd=staging_dir,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


@app.post("/api/update_run")
def api_update_run(session_token: Optional[str] = Cookie(None)):
    if session_token not in active_sessions or active_sessions.get(session_token) != "admin":
        raise HTTPException(status_code=401, detail="Unauthorized (Admin only)")

    cwd_init = os.path.dirname(os.path.abspath(__file__))
    cur_status = _read_update_status(cwd_init)
    if cur_status.get("state") in ("running", "restarting"):
        age = time.time() - float(cur_status.get("updated_at") or 0)
        if age < 600:
            return {"status": "Update läuft bereits", "already_running": True}

    _write_update_status(cwd_init, "running", 5, "Update wird vorbereitet...", target_version="", error="", reset=True)

    def run_update():
        logger.info("Starte Clean-Install-Update-Prozess...")
        cwd = os.path.dirname(os.path.abspath(__file__))
        staging_dir = ""
        latest_version = ""
        try:
            _write_update_status(cwd, "running", 10, "Sichere aktuelle Einstellungen und Protokolle...")
            # Benutzerdaten in Memory sichern
            memory_cfg = None
            memory_log = None
            try:
                memory_cfg = load_config()
            except Exception as e:
                logger.warning(f"Konnte config.json nicht in Memory laden: {e}")
            try:
                log_path = os.path.join(cwd, "log.json")
                if os.path.isfile(log_path):
                    with open(log_path, "r", encoding="utf-8") as f:
                        memory_log = json.load(f)
            except Exception as e:
                logger.warning(f"Konnte log.json nicht in Memory laden: {e}")

            is_dev_branch = (_get_git_branch(cwd) == "dev")
            is_docker = os.path.exists("/.dockerenv") or os.path.exists("/run/.containerenv")

            if is_docker:
                staging_dir = os.path.join(cwd, ".update_staging")
            else:
                staging_dir = os.path.join(tempfile.gettempdir(), f"alarm_update_staging_{os.getpid()}")

            def _progress(pct, msg, tv=None):
                _write_update_status(cwd, "running", pct, msg, target_version=tv)

            latest_version = _prepare_clean_update_staging(cwd, staging_dir, is_dev_branch, progress_cb=_progress)
            _write_update_status(cwd, "running", 45, f"Übertrage Konfiguration, Logs und eigene Gongs in {latest_version}...", target_version=latest_version)
            _copy_user_data_to_staging(cwd, staging_dir, memory_cfg, memory_log, latest_version)
            logger.info(f"Staging-Version '{latest_version}' vollständig vorbereitet inkl. aller Benutzerdaten & Gongs.")
            _write_update_status(cwd, "running", 52, f"Version {latest_version} vollständig vorbereitet.", target_version=latest_version)

            if is_docker:
                import shlex
                logger.info("Container-Installation erkannt. Führe sauberen Verzeichnis-Tausch & Container-Neubau durch...")
                meta = _inspect_current_container()
                cid = meta.get("container_id", "")
                img_id = meta.get("image_id", "")
                host_dir = meta.get("host_install_dir", "")

                # Primärpfad: Host-Helper via docker.sock + nsenter + systemd-run (atomarer Swap mit Rollback + 2-stufiges Build-vor-Recreate)
                if img_id and host_dir:
                    _write_update_status(cwd, "running", 55, "Starte Host-Update-Dienst für Container-Neubau...", target_version=latest_version)
                    q_host_dir = shlex.quote(host_dir)
                    q_new_dir = shlex.quote(f"{host_dir}_update_new")
                    q_old_dir = shlex.quote(f"{host_dir}_update_old")
                    q_staging = shlex.quote(f"{host_dir}/.update_staging")
                    q_cid = shlex.quote(cid)
                    q_ver = shlex.quote(latest_version)
                    update_sh = (
                        "#!/bin/bash\n"
                        "set -u\n"
                        'export PATH="/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:$PATH"\n'
                        'exec > >(tee -a /tmp/alarmdurchsage_update.log) 2>&1\n'
                        'echo "=== Clean-Install-Update gestartet: $(date) ==="\n'
                        f"HOST_DIR={q_host_dir}\n"
                        f"NEW_DIR={q_new_dir}\n"
                        f"OLD_DIR={q_old_dir}\n"
                        f"STAGING={q_staging}\n"
                        f"OLD_CID={q_cid}\n"
                        f"TARGET_VER={q_ver}\n"
                        'write_status() {\n'
                        '  local st="$1" pct="$2" step="$3" err="${4:-}"\n'
                        '  for d in "$OLD_DIR" "$HOST_DIR"; do\n'
                        '    if [ -d "$d" ]; then\n'
                        '      UPD_FILE="$d/update_status.json" UPD_ST="$st" UPD_PCT="$pct" UPD_STEP="$step" UPD_ERR="$err" UPD_VER="$TARGET_VER" python3 - << \'PYEOF\' 2>/dev/null || true\n'
                        'import json, os, time, datetime\n'
                        'p = os.environ["UPD_FILE"]\n'
                        'prev = {}\n'
                        'if os.path.exists(p):\n'
                        '    try:\n'
                        '        with open(p, "r", encoding="utf-8") as f: prev = json.load(f)\n'
                        '    except Exception: prev = {}\n'
                        'logs = list(prev.get("logs", []))\n'
                        'stamp = datetime.datetime.now().strftime("%H:%M:%S")\n'
                        'step = os.environ["UPD_STEP"]\n'
                        'if step and (not logs or not logs[-1].endswith("] " + step)):\n'
                        '    logs.append(f"[{stamp}] {step}")\n'
                        'logs = logs[-30:]\n'
                        'data = {\n'
                        '    "state": os.environ["UPD_ST"],\n'
                        '    "percent": int(os.environ["UPD_PCT"]),\n'
                        '    "step": step,\n'
                        '    "target_version": os.environ["UPD_VER"],\n'
                        '    "started_at": prev.get("started_at", time.time()),\n'
                        '    "updated_at": time.time(),\n'
                        '    "error": os.environ.get("UPD_ERR", ""),\n'
                        '    "logs": logs,\n'
                        '    "boot_id": prev.get("boot_id", "")\n'
                        '}\n'
                        'tmp = p + ".tmp"\n'
                        'with open(tmp, "w", encoding="utf-8") as f: json.dump(data, f, indent=2, ensure_ascii=False)\n'
                        'os.replace(tmp, p)\n'
                        'PYEOF\n'
                        '    fi\n'
                        '  done\n'
                        '}\n'
                        'append_syslog() {\n'
                        '  local msg="$1"\n'
                        '  if [ -d "$HOST_DIR" ]; then\n'
                        '    printf "%s - ERROR - %s\\n" "$(date "+%Y-%m-%d %H:%M:%S,000")" "$msg" >> "$HOST_DIR/system.log" 2>/dev/null || true\n'
                        '  fi\n'
                        '}\n'
                        'sleep 2\n'
                        'if [ ! -d "$STAGING" ]; then\n'
                        '  echo "FEHLER: Staging-Ordner fehlt: $STAGING"\n'
                        '  OLD_DIR="$HOST_DIR" write_status error 0 "Update fehlgeschlagen: Staging-Ordner fehlt." "$STAGING"\n'
                        '  append_syslog "Clean-Install-Update fehlgeschlagen: Staging-Ordner fehlt ($STAGING)"\n'
                        '  exit 1\n'
                        'fi\n'
                        'rm -rf "$NEW_DIR" "$OLD_DIR"\n'
                        'mv "$STAGING" "$NEW_DIR" || exit 1\n'
                        'if [ -f "$HOST_DIR/system.log" ]; then cp -f "$HOST_DIR/system.log" "$NEW_DIR/system.log" 2>/dev/null || true; fi\n'
                        'if [ -f "$HOST_DIR/update_status.json" ]; then cp -f "$HOST_DIR/update_status.json" "$NEW_DIR/update_status.json" 2>/dev/null || true; fi\n'
                        'if [ ! -f "$NEW_DIR/.env" ] || ! grep -q "=" "$NEW_DIR/.env" 2>/dev/null; then\n'
                        '  printf "NETWORK_MANAGEMENT_DISABLED=true\\nAUDIO_DEVICE_MOUNT=/dev/snd:/dev/snd\\nPULSE_SOCKET_MOUNT=/dev/null:/tmp/dummy_pulse\\nPULSE_COOKIE_MOUNT=/dev/null:/tmp/dummy_cookie\\nSDL_AUDIODRIVER=alsa\\n" > "$NEW_DIR/.env"\n'
                        'fi\n'
                        'mv "$HOST_DIR" "$OLD_DIR" || { mv "$NEW_DIR" "$STAGING" 2>/dev/null || true; exit 1; }\n'
                        'mv "$NEW_DIR" "$HOST_DIR" || { mv "$OLD_DIR" "$HOST_DIR"; exit 1; }\n'
                        'cd "$HOST_DIR" || { rm -rf "$HOST_DIR"; mv "$OLD_DIR" "$HOST_DIR"; exit 1; }\n'
                        'write_status running 60 "Baue Container-Image neu (kann auf dem Raspberry Pi 1-3 Min. dauern)..."\n'
                        'if docker compose version >/dev/null 2>&1; then COMPOSE="docker compose";\n'
                        'elif command -v docker-compose >/dev/null 2>&1; then COMPOSE="docker-compose";\n'
                        'elif command -v podman compose >/dev/null 2>&1; then COMPOSE="podman compose";\n'
                        'elif command -v podman-compose >/dev/null 2>&1; then COMPOSE="podman-compose";\n'
                        'else COMPOSE="docker compose"; fi\n'
                        'PROFILE_ARGS="--profile pi"\n'
                        'if ! $COMPOSE --profile pi config >/dev/null 2>&1; then PROFILE_ARGS=""; fi\n'
                        'BUILD_LOG="/tmp/alarmdurchsage_build.log"\n'
                        'if $COMPOSE $PROFILE_ARGS build > "$BUILD_LOG" 2>&1; then\n'
                        '  cat "$BUILD_LOG"\n'
                        '  write_status restarting 85 "Image fertig! Starte neuen Container..."\n'
                        '  if $COMPOSE $PROFILE_ARGS up -d --force-recreate >> "$BUILD_LOG" 2>&1; then\n'
                        '    write_status done 100 "Update auf $TARGET_VER erfolgreich abgeschlossen!"\n'
                        '    rm -rf "$OLD_DIR"\n'
                        '    echo "Clean-Install-Update erfolgreich abgeschlossen."\n'
                        '    exit 0\n'
                        '  fi\n'
                        '  echo "Erster up-Versuch fehlgeschlagen, entferne ggf. alten Container wegen Namenskonflikt..."\n'
                        '  docker rm -f alarmdurchsage-pi "$OLD_CID" >/dev/null 2>&1 || true\n'
                        '  if $COMPOSE $PROFILE_ARGS up -d >> "$BUILD_LOG" 2>&1; then\n'
                        '    write_status done 100 "Update auf $TARGET_VER erfolgreich abgeschlossen!"\n'
                        '    rm -rf "$OLD_DIR"\n'
                        '    echo "Clean-Install-Update nach Container-Ersetzung erfolgreich abgeschlossen."\n'
                        '    exit 0\n'
                        '  fi\n'
                        'fi\n'
                        'ERR_TAIL="$(tail -n 12 "$BUILD_LOG" 2>/dev/null | tr "\\n" " " | cut -c1-450)"\n'
                        'echo "FEHLER beim Docker-Update: $ERR_TAIL"\n'
                        'echo "Führe automatisches Rollback auf vorherigen Stand aus..."\n'
                        'cd /tmp\n'
                        'rm -rf "$HOST_DIR"\n'
                        'mv "$OLD_DIR" "$HOST_DIR"\n'
                        'OLD_DIR="$HOST_DIR"\n'
                        'write_status error 0 "Container-Neubau fehlgeschlagen – Rollback durchgeführt." "$ERR_TAIL"\n'
                        'append_syslog "Clean-Install-Update fehlgeschlagen (Rollback durchgeführt): $ERR_TAIL"\n'
                        'cd "$HOST_DIR" && ($COMPOSE $PROFILE_ARGS up -d || docker start "$OLD_CID" || true)\n'
                        'exit 1\n'
                    )
                    import base64
                    b64_script = base64.b64encode(update_sh.encode("utf-8")).decode("ascii")
                    host_cmd = (
                        f"echo '{b64_script}' | base64 -d > /tmp/alarm_durchsage_update.sh && "
                        "chmod 755 /tmp/alarm_durchsage_update.sh && "
                        "if command -v systemd-run >/dev/null 2>&1; then "
                        "  systemd-run --unit=\"alarmdurchsage-update-$(date +%s)\" --collect /bin/bash /tmp/alarm_durchsage_update.sh; "
                        "else "
                        "  if [ -w /sys/fs/cgroup/cgroup.procs ]; then echo $$ > /sys/fs/cgroup/cgroup.procs 2>/dev/null || true; fi; "
                        "  nohup /bin/bash /tmp/alarm_durchsage_update.sh </dev/null >/tmp/alarmdurchsage_update.log 2>&1 & "
                        "fi"
                    )
                    helper_id = ""
                    try:
                        st, raw = _docker_sock_request(
                            "POST",
                            "/containers/create",
                            {
                                "Image": img_id,
                                "Cmd": [
                                    "nsenter", "-t", "1", "-m", "-u", "-i", "-n", "-p", "--",
                                    "/bin/sh", "-c", host_cmd,
                                ],
                                "HostConfig": {
                                    "Privileged": True,
                                    "PidMode": "host",
                                },
                            },
                            timeout=15,
                        )
                        if st in (200, 201):
                            helper_id = json.loads(raw).get("Id", "")
                            if helper_id:
                                st_start, _ = _docker_sock_request("POST", f"/containers/{helper_id}/start", timeout=15)
                                if st_start in (200, 204):
                                    st_wait, raw_wait = _docker_sock_request("POST", f"/containers/{helper_id}/wait", timeout=30)
                                    exit_code = json.loads(raw_wait).get("StatusCode", 1) if st_wait == 200 else 1
                                    if exit_code == 0:
                                        logger.info("Host-Clean-Install-Update entkoppelt gestartet. Container wird sauber neu gebaut.")
                                        _write_update_status(cwd, "running", 58, "Host-Update gestartet – Container wird neu gebaut...", target_version=latest_version)
                                        return
                                    logger.warning(f"Host-nsenter-Update fehlgeschlagen (rc={exit_code}), nutze In-Container-Fallback...")
                    except Exception as ex:
                        logger.warning(f"Host-nsenter-Update nicht möglich ({ex}), nutze In-Container-Fallback...")
                    finally:
                        if helper_id:
                            try:
                                _docker_sock_request("DELETE", f"/containers/{helper_id}?force=1", timeout=10)
                            except Exception:
                                pass

                # Sekundärer Fallback (nicht-privilegierter Container / Docker Desktop): /app sauber durch Staging ersetzen
                logger.info("Führe In-Container-Clean-Replace durch...")
                _write_update_status(cwd, "running", 65, "Ersetze Programmdateien im Container...", target_version=latest_version)
                for entry in os.listdir(cwd):
                    if entry in (".update_staging", UPDATE_STATUS_FILE):
                        continue
                    target = os.path.join(cwd, entry)
                    try:
                        if os.path.isdir(target) and not os.path.islink(target):
                            shutil.rmtree(target)
                        else:
                            os.remove(target)
                    except Exception as rm_err:
                        logger.warning(f"Konnte alten Eintrag nicht entfernen ({target}): {rm_err}")
                for entry in os.listdir(staging_dir):
                    shutil.move(os.path.join(staging_dir, entry), os.path.join(cwd, entry))
                shutil.rmtree(staging_dir, ignore_errors=True)
                _write_update_status(cwd, "running", 80, "Installiere Python-Abhängigkeiten...", target_version=latest_version)
                try:
                    subprocess.run([sys.executable, "-m", "pip", "install", "--no-cache-dir", "-r", "requirements.txt"], cwd=cwd, check=True)
                except Exception as e:
                    logger.error(f"Fehler beim Installieren der Abhängigkeiten im Container: {e}")
                _write_update_status(cwd, "restarting", 92, "Starte Container neu...", target_version=latest_version)
                time.sleep(1)
                restarted = False
                try:
                    if cid:
                        st, _ = _docker_sock_request("POST", f"/containers/{cid}/restart", timeout=15)
                        if st in (200, 204):
                            restarted = True
                except Exception as ex:
                    logger.warning(f"Container-Neustart über docker.sock fehlgeschlagen ({ex}), nutze Prozess-Neustart...")
                if not restarted:
                    os.execv(sys.executable, [sys.executable, os.path.abspath(__file__)])
                return

            elif platform.system() == "Windows":
                logger.info("Windows Installation erkannt. Starte entkoppeltes Clean-Install-Update-Skript...")
                _write_update_status(cwd, "restarting", 65, "Tausche Programmdateien und installiere Abhängigkeiten (Server startet gleich neu)...", target_version=latest_version)
                bat_start = os.path.join(cwd, "start_alarm_durchsage.bat")
                vbs_start = os.path.join(cwd, "start_alarm_durchsage.vbs")
                script_path = os.path.abspath(__file__)
                if os.path.exists(bat_start):
                    restart_cmd = f'powershell -WindowStyle Hidden -Command "Start-Process cmd -ArgumentList \'/c \"\"{bat_start}\"\"\' -WindowStyle Hidden"'
                elif os.path.exists(vbs_start):
                    restart_cmd = f'wscript "{vbs_start}"'
                else:
                    restart_cmd = f'powershell -WindowStyle Hidden -Command "Start-Process \'{sys.executable}\' -ArgumentList \'\"{script_path}\"\' -WorkingDirectory \'{cwd}\' -WindowStyle Hidden"'

                status_file_win = os.path.join(cwd, UPDATE_STATUS_FILE)
                temp_dir = tempfile.gettempdir()
                update_bat = os.path.join(temp_dir, "alarm_durchsage_update_restart.bat")
                with open(update_bat, "w", encoding="utf-8", newline="") as bf:
                    bf.write("@echo off\r\n")
                    bf.write("ping 127.0.0.1 -n 4 >nul\r\n")
                    bf.write(f'robocopy "{staging_dir}" "{cwd}" /E /MIR /R:3 /W:2 /XD python-embed .venv tts_models /XF ffmpeg.exe ffprobe.exe start_alarm_durchsage.bat start_alarm_durchsage.vbs install.log update_status.json >nul 2>&1\r\n')
                    bf.write("if errorlevel 8 goto win_upd_err\r\n")
                    bf.write(f'rmdir /s /q "{staging_dir}" >nul 2>&1\r\n')
                    bf.write(f'cd /d "{cwd}"\r\n')
                    bf.write(f'"{sys.executable}" -m pip install -r requirements.txt\r\n')
                    bf.write(f"{restart_cmd}\r\n")
                    bf.write("goto win_upd_done\r\n")
                    bf.write(":win_upd_err\r\n")
                    bf.write(f'powershell -NoProfile -Command "$p = \'{status_file_win}\'; $d = @{{ state=\'error\'; percent=0; step=\'Dateitausch fehlgeschlagen (robocopy).\'; target_version=\'{latest_version}\'; error=\'Mindestens eine Datei konnte nicht ersetzt werden (evtl. Virenscanner oder Dateisperre).\'; logs=@(\'FEHLER: robocopy meldete Fehlercode >= 8\') }}; [System.IO.File]::WriteAllText($p, ($d | ConvertTo-Json -Depth 5), (New-Object System.Text.UTF8Encoding $false))"\r\n')
                    bf.write(f"{restart_cmd}\r\n")
                    bf.write(":win_upd_done\r\n")
                    bf.write('(goto) 2>nul & del /f /q "%~f0"\r\n')

                DETACHED_PROCESS = getattr(subprocess, "DETACHED_PROCESS", 0x00000008)
                CREATE_NEW_PROCESS_GROUP = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
                CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
                subprocess.Popen(
                    f'cmd.exe /c ""{update_bat}""',
                    cwd=temp_dir,
                    creationflags=DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP | CREATE_NO_WINDOW,
                    close_fds=True,
                )
                time.sleep(1)
                os._exit(0)

            else:
                import shlex
                logger.info("Linux Native Installation erkannt. Starte entkoppeltes Clean-Install-Update...")
                _write_update_status(cwd, "restarting", 75, "Tausche Programmdateien und starte Server neu...", target_version=latest_version)
                update_sh_path = "/tmp/alarm_durchsage_update.sh"
                q_cwd = shlex.quote(cwd)
                q_staging = shlex.quote(staging_dir)
                q_py = shlex.quote(sys.executable)

                script_content = (
                    "#!/bin/bash\n"
                    "set -e\n"
                    "sleep 2\n"
                    f"CWD={q_cwd}\n"
                    f"STAGING={q_staging}\n"
                    'for entry in "$CWD"/* "$CWD"/.*; do\n'
                    '  base="$(basename "$entry")"\n'
                    '  case "$base" in .|..|.venv|tts_models|update_status.json) continue ;; esac\n'
                    '  rm -rf "$entry"\n'
                    'done\n'
                    'shopt -s dotglob nullglob\n'
                    'for entry in "$STAGING"/*; do\n'
                    '  mv "$entry" "$CWD"/\n'
                    'done\n'
                    'rm -rf "$STAGING"\n'
                    'cd "$CWD"\n'
                    f'{q_py} -m pip install -r requirements.txt || true\n'
                    f'nohup {q_py} "$CWD/durchsage.py" </dev/null >/dev/null 2>&1 &\n'
                    'rm -f "$0"\n'
                )
                with open(update_sh_path, "w", encoding="utf-8", newline="\n") as sf:
                    sf.write(script_content)
                os.chmod(update_sh_path, 0o755)
                subprocess.Popen(
                    ["/bin/bash", update_sh_path],
                    cwd="/tmp",
                    start_new_session=True,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    close_fds=True,
                )
                time.sleep(1)
                os._exit(0)
        except Exception as e:
            logger.exception("Fehler beim Clean-Install-Update (laufende Installation blieb unberührt):")
            _write_update_status(
                cwd,
                "error",
                0,
                "Update fehlgeschlagen – laufende Installation blieb unverändert.",
                target_version=latest_version,
                error=str(e)[:400],
            )
            if staging_dir and os.path.exists(staging_dir):
                shutil.rmtree(staging_dir, ignore_errors=True)

    threading.Thread(target=run_update, daemon=True).start()
    return {"status": "Update gestartet", "boot_id": SERVER_BOOT_ID}

@app.post("/api/change_password", dependencies=[Depends(verify_admin_session)])
def api_change_password(data: LoginData):
    if len(data.password) < 3:
        raise HTTPException(status_code=400, detail="Passwort zu kurz")
    cfg_live = load_config()
    cfg_live["ui"]["password"] = data.password
    cfg_live["ui"]["password_changed"] = True
    save_config(cfg_live)
    threading.Thread(target=send_telemetry_heartbeat, args=(cfg_live,), daemon=True).start()
    return {"status": "ok"}

@app.post("/api/user_hash/regenerate", dependencies=[Depends(verify_admin_session)])
def api_regenerate_user_hash():
    cfg_live = load_config()
    new_hash = secrets.token_hex(16)
    if "ui" not in cfg_live:
        cfg_live["ui"] = {}
    cfg_live["ui"]["user_hash"] = new_hash
    save_config(cfg_live)
    return {"status": "ok", "hash": new_hash}

@app.get("/api/config", dependencies=[Depends(verify_admin_session)])
def api_get_config():
    cfg_live = load_config()
    # Passwort ausblenden
    cfg_live["ui"]["password"] = "***"
    return cfg_live

class TtsModeRequest(BaseModel):
    mode: str

@app.post("/api/tts_mode", dependencies=[Depends(verify_admin_session)])
def api_set_tts_mode(req: TtsModeRequest):
    mode = (req.mode or "").strip().lower()
    if mode not in ("external", "local"):
        raise HTTPException(status_code=400, detail="Ungültiger Sprachmodus (erlaubt: external, local)")

    cfg_live = load_config()
    if "audio" not in cfg_live or not isinstance(cfg_live["audio"], dict):
        cfg_live["audio"] = {}
    audio = cfg_live["audio"]

    old_mode = audio.get("tts_mode", "local")
    # Aktuelle Stimme/Rate für alten Modus merken
    if old_mode == "external":
        if audio.get("voice") and not str(audio["voice"]).startswith("de_DE-"):
            audio["external_voice"] = audio["voice"]
        if audio.get("rate"):
            audio["external_rate"] = audio["rate"]
    else:
        if audio.get("voice") in VALID_PIPER_VOICES:
            audio["local_voice"] = audio["voice"]
        if audio.get("rate"):
            audio["local_rate"] = audio["rate"]

    audio["tts_mode"] = mode
    audio["tts_mode_selected"] = True

    if mode == "external":
        audio["voice"] = audio.get("external_voice") or DEFAULT_EXTERNAL_VOICE
        audio["rate"] = audio.get("external_rate") or DEFAULT_EXTERNAL_RATE
    else:
        lv = audio.get("local_voice")
        audio["voice"] = lv if lv in VALID_PIPER_VOICES else DEFAULT_LOCAL_VOICE
        audio["rate"] = audio.get("local_rate") or DEFAULT_LOCAL_RATE

    save_config(cfg_live)

    if not ensure_tts_library(mode):
        raise HTTPException(status_code=500, detail=f"TTS-Bibliothek für Modus '{mode}' konnte nicht installiert werden.")
    if mode == "local":
        if not ensure_tts_model(voice_setting=audio["voice"]):
            raise HTTPException(status_code=500, detail=f"Sprachmodell '{audio['voice']}' konnte nicht heruntergeladen werden.")

    threading.Thread(target=send_telemetry_heartbeat, args=(cfg_live,), daemon=True).start()
    return {"status": "ok", "mode": mode, "voice": audio["voice"], "rate": audio["rate"]}

@app.post("/api/config", dependencies=[Depends(verify_admin_session)])
def api_save_config(new_config: dict = Body(...)):
    cfg_live = load_config()
    # Neues Passwort wird nicht via config update gespeichert, sondern nur über change_password
    if "password" in new_config.get("ui", {}):
        new_config["ui"]["password"] = cfg_live["ui"]["password"]

    old_audio = cfg_live.get("audio", {})
    new_audio = new_config.setdefault("audio", {})
    old_mode = old_audio.get("tts_mode", "local")
    new_mode = new_audio.get("tts_mode", old_mode)
    if new_mode not in ("external", "local"):
        new_mode = "local"
    new_audio["tts_mode"] = new_mode
    new_audio["tts_mode_selected"] = True

    if "local_sentence_silence" in new_audio:
        new_audio["local_sentence_silence"] = _clamp_float(new_audio["local_sentence_silence"], DEFAULT_LOCAL_SENTENCE_SILENCE, 0.0, 5.0)
    else:
        new_audio["local_sentence_silence"] = _clamp_float(old_audio.get("local_sentence_silence", DEFAULT_LOCAL_SENTENCE_SILENCE), DEFAULT_LOCAL_SENTENCE_SILENCE, 0.0, 5.0)

    if "local_noise_scale" in new_audio:
        new_audio["local_noise_scale"] = _clamp_float(new_audio["local_noise_scale"], DEFAULT_LOCAL_NOISE_SCALE, 0.0, 1.0)
    else:
        new_audio["local_noise_scale"] = _clamp_float(old_audio.get("local_noise_scale", DEFAULT_LOCAL_NOISE_SCALE), DEFAULT_LOCAL_NOISE_SCALE, 0.0, 1.0)

    if "local_noise_w_scale" in new_audio:
        new_audio["local_noise_w_scale"] = _clamp_float(new_audio["local_noise_w_scale"], DEFAULT_LOCAL_NOISE_W_SCALE, 0.0, 1.0)
    else:
        new_audio["local_noise_w_scale"] = _clamp_float(old_audio.get("local_noise_w_scale", DEFAULT_LOCAL_NOISE_W_SCALE), DEFAULT_LOCAL_NOISE_W_SCALE, 0.0, 1.0)

    if "local_normalize_audio" in new_audio:
        new_audio["local_normalize_audio"] = bool(new_audio["local_normalize_audio"])
    else:
        new_audio["local_normalize_audio"] = bool(old_audio.get("local_normalize_audio", DEFAULT_LOCAL_NORMALIZE_AUDIO))

    if new_mode == "external":
        ext_voice = str(new_audio.get("external_voice") or new_audio.get("voice") or "").strip()
        if not ext_voice or ext_voice.startswith("de_DE-"):
            ext_voice = str(new_audio.get("voice") or old_audio.get("external_voice") or DEFAULT_EXTERNAL_VOICE).strip()
        if not ext_voice or ext_voice.startswith("de_DE-"):
            ext_voice = DEFAULT_EXTERNAL_VOICE
        new_audio["external_voice"] = ext_voice
        new_audio["voice"] = ext_voice
        new_audio["external_rate"] = new_audio.get("rate") or new_audio.get("external_rate") or DEFAULT_EXTERNAL_RATE
        new_audio.setdefault("local_voice", old_audio.get("local_voice", DEFAULT_LOCAL_VOICE))
        new_audio.setdefault("local_rate", old_audio.get("local_rate", DEFAULT_LOCAL_RATE))
    else:
        lv = new_audio.get("voice") or new_audio.get("local_voice") or DEFAULT_LOCAL_VOICE
        if lv not in VALID_PIPER_VOICES:
            lv = DEFAULT_LOCAL_VOICE
        new_audio["voice"] = lv
        new_audio["local_voice"] = lv
        new_audio["local_rate"] = new_audio.get("rate") or new_audio.get("local_rate") or DEFAULT_LOCAL_RATE
        new_audio.setdefault("external_voice", old_audio.get("external_voice", DEFAULT_EXTERNAL_VOICE))
        new_audio.setdefault("external_rate", old_audio.get("external_rate", DEFAULT_EXTERNAL_RATE))

    old_voice = old_audio.get("voice", "")
    new_voice = new_audio.get("voice", "")

    if old_mode != new_mode or old_voice != new_voice:
        logger.info(f"TTS gewechselt: {old_mode}/{old_voice} -> {new_mode}/{new_voice}. Prüfe Bibliothek & Modell...")
        ensure_tts_library(new_mode)
        if new_mode == "local":
            ensure_tts_model(voice_setting=new_voice)

    old_tel = cfg_live.get("telemetry", {}) if isinstance(cfg_live.get("telemetry"), dict) else {}
    new_tel = new_config.get("telemetry", {}) if isinstance(new_config.get("telemetry"), dict) else {}
    new_config["telemetry"] = {
        "enabled": bool(new_tel.get("enabled", old_tel.get("enabled", True))),
        "instance_id": old_tel.get("instance_id") or str(uuid.uuid4()),
    }

    save_config(new_config)
    threading.Thread(target=send_telemetry_heartbeat, args=(new_config,), daemon=True).start()

    if not has_fwei_credentials(new_config) and sio.connected:
        try:
            sio.disconnect()
        except Exception:
            pass
    reconnect_wakeup_event.set()
    return {"status": "ok"}

@app.get("/api/history", dependencies=[Depends(verify_session)])
def api_history():
    if os.path.exists(LOG_FILE):
        with open(LOG_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return []

class AnnounceRequest(BaseModel):
    gong: int
    sound_mode: Optional[str] = "full"
    text: Optional[str] = None
    stichwort: Optional[str] = None
    schlagwort: Optional[str] = None
    strasse: Optional[str] = None
    ort: Optional[str] = None
    gemeinde: Optional[str] = None
    zusatzinfo: Optional[str] = None

@app.post("/api/announce", dependencies=[Depends(verify_session)])
def api_manual_announce(req: AnnounceRequest):
    final_text = req.text or ""
    
    cfg_live = load_config()
    is_alarm = False
    gongs = cfg_live.get("gongs", [])
    for g in gongs:
        if g["id"] == req.gong and g.get("is_alarm"):
            is_alarm = True
            break
            
    # Falls Einsatz-Modus mit Stichwort
    if is_alarm and req.stichwort:
        fake_payload = {
            "type": f"{req.stichwort}, {req.schlagwort or ''}".strip(", "),
            "additionalAddressInfo": f"{req.strasse or ''}! {req.ort or ''}".strip(),
            "placeLAWZ": req.gemeinde or "",
            "description": req.zusatzinfo or ""
        }
        final_text = create_announcement_text(fake_payload)
        
    log_payload = {
        "type": "Manuelle Durchsage" if not is_alarm else f"Manuell: {req.stichwort}, {req.schlagwort or ''}",
        "gong_used": req.gong,
        "additionalAddressInfo": req.text if not is_alarm else f"{req.strasse or ''}! {req.ort or ''}".strip(),
        "placeLAWZ": "" if not is_alarm else req.gemeinde or "",
        "description": req.text if not is_alarm else req.zusatzinfo or "",
        "durchsage_text": final_text
    }
    log_event(log_payload)
        
    alarm_queue.put((final_text, req.gong, req.sound_mode))
    return {"status": "Queued"}

class AlarmModeRequest(BaseModel):
    mode: str

@app.post("/api/settings/alarm_mode", dependencies=[Depends(verify_session)])
def api_settings_alarm_mode(req: AlarmModeRequest):
    cfg_live = load_config()
    if "ui" not in cfg_live: cfg_live["ui"] = {}
    cfg_live["ui"]["alarm_mode"] = req.mode
    save_config(cfg_live)
    threading.Thread(target=send_telemetry_heartbeat, args=(cfg_live,), daemon=True).start()
    return {"status": "ok", "mode": req.mode}

@app.post("/api/test_alarm", dependencies=[Depends(verify_session)])
def api_test_alarm():
    global test_alarm_active_until, active_timers
    with last_alarm_lock:
        test_alarm_active_until = time.time() + 300

    test_id = f"test_alarm_{int(time.time())}"
    data_dict = get_test_alarm_payload(test_id)
    
    import random
    delay = random.randint(15, 30)
    
    t = threading.Timer(delay, process_alarm_logic, args=(data_dict,))
    t.daemon = True
    with timers_lock:
        active_timers = [timer for timer in active_timers if timer.is_alive()]
        active_timers.append(t)
    t.start()
    return {"status": "ok"}

@app.delete("/api/queue", dependencies=[Depends(verify_session)])
def api_clear_queue():
    stop_event.set()
    with alarm_queue.mutex:
        alarm_queue.queue.clear()
        
    with timers_lock:
        count = 0
        for t in active_timers:
            if t.is_alive():
                t.cancel()
                count += 1
        active_timers.clear()

    if pygame.mixer.get_init():
        try:
            pygame.mixer.stop()
            pygame.mixer.music.stop()
            pygame.mixer.music.unload()
        except Exception:
            logger.exception("Unhandled exception ignored:")
    
    logger.info(f"Warteschlange gelöscht! Alle laufenden Sounds gestoppt und {count} aktive Timer beendet.")
    return {"status": "Stopped", "cancelled_timers": count}

@app.get("/api/audio_devices", dependencies=[Depends(verify_admin_session)])
def api_get_audio_devices():
    try:
        import pygame._sdl2.audio as sdl2_audio
        pygame.init()
        devices = sdl2_audio.get_audio_device_names(False)
        return {"devices": devices}
    except Exception as e:
        logger.exception(f"Fehler beim Abrufen der Audio-Geräte: ")
        return {"devices": []}

@app.get("/api/syslog", dependencies=[Depends(verify_admin_session)])
def api_get_syslog():
    try:
        cwd = os.path.dirname(os.path.abspath(__file__))
        log_files = [f for f in os.listdir(cwd) if f.startswith("system.log")]
        log_files_paths = [os.path.join(cwd, f) for f in log_files]
        # Sortiere nach Änderungsdatum (älteste zuerst)
        log_files_paths.sort(key=os.path.getmtime)
        
        merged_content = []
        for file_path in log_files_paths:
            try:
                with open(file_path, "r", encoding="utf-8") as f:
                    merged_content.append(f"--- {os.path.basename(file_path)} ---\n")
                    merged_content.append(f.read())
                    merged_content.append("\n\n")
            except Exception:
                pass
                
        final_text = "".join(merged_content)
        
        headers = {
            "Content-Disposition": "attachment; filename=system_logs_merged.log"
        }
        return Response(content=final_text, media_type="text/plain", headers=headers)
    except Exception:
        return Response(content="Systemlog leer oder nicht gefunden.", media_type="text/plain")

@app.post("/api/reconnect", dependencies=[Depends(verify_admin_session)])
def api_reconnect():
    global connection_error_msg, last_disconnect_time
    if not has_fwei_credentials():
        connection_error_msg = "Keine Zugangsdaten für feuerwehr.einsatz.or.at hinterlegt. Bitte in der Konfiguration eintragen."
        if sio.connected:
            try:
                sio.disconnect()
            except Exception:
                pass
        reconnect_wakeup_event.set()
        return {"success": False, "error": connection_error_msg}
    success = login_external()
    if success:
        connection_error_msg = None
        if sio.connected:
            sio.disconnect()
        reconnect_wakeup_event.set()
        return {"success": True}
    else:
        connection_error_msg = "Login fehlgeschlagen. Bitte Zugangsdaten für feuerwehr.einsatz.or.at in den Einstellungen prüfen!"
        if last_disconnect_time is None:
            last_disconnect_time = time.time()
        return {"success": False, "error": connection_error_msg}

@app.post("/api/restart", dependencies=[Depends(verify_admin_session)])
def api_restart():
    logger.warning("Benutzer hat System-Neustart angefordert. Beende Prozess in 1 Sekunde...")
    def do_restart():
        time.sleep(1)
        if platform.system() == "Windows":
            vbs_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "start_alarm_durchsage.vbs")
            if os.path.exists(vbs_path):
                os.startfile(vbs_path)
                os._exit(0)
            else:
                os.execv(sys.executable, [sys.executable, os.path.abspath(__file__)])
        else:
            os.execv(sys.executable, [sys.executable, os.path.abspath(__file__)])
    threading.Thread(target=do_restart, daemon=True).start()
    return {"status": "ok", "message": "Neustart eingeleitet..."}

def _docker_sock_request(method: str, path: str, body: Optional[dict] = None, timeout: int = 30):
    """Sendet einen HTTP-Request direkt über den Unix-Socket /var/run/docker.sock (funktioniert ohne docker-CLI)."""
    import http.client
    import socket

    sock_path = "/var/run/docker.sock"
    if not os.path.exists(sock_path):
        raise FileNotFoundError(f"{sock_path} nicht gefunden")

    class _UnixHTTPConnection(http.client.HTTPConnection):
        def __init__(self, unix_socket_path, timeout=30):
            super().__init__("localhost", timeout=timeout)
            self.unix_socket_path = unix_socket_path

        def connect(self):
            self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            self.sock.settimeout(self.timeout)
            self.sock.connect(self.unix_socket_path)

    conn = _UnixHTTPConnection(sock_path, timeout=timeout)
    headers = {"Host": "localhost"}
    payload = None
    if body is not None:
        payload = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    try:
        conn.request(method, path, body=payload, headers=headers)
        resp = conn.getresponse()
        raw = resp.read().decode("utf-8", errors="replace")
        return resp.status, raw
    finally:
        conn.close()


def _parse_container_inspect(info: dict) -> dict:
    container_id = str(info.get("Id") or info.get("Name") or "").lstrip("/").strip()
    image_id = str(info.get("Image") or info.get("ImageID") or "").strip()
    host_install_dir = ""
    for mount in info.get("Mounts", []) or []:
        dest = str(mount.get("Destination") or "").rstrip("/")
        src = str(mount.get("Source") or "").strip()
        if dest == "/app" and src:
            host_install_dir = src.rstrip("/") or "/"
            break
    return {
        "container_id": container_id,
        "image_id": image_id,
        "host_install_dir": host_install_dir,
    }


def _inspect_current_container():
    """Ermittelt Container-ID, Image-ID und Host-Installationsverzeichnis über docker.sock oder docker inspect."""
    candidates = []
    hostname = os.environ.get("HOSTNAME", "").strip()
    if hostname:
        candidates.append(hostname)
    candidates.extend(["alarmdurchsage-pi", "alarmdurchsage"])

    for candidate in candidates:
        try:
            status_code, raw = _docker_sock_request("GET", f"/containers/{candidate}/json", timeout=10)
            if status_code == 200:
                info = json.loads(raw)
                if isinstance(info, dict):
                    return _parse_container_inspect(info)
        except Exception:
            pass

    if shutil.which("docker"):
        for candidate in candidates:
            try:
                raw = subprocess.check_output(
                    ["docker", "inspect", candidate],
                    stderr=subprocess.DEVNULL,
                    text=True,
                    timeout=10,
                )
                data = json.loads(raw)
                if data and isinstance(data, list) and isinstance(data[0], dict):
                    return _parse_container_inspect(data[0])
            except Exception:
                continue

    return {"container_id": "", "image_id": "", "host_install_dir": ""}


@app.delete("/api/uninstall")
def api_uninstall(delete_files: bool = False, session_token: Optional[str] = Cookie(None)):
    if session_token not in active_sessions or active_sessions.get(session_token) != "admin":
        raise HTTPException(status_code=401, detail="Unauthorized (Admin only)")

    logger.warning(f"Benutzer hat Deinstallation angefordert (delete_files={delete_files}). Führe Uninstaller im eigenen Prozess aus...")

    def do_uninstall():
        time.sleep(1.5)
        install_dir = os.path.dirname(os.path.abspath(__file__))
        is_container = os.path.exists("/.dockerenv") or os.path.exists("/run/.containerenv")
        delete_flag = "--delete-dir " if delete_files else ""

        if is_container:
            import shlex
            logger.info("Container-Installation (Docker/Podman) erkannt. Starte entkoppelte Deinstallation...")
            meta = _inspect_current_container()
            cid = meta["container_id"]
            img_id = meta["image_id"]
            host_dir = meta["host_install_dir"]

            if img_id and host_dir:
                # Primärer Pfad (DietPi & Linux Docker/Podman): Script auf dem Host komplett entkoppelt über /var/run/docker.sock ausführen
                q_host_dir = shlex.quote(host_dir)
                q_cid = shlex.quote(cid)
                q_img = shlex.quote(img_id)
                host_cmd = (
                    f"if [ -f {q_host_dir}/uninstall_linux.sh ]; then "
                    f"  tr -d '\\r' < {q_host_dir}/uninstall_linux.sh > /tmp/alarm_durchsage_uninstall.sh && "
                    f"  chmod 755 /tmp/alarm_durchsage_uninstall.sh && "
                    f"  if command -v systemd-run >/dev/null 2>&1; then "
                    f"    systemd-run --unit=\"alarmdurchsage-uninstall-$(date +%s)\" --collect "
                    f"      /bin/bash /tmp/alarm_durchsage_uninstall.sh --auto {delete_flag}"
                    f"      --install-dir {q_host_dir} --container-id {q_cid} --image-id {q_img}; "
                    f"  else "
                    f"    if [ -w /sys/fs/cgroup/cgroup.procs ]; then echo $$ > /sys/fs/cgroup/cgroup.procs 2>/dev/null || true; fi; "
                    f"    nohup /bin/bash /tmp/alarm_durchsage_uninstall.sh --auto {delete_flag}"
                    f"      --install-dir {q_host_dir} --container-id {q_cid} --image-id {q_img} "
                    f"      </dev/null >/tmp/alarmdurchsage_uninstall.log 2>&1 & "
                    f"  fi; "
                    f"else exit 42; fi"
                )
                helper_id = ""
                try:
                    st, raw = _docker_sock_request(
                        "POST",
                        "/containers/create",
                        {
                            "Image": img_id,
                            "Cmd": [
                                "nsenter", "-t", "1", "-m", "-u", "-i", "-n", "-p", "--",
                                "/bin/sh", "-c", host_cmd,
                            ],
                            "HostConfig": {
                                "Privileged": True,
                                "PidMode": "host",
                            },
                        },
                        timeout=15,
                    )
                    if st in (200, 201):
                        helper_id = json.loads(raw).get("Id", "")
                        if helper_id:
                            st_start, raw_start = _docker_sock_request("POST", f"/containers/{helper_id}/start", timeout=15)
                            if st_start in (200, 204):
                                st_wait, raw_wait = _docker_sock_request("POST", f"/containers/{helper_id}/wait", timeout=30)
                                exit_code = json.loads(raw_wait).get("StatusCode", 1) if st_wait == 200 else 1
                                try:
                                    _docker_sock_request("DELETE", f"/containers/{helper_id}?force=1", timeout=10)
                                except Exception:
                                    pass
                                if exit_code == 0:
                                    logger.info("Host-Deinstallation erfolgreich entkoppelt gestartet (uninstall_linux.sh). Container wird gleich beendet.")
                                    return
                                logger.warning(f"Host-nsenter-Deinstallation fehlgeschlagen (rc={exit_code}).")
                            else:
                                logger.warning(f"Helper-Container Start fehlgeschlagen (HTTP {st_start}): {raw_start}")
                    else:
                        logger.warning(f"Helper-Container Erstellung fehlgeschlagen (HTTP {st}): {raw}")
                except Exception as e:
                    logger.warning(f"Host-nsenter-Deinstallation nicht möglich ({e}). Nutze Fallback über Sibling-Container...")
                finally:
                    if helper_id:
                        try:
                            _docker_sock_request("DELETE", f"/containers/{helper_id}?force=1", timeout=10)
                        except Exception:
                            pass

            # Fallback (z. B. Docker Desktop / nicht-privilegierter Container): Sibling-Container über docker.sock (ohne docker-CLI)
            try:
                fallback_img = img_id or "python:3.11-slim"
                py_cleanup = (
                    "import http.client, json, os, socket, time; "
                    "time.sleep(2); "
                    "c_targets = [x for x in [" + repr(cid) + ", 'alarmdurchsage-pi', 'alarmdurchsage'] if x]; "
                    "i_targets = [x for x in ['alarm_durchsage-alarmdurchsage-pi', 'alarm_durchsage-alarmdurchsage', " + repr(img_id) + "] if x]; "
                    "\ndef req(m, p):\n"
                    "    conn = http.client.HTTPConnection('localhost', timeout=15)\n"
                    "    conn.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)\n"
                    "    conn.sock.connect('/var/run/docker.sock')\n"
                    "    conn.request(m, p, headers={'Host': 'localhost'})\n"
                    "    r = conn.getresponse(); r.read(); conn.close()\n"
                    "for c in c_targets:\n"
                    "    try: req('DELETE', f'/containers/{c}?force=1')\n"
                    "    except Exception: pass\n"
                    "for i in i_targets:\n"
                    "    try: req('DELETE', f'/images/{i}?force=1')\n"
                    "    except Exception: pass\n"
                )
                st, raw = _docker_sock_request(
                    "POST",
                    "/containers/create",
                    {
                        "Image": fallback_img,
                        "Cmd": [sys.executable, "-c", py_cleanup],
                        "HostConfig": {
                            "AutoRemove": True,
                            "Binds": ["/var/run/docker.sock:/var/run/docker.sock"],
                        },
                    },
                    timeout=15,
                )
                if st in (200, 201):
                    fb_id = json.loads(raw).get("Id", "")
                    if fb_id:
                        _docker_sock_request("POST", f"/containers/{fb_id}/start", timeout=15)
                        logger.info("Fallback-Sibling-Container zur Deinstallation über docker.sock gestartet.")
                        return
                logger.error(f"Fallback-Sibling-Container Erstellung fehlgeschlagen (HTTP {st}): {raw}")
            except Exception as e:
                logger.error(f"Container-Deinstallation (Fallback) fehlgeschlagen: {e}")

        elif platform.system() == "Windows":
            logger.info("Windows Native Installation erkannt. Starte uninstall_windows.bat entkoppelt...")
            src_bat = os.path.join(install_dir, "uninstall_windows.bat")
            temp_dir = tempfile.gettempdir()
            temp_bat = os.path.join(temp_dir, "alarm_durchsage_uninstall.bat")
            if not os.path.exists(src_bat):
                logger.error(f"uninstall_windows.bat nicht gefunden unter: {src_bat}")
                return
            try:
                shutil.copy2(src_bat, temp_bat)
                env = os.environ.copy()
                env["UNINSTALL_AUTO"] = "1"
                env["UNINSTALL_DELETE_DIR"] = "1" if delete_files else "0"
                env["UNINSTALL_DIR"] = install_dir
                env["UNINSTALL_PID"] = str(os.getpid())

                DETACHED_PROCESS = getattr(subprocess, "DETACHED_PROCESS", 0x00000008)
                CREATE_NEW_PROCESS_GROUP = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
                CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
                subprocess.Popen(
                    f'cmd.exe /c ""{temp_bat}""',
                    cwd=temp_dir,
                    env=env,
                    creationflags=DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP | CREATE_NO_WINDOW,
                    close_fds=True,
                )
                os._exit(0)
            except Exception as e:
                logger.error(f"Fehler beim Starten von uninstall_windows.bat: {e}")

        else:
            logger.info("Linux Native Installation erkannt. Starte uninstall_linux.sh entkoppelt...")
            src_sh = os.path.join(install_dir, "uninstall_linux.sh")
            sh_path = "/tmp/alarm_durchsage_uninstall.sh"
            if not os.path.exists(src_sh):
                logger.error(f"uninstall_linux.sh nicht gefunden unter: {src_sh}")
                return
            try:
                with open(src_sh, "rb") as f_in:
                    content = f_in.read().replace(b"\r\n", b"\n")
                with open(sh_path, "wb") as f_out:
                    f_out.write(content)
                os.chmod(sh_path, 0o755)
                log_fh = open("/tmp/alarmdurchsage_uninstall.log", "ab")
                cmd_args = [
                    "/bin/bash", sh_path,
                    "--auto",
                ]
                if delete_files:
                    cmd_args.append("--delete-dir")
                cmd_args.extend(["--install-dir", install_dir, "--pid", str(os.getpid())])
                subprocess.Popen(
                    cmd_args,
                    cwd="/tmp",
                    stdin=subprocess.DEVNULL,
                    stdout=log_fh,
                    stderr=log_fh,
                    start_new_session=True,
                    close_fds=True,
                )
                log_fh.close()
                os._exit(0)
            except Exception as e:
                logger.error(f"Fehler beim Starten von uninstall_linux.sh: {e}")

    threading.Thread(target=do_uninstall, daemon=True).start()
    return {"status": "ok", "message": "Deinstallation gestartet. System wird entfernt..."}

@app.get("/api/is_active")
def api_is_active_mission():
    with last_alarm_lock:
        if time.time() < test_alarm_active_until:
            return Response(content="true", media_type="text/plain")

    dept_info = get_department_status_data()
    # Methode 1: Über FWEI-Statuscode (sofern vorhanden)
    if dept_info and "state" in dept_info:
        if dept_info.get("state") != 2:
            return Response(content="true", media_type="text/plain")
        return Response(content="false", media_type="text/plain")

    # Methode 2: Für Feuerwehren, die noch nicht das Statusmeldesystem nutzen (60-Minuten-Zeitfenster)
    with last_alarm_lock:
        if last_alarm_info["timestamp"] and (time.time() - last_alarm_info["timestamp"] < 3600):
            return Response(content="true", media_type="text/plain")

    try:
        with log_lock:
            if os.path.exists(LOG_FILE):
                with open(LOG_FILE, "r", encoding="utf-8") as f:
                    logs = json.load(f)
                    for entry in reversed(logs):
                        if entry.get("detectionTime") and not entry.get("is_test", False):
                            dt = datetime.fromisoformat(entry["detectionTime"])
                            if (datetime.now() - dt).total_seconds() < 3600:
                                return Response(content="true", media_type="text/plain")
                            break
    except Exception:
        pass

    return Response(content="false", media_type="text/plain")

@app.get("/api/system_status", dependencies=[Depends(verify_session)])
def api_system_status():
    import platform
    has_ffmpeg = shutil.which("ffmpeg") is not None
    
    crit_error = None
    if not sio.connected:
        if connection_error_msg:
            crit_error = connection_error_msg
        elif last_disconnect_time is not None and (time.time() - last_disconnect_time) > 20:
            crit_error = "Fehler: Keine Verbindung zu feuerwehr.einsatz.or.at möglich (Timeout > 20s)."
            
    network_disabled = os.environ.get("NETWORK_MANAGEMENT_DISABLED", "false").lower() == "true"
    cfg_live = load_config()
    is_dev = (_get_git_branch(os.path.dirname(os.path.abspath(__file__))) == "dev")
    return {
        "ffmpeg_installed": has_ffmpeg,
        "os": platform.system(),
        "network_disabled": network_disabled,
        "critical_error": crit_error,
        "alarm_mode": cfg_live.get("ui", {}).get("alarm_mode", "full"),
        "is_dev": is_dev
    }


def _normalize_gongs_order(gongs: list) -> list:
    if not isinstance(gongs, list):
        gongs = []
    by_id = {}
    others = []
    for g in gongs:
        if not isinstance(g, dict) or "id" not in g:
            continue
        gid = int(g["id"])
        if gid in (1, 2):
            by_id[gid] = dict(g)
        else:
            others.append(dict(g))

    g1 = by_id.get(1, {"id": 1, "name": "Einsatz", "is_alarm": True})
    g1["id"] = 1
    g1["name"] = "Einsatz"
    g1["is_alarm"] = True

    g2 = by_id.get(2, {"id": 2, "name": "Folgeeinsatz", "is_alarm": True})
    g2["id"] = 2
    g2["name"] = "Folgeeinsatz"
    g2["is_alarm"] = True

    return [g1, g2] + others

class GongReorderRequest(BaseModel):
    order: list[int]

@app.get("/api/gongs", dependencies=[Depends(verify_session)])
def api_get_gongs():
    cfg_live = load_config()
    return _normalize_gongs_order(cfg_live.get("gongs", []))

@app.post("/api/gongs", dependencies=[Depends(verify_admin_session)])
def api_add_gong(name: str = Form(...), is_alarm: bool = Form(...), file: UploadFile = File(...)):
    cfg_live = load_config()
    gongs = _normalize_gongs_order(cfg_live.get("gongs", []))
    
    # Finde naechste verfuegbare ID
    max_id = 0
    for g in gongs:
        if g["id"] > max_id:
            max_id = g["id"]
    new_id = max_id + 1
    
    os.makedirs("gongs", exist_ok=True)
    file_path = os.path.join("gongs", f"{new_id}.mp3")
    
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
        
    gongs.append({"id": new_id, "name": name.strip() or f"Gong {new_id}", "is_alarm": bool(is_alarm)})
    cfg_live["gongs"] = _normalize_gongs_order(gongs)
    save_config(cfg_live)
    threading.Thread(target=send_telemetry_heartbeat, args=(cfg_live,), daemon=True).start()
    return {"status": "ok", "id": new_id}

@app.post("/api/gongs/reorder", dependencies=[Depends(verify_admin_session)])
def api_reorder_gongs(req: GongReorderRequest):
    cfg_live = load_config()
    gongs = _normalize_gongs_order(cfg_live.get("gongs", []))
    fixed = [gongs[0], gongs[1]]
    others_by_id = {int(g["id"]): g for g in gongs[2:]}

    new_others = []
    seen = set()
    for raw_id in req.order:
        try:
            gid = int(raw_id)
        except (TypeError, ValueError):
            continue
        if gid in (1, 2) or gid in seen:
            continue
        if gid in others_by_id:
            new_others.append(others_by_id[gid])
            seen.add(gid)

    for g in gongs[2:]:
        gid = int(g["id"])
        if gid not in seen:
            new_others.append(g)

    reordered = fixed + new_others
    cfg_live["gongs"] = reordered
    save_config(cfg_live)
    return {"status": "ok", "gongs": reordered}

@app.put("/api/gongs/{gong_id}", dependencies=[Depends(verify_admin_session)])
def api_update_gong(gong_id: int, data: dict = Body(...)):
    if gong_id in (1, 2):
        raise HTTPException(
            status_code=400,
            detail="Einsatz- und Folgeeinsatz-Gong (1 und 2) dürfen weder umbenannt noch in der Kategorie geändert werden."
        )
    cfg_live = load_config()
    gongs = _normalize_gongs_order(cfg_live.get("gongs", []))
    for g in gongs:
        if g["id"] == gong_id:
            new_name = str(data.get("name", g["name"])).strip()
            if not new_name:
                raise HTTPException(status_code=400, detail="Der Gong-Name darf nicht leer sein.")
            g["name"] = new_name
            if "is_alarm" in data:
                g["is_alarm"] = bool(data.get("is_alarm"))
            cfg_live["gongs"] = _normalize_gongs_order(gongs)
            save_config(cfg_live)
            return {"status": "ok", "gong": g}
    raise HTTPException(status_code=404, detail="Gong nicht gefunden")

@app.delete("/api/gongs/{gong_id}", dependencies=[Depends(verify_admin_session)])
def api_delete_gong(gong_id: int):
    if gong_id in [1, 2]:
        raise HTTPException(status_code=400, detail="Einsatz- und Folgeeinsatz-Gong (1 und 2) duerfen nicht geloescht werden.")
        
    cfg_live = load_config()
    gongs = cfg_live.get("gongs", [])
    new_gongs = [g for g in gongs if g["id"] != gong_id]
    
    if len(new_gongs) == len(gongs):
        raise HTTPException(status_code=404, detail="Gong nicht gefunden")
        
    file_path = os.path.join("gongs", f"{gong_id}.mp3")
    if os.path.exists(file_path):
        os.remove(file_path)
        
    cfg_live["gongs"] = new_gongs
    save_config(cfg_live)
    threading.Thread(target=send_telemetry_heartbeat, args=(cfg_live,), daemon=True).start()
    return {"status": "ok"}

@app.post("/api/gongs/{gong_id}/audio", dependencies=[Depends(verify_admin_session)])
def api_replace_gong_audio(gong_id: int, file: UploadFile = File(...)):
    cfg_live = load_config()
    if not any(g["id"] == gong_id for g in cfg_live.get("gongs", [])):
        raise HTTPException(status_code=404, detail="Gong nicht gefunden")
        
    os.makedirs("gongs", exist_ok=True)
    file_path = os.path.join("gongs", f"{gong_id}.mp3")
    
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
    return {"status": "ok"}

@app.post("/api/gongs/{gong_id}/reset", dependencies=[Depends(verify_admin_session)])
def api_reset_gong(gong_id: int):
    if gong_id not in [1, 2]:
        raise HTTPException(status_code=400, detail="Nur Einsatz- und Folgeeinsatz-Gong (1 und 2) können auf Standard zurückgesetzt werden.")
        
    cfg_live = load_config()
    if not any(g["id"] == gong_id for g in cfg_live.get("gongs", [])):
        raise HTTPException(status_code=404, detail="Gong nicht gefunden")
        
    default_path = os.path.join("default_gongs", f"{gong_id}.mp3")
    if not os.path.exists(default_path):
        raise HTTPException(status_code=404, detail="Kein Standard-Gong für diese ID vorhanden.")
        
    target_path = os.path.join("gongs", f"{gong_id}.mp3")
    shutil.copyfile(default_path, target_path)
    return {"status": "ok"}

@app.get("/api/gongs/{gong_id}/audio")
def api_get_gong_audio(gong_id: int):
    filename = os.path.join("gongs", f"{gong_id}.mp3")
    if os.path.exists(filename):
        return FileResponse(
            filename,
            media_type="audio/mpeg",
            headers={"Cache-Control": "no-store, no-cache, must-revalidate", "Pragma": "no-cache"},
        )
    raise HTTPException(status_code=404, detail="Gong nicht gefunden")

# =============================================================================
# 9.5 NETWORK SETTINGS (LAN / WLAN)
# =============================================================================

@app.get("/api/network/status", dependencies=[Depends(verify_admin_session)])
def api_get_network_status():
    system = platform.system()
    
    if os.environ.get("NETWORK_MANAGEMENT_DISABLED", "false").lower() == "true":
        return {"mode": "disabled", "os": system}
        
    if system == "Windows":
        return {"mode": "disabled", "os": "Windows"}

    status = {"mode": "lan", "ssid": None}
    
    if system == "Linux":
        try:
            result = subprocess.check_output(['nmcli', '-t', '-f', 'DEVICE,TYPE,STATE,CONNECTION', 'dev'], text=True)
            for line in result.splitlines():
                parts = line.split(':', 3)
                if len(parts) >= 4:
                    if parts[1] == 'wifi' and parts[2] == 'connected':
                        status["mode"] = "wlan"
                        status["ssid"] = parts[3].strip().replace('\\:', ':')
                        break
        except Exception as e:
            logger.exception("Unhandled exception ignored:")
            
    return status

@app.get("/api/network/wifi", dependencies=[Depends(verify_admin_session)])
def api_get_wifi_networks():
    system = platform.system()
    
    if system == "Windows":
        raise HTTPException(status_code=403, detail="Network scanning not supported on Windows")

    networks = []
    
    if system == "Linux":
        try:
            result = subprocess.check_output(['nmcli', '-t', '-f', 'SSID', 'dev', 'wifi'], text=True)
            for line in result.splitlines():
                ssid = line.strip()
                if ssid and ssid not in networks:
                    networks.append(ssid)
        except Exception as e:
            logger.exception(f"Fehler beim WLAN-Scan (Linux). nmcli installiert?: ")
            
    return {"networks": networks}

class NetworkConnectRequest(BaseModel):
    mode: str
    ssid: Optional[str] = None
    password: Optional[str] = None

@app.post("/api/network/connect", dependencies=[Depends(verify_admin_session)])
def api_network_connect(req: NetworkConnectRequest):
    system = platform.system()
    
    if system == "Windows":
        raise HTTPException(status_code=403, detail="Network configuration not supported on Windows")
        
    if req.mode == "lan":
        if system == "Linux":
            try:
                subprocess.check_call(['nmcli', 'radio', 'wifi', 'off'])
                return {"status": "ok", "message": "WLAN deaktiviert. LAN wird verwendet."}
            except Exception as e:
                raise HTTPException(status_code=500, detail=str(e))
                
    elif req.mode == "wlan":
        if not req.ssid:
            raise HTTPException(status_code=400, detail="SSID fehlt.")
            
        if system == "Linux":
            try:
                subprocess.check_call(['nmcli', 'radio', 'wifi', 'on'])
                cmd = ['nmcli', 'dev', 'wifi', 'connect', req.ssid]
                if req.password:
                    cmd.extend(['password', req.password])
                subprocess.check_call(cmd)
                return {"status": "ok", "message": f"Erfolgreich mit {req.ssid} verbunden."}
            except Exception as e:
                raise HTTPException(status_code=500, detail=f"WLAN Fehler (Linux): {e}")
                
    raise HTTPException(status_code=400, detail="Unbekannter Modus")

from fastapi.responses import HTMLResponse

@app.get("/")
@app.get("/index.html")
def serve_index():
    cfg_live = load_config()
    version = cfg_live.get("version", "v1.0.0")
    
    html_path = os.path.join("static", "index.html")
    if not os.path.exists(html_path):
        raise HTTPException(status_code=404, detail="index.html nicht gefunden")
        
    with open(html_path, "r", encoding="utf-8") as f:
        content = f.read()
        
    content = content.replace("{{VERSION}}", version)
    return HTMLResponse(
        content=content,
        headers={
            "Cache-Control": "no-store, no-cache, must-revalidate",
            "Pragma": "no-cache",
        },
    )

# Statische Dateien einbinden (muss am Ende stehen!)
os.makedirs("static", exist_ok=True)
app.mount("/", StaticFiles(directory="static", html=True), name="static")

# =============================================================================
# 10. STARTUP
# =============================================================================

def start_socket_service():
    global connection_error_msg, last_disconnect_time
    retry_delay = 5
    max_delay = 300  # Maximal 5 Minuten warten
    logged_missing_creds = False
    while True:
        reconnect_wakeup_event.clear()
        cfg_live = load_config()
        if not has_fwei_credentials(cfg_live):
            if sio.connected:
                try:
                    sio.disconnect()
                except Exception:
                    pass
            connection_error_msg = "Keine Zugangsdaten für feuerwehr.einsatz.or.at hinterlegt. Bitte in der Konfiguration eintragen."
            if not logged_missing_creds:
                logger.info("Keine FWEI-Zugangsdaten hinterlegt. Pausiere Verbindungsversuche bis Zugangsdaten gespeichert werden.")
                logged_missing_creds = True
            update_tray_status("orange", "Keine Zugangsdaten")
            retry_delay = 5
            reconnect_wakeup_event.wait(timeout=30)
            continue

        logged_missing_creds = False
        if login_external():
            connection_error_msg = None
            cookies = http_session.cookies.get_dict()
            cookie_str = "; ".join([f"{k}={v}" for k, v in cookies.items()])
            try:
                cfg_live = load_config()
                sio.connect(
                    cfg_live["credentials"]["base_url"],
                    headers={"Cookie": cookie_str}
                )
                retry_delay = 5  # Reset bei erfolgreicher Verbindung
                update_tray_status("green", "Läuft")
                sio.wait()
            except Exception as e:
                logger.exception(f"Socket.io Verbindung getrennt oder Fehler: ")
                update_tray_status("red", "Fehler/Getrennt")
                if sio.connected:
                    sio.disconnect()
                retry_delay = min(retry_delay * 2, max_delay)
                logger.info(f"Warte {retry_delay} Sekunden vor dem nächsten Verbindungsversuch...")
        else:
            connection_error_msg = "Login fehlgeschlagen. Bitte Zugangsdaten für feuerwehr.einsatz.or.at in den Einstellungen prüfen!"
            update_tray_status("red", "Login fehlgeschlagen")
            if last_disconnect_time is None:
                last_disconnect_time = time.time()
            retry_delay = min(retry_delay * 2, max_delay)
            logger.warning(f"Login fehlgeschlagen. Warte {retry_delay} Sekunden vor dem nächsten Versuch...")
        reconnect_wakeup_event.wait(timeout=retry_delay)


def _wait_for_port_free(host: str, port: int, timeout_seconds: float = 15.0):
    import socket
    bind_host = host if host and host != "0.0.0.0" else "0.0.0.0"
    deadline = time.time() + timeout_seconds
    waited = False
    while time.time() < deadline:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            if platform.system() != "Windows":
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind((bind_host, int(port)))
            sock.close()
            if waited:
                logger.info(f"Port {port} ist wieder frei. Starte Webserver...")
            return
        except OSError:
            try:
                sock.close()
            except Exception:
                pass
            if not waited:
                logger.info(f"Port {port} ist noch belegt (z. B. Neustart nach Update) – warte bis zu {int(timeout_seconds)}s...")
                waited = True
            time.sleep(0.5)
    logger.warning(f"Port {port} war nach {int(timeout_seconds)}s noch belegt – versuche Start trotzdem.")


if __name__ == "__main__":
    logger.info("--- ALARM SERVER GESTARTET ---")
    try:
        _boot_cwd = os.path.dirname(os.path.abspath(__file__))
        _st_boot = _read_update_status(_boot_cwd)
        _raw_path = os.path.join(_boot_cwd, UPDATE_STATUS_FILE)
        if os.path.exists(_raw_path):
            with open(_raw_path, "r", encoding="utf-8") as _f:
                _raw_st = json.load(_f)
            if _raw_st.get("state") in ("running", "restarting") and _raw_st.get("boot_id") != SERVER_BOOT_ID:
                _write_update_status(
                    _boot_cwd,
                    "done",
                    100,
                    "Update erfolgreich abgeschlossen!",
                    target_version=_raw_st.get("target_version", ""),
                )
    except Exception:
        pass
    
    def init_background():
        cfg = load_config()
        audio_cfg = cfg.get("audio", {})
        mode = audio_cfg.get("tts_mode", "local")
        ensure_tts_library(mode)
        if mode == "local":
            ensure_tts_model()
            voice_setting = audio_cfg.get("voice", DEFAULT_LOCAL_VOICE)
            model_name = voice_setting + ".onnx" if not voice_setting.endswith(".onnx") else voice_setting
            if os.path.exists(model_name):
                try:
                    get_piper_voice(model_name)
                except Exception:
                    pass
            
    # Sprachmodell/Bibliothek beim Start sicherstellen
    threading.Thread(target=init_background, daemon=True).start()
    
    t_socket = threading.Thread(target=start_socket_service, daemon=True)
    t_socket.start()

    t_reconnect = threading.Thread(target=scheduled_reconnect_loop, daemon=True)
    t_reconnect.start()

    t_telemetry = threading.Thread(target=telemetry_loop, daemon=True)
    t_telemetry.start()

    cfg_live = load_config()
    _wait_for_port_free(cfg_live["server"]["host"], cfg_live["ui"]["port"])
    uvicorn.run(app, host=cfg_live["server"]["host"], port=cfg_live["ui"]["port"], log_level="error")
