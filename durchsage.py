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
import tempfile
try:
    import numpy as np
    import onnxruntime as ort
    import phonemizer
    from kokoro_onnx import Kokoro
    from kokoro_onnx.tokenizer import Tokenizer
except ImportError:
    print("Installiere fehlende TTS-Abhängigkeiten nach Update...", flush=True)
    _req_dir = os.path.dirname(os.path.abspath(__file__))
    _req_file = os.path.join(_req_dir, "requirements.txt")
    if os.path.exists(_req_file):
        subprocess.check_call([sys.executable, "-m", "pip", "install", "-r", _req_file], cwd=_req_dir)
    else:
        subprocess.check_call([sys.executable, "-m", "pip", "install", "kokoro-onnx", "numpy"], cwd=_req_dir)
    import numpy as np
    import onnxruntime as ort
    import phonemizer
    from kokoro_onnx import Kokoro
    from kokoro_onnx.tokenizer import Tokenizer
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

def load_config():
    if not os.path.exists(CONFIG_FILE):
        default_cfg = {
            "repeatAlert": [1.5, 3, 4.5],
            "server": {"host": "0.0.0.0"},
            "ui": {"port": 8122, "password": "122", "user_hash": "", "password_changed": False, "alarm_mode": "full"},
            "credentials": {"base_url": "https://feuerwehr.einsatz.or.at", "username": "", "password": ""},
            "connection": {"reconnect_hours": 19},
            "audio": {"voice": "kokoro-de-killian", "gain_db": 3, "rate": "-2%", "gong_pause_sec": 1, "sentence_silence_sec": 0.55, "output_device": ""},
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
            "wake_on_lan": {"macs": "", "port": 9}
        }
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(default_cfg, f, indent=4, ensure_ascii=False)
        logger.info(f"{CONFIG_FILE} wurde mit Standardwerten erstellt.")

    with open(CONFIG_FILE, "r", encoding="utf-8") as f:
        c = json.load(f)
        
    config_changed = False
    
    voice = c.get("audio", {}).get("voice", "")
    valid_voices = [
        "kokoro-de-killian",
        "kokoro-de-martin",
        "kokoro-de-victoria"
    ]
    if "audio" not in c:
        c["audio"] = {}
        config_changed = True
    if voice not in valid_voices:
        c["audio"]["voice"] = "kokoro-de-killian"
        rate_str = c["audio"].get("rate")
        migrate_rate = rate_str is None
        if isinstance(rate_str, str) and "%" in rate_str:
            try:
                if int(rate_str.replace("%", "").replace("+", "").strip()) <= -25:
                    migrate_rate = True
            except ValueError:
                migrate_rate = True
        if migrate_rate:
            c["audio"]["rate"] = "-2%"
        gain_val = c["audio"].get("gain_db")
        if gain_val is None or gain_val == 9:
            c["audio"]["gain_db"] = 3
        config_changed = True
    if "sentence_silence_sec" not in c["audio"]:
        c["audio"]["sentence_silence_sec"] = 0.55
        config_changed = True
        
    if "version" not in c:
        try:
            cwd = os.path.dirname(os.path.abspath(__file__))
            tag = subprocess.check_output(["git", "describe", "--tags", "--abbrev=0"], cwd=cwd, text=True, stderr=subprocess.DEVNULL).strip()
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
http_session = requests.Session()
sio = socketio.Client(logger=False, engineio_logger=False, reconnection=True)
last_disconnect_time = time.time()
connection_error_msg = None

log_lock = threading.Lock()
timers_lock = threading.Lock()
auth_lock = threading.Lock()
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

def robust_api_get(url):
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
    ts = int(time.time() * 1000)
    cfg_live = load_config()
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
    ts = int(time.time() * 1000)
    cfg_live = load_config()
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

# Globale Variablen für das geladene Kokoro-Sprachmodell
TTS_MODELS_DIR = "tts_models"
DEFAULT_TTS_VOICE = "kokoro-de-killian"
TTS_SAMPLE_RATE = 24000
TTS_MODEL_SPECS = {
    "kokoro-de-killian": {
        "type": "kokoro_onnx",
        "model_dir": "kokoro-de-martin",
        "files": {
            "kokoro-martin.onnx": "https://huggingface.co/Godelaune/Kokoro-82M-ONNX-German-Martin/resolve/main/kokoro-martin.onnx",
            "voices-martin.npz": "https://huggingface.co/Godelaune/Kokoro-82M-ONNX-German-Martin/resolve/main/voices-martin.npz",
        },
        "model_file": "kokoro-martin.onnx",
        "voices_file": "voices-martin.npz",
        "voice_name": "martin",
        "eq_profile": "killian",
        "pitch_factor": 0.87,
    },
    "kokoro-de-martin": {
        "type": "kokoro_onnx",
        "model_dir": "kokoro-de-martin",
        "files": {
            "kokoro-martin.onnx": "https://huggingface.co/Godelaune/Kokoro-82M-ONNX-German-Martin/resolve/main/kokoro-martin.onnx",
            "voices-martin.npz": "https://huggingface.co/Godelaune/Kokoro-82M-ONNX-German-Martin/resolve/main/voices-martin.npz",
        },
        "model_file": "kokoro-martin.onnx",
        "voices_file": "voices-martin.npz",
        "voice_name": "martin",
        "eq_profile": "default",
        "pitch_factor": 1.0,
    },
    "kokoro-de-victoria": {
        "type": "victoria_int8",
        "model_dir": "kokoro-de-victoria",
        "files": {
            "model.int8.onnx": "https://huggingface.co/Benjamin-Wegener/kokoro-german-victoria-onnx-int8/resolve/main/model.int8.onnx",
            "voices.bin": "https://huggingface.co/Benjamin-Wegener/kokoro-german-victoria-onnx-int8/resolve/main/voices.bin",
            "tokens.txt": "https://huggingface.co/Benjamin-Wegener/kokoro-german-victoria-onnx-int8/resolve/main/tokens.txt",
        },
        "model_file": "model.int8.onnx",
        "voices_file": "voices.bin",
        "tokens_file": "tokens.txt",
        "eq_profile": "default",
        "pitch_factor": 1.0,
    },
}

tts_lock = threading.Lock()
global_voice = None
global_voice_name = None
global_tokenizer = None

def _get_tokenizer():
    global global_tokenizer
    if global_tokenizer is None:
        global_tokenizer = Tokenizer()
    return global_tokenizer

def _load_tokens_txt(path: str) -> dict:
    vocab = {}
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\n")
            if not line:
                continue
            parts = line.rsplit(" ", 1)
            if len(parts) == 2:
                vocab[parts[0]] = int(parts[1])
    return vocab

def _make_ort_session(model_path: str) -> ort.InferenceSession:
    opts = ort.SessionOptions()
    opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    return ort.InferenceSession(model_path, sess_options=opts, providers=["CPUExecutionProvider"])

def get_tts_engine(voice_setting: str):
    global global_voice, global_voice_name
    if voice_setting not in TTS_MODEL_SPECS:
        voice_setting = DEFAULT_TTS_VOICE

    if global_voice is None or global_voice_name != voice_setting:
        spec = TTS_MODEL_SPECS[voice_setting]
        model_dir = os.path.join(TTS_MODELS_DIR, spec.get("model_dir", voice_setting))
        logger.info(f"Lade Kokoro-Sprachmodell '{voice_setting}' in den Arbeitsspeicher...")
        tok = _get_tokenizer()
        model_path = os.path.join(model_dir, spec["model_file"])
        voices_path = os.path.join(model_dir, spec["voices_file"])

        if spec["type"] == "kokoro_onnx":
            session = _make_ort_session(model_path)
            kokoro = Kokoro.from_session(session, voices_path)
            global_voice = {
                "type": "kokoro_onnx",
                "model": kokoro,
                "voice_name": spec["voice_name"],
                "vocab": tok.vocab,
                "eq_profile": spec.get("eq_profile", "default"),
                "pitch_factor": spec.get("pitch_factor", 1.0),
            }
        else:
            session = _make_ort_session(model_path)
            voices = np.fromfile(voices_path, dtype=np.float32).reshape(-1, 256)
            vocab = _load_tokens_txt(os.path.join(model_dir, spec["tokens_file"]))
            global_voice = {
                "type": "victoria_int8",
                "session": session,
                "voices": voices,
                "vocab": vocab,
                "eq_profile": spec.get("eq_profile", "default"),
                "pitch_factor": spec.get("pitch_factor", 1.0),
            }
        global_voice_name = voice_setting
    return global_voice

def format_stichwort(original: str) -> str:
    if not original: return ""

    o = " ".join(original.split())
    u = o.upper()

    kategorie = "Einsatz."
    cfg_live = load_config()
    mapping = cfg_live.get("text_processing", {}).get("keyword_mapping", {})
    found_mapping = False

    for key, klartext in mapping.items():
        if u.startswith(key.upper()):
            kategorie = f"{klartext}."
            found_mapping = True
            break

    if not found_mapping:
        if re.match(r"^[BF]\d*", u):
            kategorie = "Brandeinsatz."
        elif u.startswith("T"):
            kategorie = "Technischer Einsatz."

    return expand_units(f"{kategorie} {o}.")


def create_announcement_text(data: dict) -> str:
    stichwort = format_stichwort(data.get("type", ""))

    adresse_raw = data.get("additionalAddressInfo", "")
    desc = normalize_text(data.get("description", ""))
    gemeinde = (data.get("placeLAWZ") or "").strip()

    addr = adresse_raw or ""
    cfg_live = load_config()
    addr_replacements = cfg_live.get("text_processing", {}).get("address_replacements", {})
    if addr:
        for search, replace in addr_replacements.items():
            addr = addr.replace(search, replace)
        addr = addr.replace("!", ", ")
        lines = [" ".join(l.strip().split()) for l in addr.splitlines() if l.strip()]
        addr_full = ", ".join(lines)
        addr_full = re.sub(r"\s*,\s*,+", ", ", addr_full).strip(" ,")
    else:
        addr_full = ""

    parts = []
    if stichwort:
        parts.append(stichwort.rstrip(".! ") + ".")
    if addr_full:
        parts.append(addr_full.rstrip(".! ") + ".")
    if gemeinde:
        parts.append(f"Gemeinde {gemeinde.rstrip('.! ')}.")
    if desc:
        parts.append(f"Information: {desc}")

    return " ".join(parts)

def refine_text_for_tts(text: str) -> str:
    """Verbessert die deutsche Aussprache für eSpeak-NG / Kokoro (nur intern für TTS, nicht im Log)."""
    if not text:
        return ""

    # Komplett großgeschriebene Wörter (ab 4 Buchstaben) normalisieren, außer bekannte Abkürzungen
    known_acronyms = {"BMA", "EKZ", "HRM", "LAWZ", "FF", "ÖBB", "LKW", "PKW", "UFT", "KLFV", "RD", "RK"}
    def _fix_caps(match):
        w = match.group(0)
        return w if w in known_acronyms else w.capitalize()
    text = re.sub(r"\b[A-ZÄÖÜ]{4,}\b", _fix_caps, text)

    # Einsatzcodes und gängige Feuerwehr-Abkürzungen klar trennen
    text = re.sub(r"\b([BTFS])(\d+)\b", r"\1 \2", text)
    text = re.sub(r"\bBMA\b", "B M A", text)
    text = re.sub(r"\bEKZ\b", "E K Z", text)
    text = re.sub(r"\bVU\b", "V U", text)

    # Gezielte Aussprachekorrekturen für bekannte eSpeak-NG-Schwächen im Deutschen
    pronunciation_fixes = (
        (r"Brandmeldealarm", "Brandmelde-Alarm"),
        (r"Brandmeldeanlage", "Brandmelde-Anlage"),
        (r"container", "kontehner"),
        (r"Container", "Kontehner"),
        (r"\bausgelöst\b", "ausgelöhst"),
        (r"\bÖlspur\b", "Öhlspur"),
        (r"\bHeizöl\b", "Heizöhl"),
    )
    for pattern, replacement in pronunciation_fixes:
        text = re.sub(pattern, replacement, text)

    return text

def de_phonemize(text: str, vocab: dict) -> str:
    refined = refine_text_for_tts(text)
    ph = phonemizer.phonemize(refined, "de", preserve_punctuation=True, with_stress=True)
    # Kritischer Fix: Das deutsche kurze ü (ʏ) fehlt im Standard-Kokoro-Vokabular -> auf y mappen!
    ph = ph.replace("ʏ", "y")
    ph = "".join(c for c in ph if c in vocab)
    return ph.strip()

def split_tts_segments(text: str) -> list:
    """Teilt den Durchsagetext in natürliche Sprechabschnitte für saubere Pausen."""
    text = (text or "").strip()
    if not text:
        return []

    # Geschützte Punkte (Abkürzungen, Datum, Dezimal-/Ordnungszahlen) kurz maskieren
    sentinel = "\u0000"
    protected = re.sub(r"\b(Dr|Prof|Nr|St|Str|ca|bzgl|bzw|inkl|zzgl|ggf|etc|usw|Min|Sek|Std|Abb|Abs|vgl)\.", rf"\1{sentinel}", text, flags=re.IGNORECASE)
    protected = re.sub(r"(\d)\.(\d)", rf"\1{sentinel}\2", protected)
    protected = re.sub(r"\b(\d{1,2})\.(?=\s+(?:Jänner|Januar|Februar|März|April|Mai|Juni|Juli|August|September|Oktober|November|Dezember|OG|EG|DG|UG)\b)", rf"\1{sentinel}", protected, flags=re.IGNORECASE)

    raw_parts = re.split(r"(?<=[.!?])\s+|\n+", protected)
    segments = []
    for part in raw_parts:
        seg = part.replace(sentinel, ".").strip()
        if seg:
            segments.append(seg)
    return segments

def ensure_tts_model(voice_setting=None):
    if not voice_setting:
        cfg_live = load_config()
        voice_setting = cfg_live.get("audio", {}).get("voice", DEFAULT_TTS_VOICE)

    if voice_setting not in TTS_MODEL_SPECS:
        voice_setting = DEFAULT_TTS_VOICE

    spec = TTS_MODEL_SPECS[voice_setting]
    model_dir = os.path.join(TTS_MODELS_DIR, spec.get("model_dir", voice_setting))
    os.makedirs(model_dir, exist_ok=True)

    all_exist = all(os.path.exists(os.path.join(model_dir, fname)) for fname in spec["files"])
    if all_exist:
        return True

    logger.info(f"Lade Kokoro TTS Modell '{voice_setting}' herunter... Bitte warten.")
    try:
        import ssl
        import certifi
        try:
            ssl._create_default_https_context = lambda: ssl.create_default_context(cafile=certifi.where())
        except Exception as e:
            logger.warning(f"Konnte Zertifikatsdatenbank nicht laden: {e}")

        for fname, url in spec["files"].items():
            target_path = os.path.join(model_dir, fname)
            if os.path.exists(target_path):
                continue
            tmp_path = target_path + ".tmp"
            if os.path.exists(tmp_path):
                logger.info(f"Download für {fname} läuft bereits. Warte...")
                for _ in range(180):
                    time.sleep(1)
                    if os.path.exists(target_path):
                        break
                    if not os.path.exists(tmp_path):
                        logger.warning(f"Paralleler Download für {fname} wurde abgebrochen. Starte neu...")
                        break
                if os.path.exists(target_path):
                    continue
            logger.info(f"Lade Datei {fname}...")
            urllib.request.urlretrieve(url, tmp_path)
            os.replace(tmp_path, target_path)

        logger.info(f"Download für '{voice_setting}' abgeschlossen.")

        # Direkt in den RAM vorladen
        try:
            with tts_lock:
                get_tts_engine(voice_setting)
        except Exception as e:
            logger.warning(f"Konnte Modell '{voice_setting}' nicht vorladen: {e}")

        return True
    except Exception as e:
        logger.error(f"Fehler beim Herunterladen des Sprachmodells '{voice_setting}': {e}")
        for fname in spec["files"]:
            tmp_path = os.path.join(model_dir, fname + ".tmp")
            if os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass
        return False

def _synthesize_segment_audio(engine: dict, segment_text: str, speed: float) -> np.ndarray:
    ph = de_phonemize(segment_text, engine["vocab"])
    if not ph:
        return np.zeros(0, dtype=np.float32)

    if engine["type"] == "kokoro_onnx":
        audio, _ = engine["model"].create(
            ph,
            voice=engine["voice_name"],
            speed=speed,
            lang="de",
            is_phonemes=True,
            trim=True,
        )
        return np.asarray(audio, dtype=np.float32).squeeze()

    vocab = engine["vocab"]
    toks = [0] + [vocab[c] for c in ph if c in vocab] + [0]
    if len(toks) <= 2:
        return np.zeros(0, dtype=np.float32)
    voices = engine["voices"]
    style = voices[min(len(toks) - 2, len(voices) - 1)].reshape(1, 256)
    audio = engine["session"].run(
        None,
        {
            "tokens": np.array([toks], dtype=np.int64),
            "style": style,
            "speed": np.array([speed], dtype=np.float32),
        },
    )[0]
    return np.asarray(audio, dtype=np.float32).squeeze()

def _write_wav_int16(filepath: str, samples: np.ndarray, sample_rate: int = TTS_SAMPLE_RATE):
    samples = np.asarray(samples, dtype=np.float32)
    samples = np.clip(samples, -1.0, 1.0)
    pcm = (samples * 32767.0).astype(np.int16)
    with wave.open(filepath, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm.tobytes())

def _master_audio_for_speaker(in_wav: str, out_wav: str, gain_db: float = 3.0, voice_profile: str = "default", pitch_factor: float = 1.0) -> bool:
    """Lautsprecher-Mastering: optionales Killian-Stil-Profil, Hochpass, sanfte Kompression, Limiter gegen Clipping."""
    gain_db = max(-20.0, min(18.0, float(gain_db)))
    if voice_profile == "killian":
        pitch_chain = ""
        if abs(pitch_factor - 1.0) > 1e-4:
            pitch_chain = f"asetrate={int(TTS_SAMPLE_RATE * pitch_factor)},aresample=44100,atempo={1.0 / pitch_factor:.5f},"
        af = (
            f"{pitch_chain}"
            f"highpass=f=75,"
            f"equalizer=f=145:t=q:w=1.0:g=3.2,"
            f"equalizer=f=720:t=q:w=1.1:g=-3.5,"
            f"equalizer=f=3000:t=q:w=1.2:g=3.8,"
            f"equalizer=f=5500:t=q:w=1.3:g=3.0,"
            f"acompressor=threshold=-18dB:ratio=2.5:attack=10:release=120:makeup=2dB,"
            f"volume={gain_db}dB,"
            f"alimiter=limit=0.89:attack=5:release=50:level=disabled"
        )
    else:
        af = (
            f"highpass=f=80,"
            f"acompressor=threshold=-18dB:ratio=2.5:attack=10:release=120:makeup=2dB,"
            f"volume={gain_db}dB,"
            f"alimiter=limit=0.89:attack=5:release=50:level=disabled"
        )
    try:
        subprocess.run(
            ["ffmpeg", "-y", "-i", in_wav, "-af", af, "-ar", "44100", "-ac", "1", out_wav],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return os.path.exists(out_wav) and os.path.getsize(out_wav) > 0
    except Exception as e:
        logger.warning(f"FFmpeg-Mastering fehlgeschlagen, verwende unkomprimierte WAV: {e}")
        return False

async def generate_tts(text, filename):
    if not text or not text.strip():
        return None

    if os.path.exists(filename):
        try:
            os.remove(filename)
        except Exception:
            logger.exception("Unhandled exception ignored:")

    cfg_live = load_config()
    temp_wav = None
    try:
        voice_setting = cfg_live.get("audio", {}).get("voice", DEFAULT_TTS_VOICE)
        if voice_setting not in TTS_MODEL_SPECS:
            voice_setting = DEFAULT_TTS_VOICE

        if not ensure_tts_model(voice_setting):
            return None

        # Sprechgeschwindigkeit berechnen (-2% bedeutet 2% ruhiger als normal)
        rate_str = cfg_live.get("audio", {}).get("rate", "-2%")
        rate_val = 0
        if isinstance(rate_str, str) and "%" in rate_str:
            try:
                rate_val = int(rate_str.replace("%", "").replace("+", "").strip())
            except ValueError:
                pass
        speed = max(0.6, min(1.5, 1.0 + (rate_val / 100.0)))

        try:
            sentence_silence = float(cfg_live.get("audio", {}).get("sentence_silence_sec", 0.55))
            if sentence_silence < 0:
                sentence_silence = 0.0
        except (TypeError, ValueError):
            sentence_silence = 0.55

        try:
            gain_db = float(cfg_live.get("audio", {}).get("gain_db", 3.0))
        except (TypeError, ValueError):
            gain_db = 3.0

        segments = split_tts_segments(text)
        if not segments:
            return None

        # Kurzes Vor-/Nachlauf-Padding verhindert abgeschnittene Silben auf Bluetooth/ELA-Anlagen
        pad = np.zeros(int(TTS_SAMPLE_RATE * 0.18), dtype=np.float32)
        pause = np.zeros(int(TTS_SAMPLE_RATE * sentence_silence), dtype=np.float32)

        def _synthesize_all():
            global global_voice, global_voice_name
            with tts_lock:
                _get_tokenizer()
                try:
                    engine = get_tts_engine(voice_setting)
                except Exception as e:
                    logger.warning(f"Sprachmodell '{voice_setting}' defekt. Erzwinge Neu-Download... ({e})")
                    spec = TTS_MODEL_SPECS[voice_setting]
                    model_dir = os.path.join(TTS_MODELS_DIR, spec.get("model_dir", voice_setting))
                    for fname in spec["files"]:
                        p = os.path.join(model_dir, fname)
                        if os.path.exists(p):
                            try:
                                os.remove(p)
                            except OSError:
                                pass
                    global_voice = None
                    global_voice_name = None
                    ensure_tts_model(voice_setting)
                    engine = get_tts_engine(voice_setting)

                chunks = [pad]
                for i, seg in enumerate(segments):
                    seg_audio = _synthesize_segment_audio(engine, seg, speed=speed)
                    if seg_audio.size > 0:
                        if len(chunks) > 1 and sentence_silence > 0:
                            chunks.append(pause)
                        chunks.append(seg_audio)
                if len(chunks) == 1:
                    return None
                chunks.append(pad)
                return np.concatenate(chunks)

        audio = await asyncio.to_thread(_synthesize_all)
        if audio is None or audio.size == 0:
            return None

        fd, temp_wav = tempfile.mkstemp(suffix=".wav")
        os.close(fd)
        _write_wav_int16(temp_wav, audio, TTS_SAMPLE_RATE)

        spec = TTS_MODEL_SPECS[voice_setting]
        if _master_audio_for_speaker(
            temp_wav,
            filename,
            gain_db=gain_db,
            voice_profile=spec.get("eq_profile", "default"),
            pitch_factor=spec.get("pitch_factor", 1.0),
        ):
            return filename

        # Fallback: rohe WAV ohne Clipping kopieren
        shutil.copyfile(temp_wav, filename)
        return filename
    except Exception:
        logger.exception("TTS Fehler: ")
        return None
    finally:
        if temp_wav and os.path.exists(temp_wav):
            try:
                os.remove(temp_wav)
            except OSError:
                pass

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
        "additionalAddressInfo": "Burgplatz 1, Musterstadt",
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
    
    if data.password == cfg_live["ui"]["password"]:
        token = secrets.token_hex(32)
        active_sessions[token] = "admin"
        response.set_cookie(key="session_token", value=token, httponly=True, samesite='lax')
        return {"status": "ok", "password_changed": cfg_live["ui"]["password_changed"], "role": "admin"}
    elif user_hash and data.password == user_hash:
        token = secrets.token_hex(32)
        active_sessions[token] = "user"
        response.set_cookie(key="session_token", value=token, httponly=True, samesite='lax')
        return {"status": "ok", "password_changed": True, "role": "user"}
        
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
    if session_token in active_sessions:
        role = active_sessions[session_token]
        return {"authenticated": True, "password_changed": cfg_live["ui"]["password_changed"], "role": role}
    return {"authenticated": False}

@app.get("/api/update_check")
def api_update_check(session_token: Optional[str] = Cookie(None)):
    if session_token not in active_sessions or active_sessions.get(session_token) != "admin":
        raise HTTPException(status_code=401, detail="Unauthorized (Admin only)")
    
    cfg_live = load_config()
    current_version = cfg_live.get("version", "v1.0.0")
    
    try:
        resp = requests.get("https://api.github.com/repos/Jupiter79/alarm_durchsage/releases/latest", timeout=5)
        if resp.status_code == 200:
            latest_version = resp.json().get("tag_name", current_version)
            
            # Simple SemVer comparison (v1.0.1 -> (1, 0, 1))
            def parse_ver(v):
                try: return tuple(map(int, v.lstrip('v').split('.')))
                except: return (0,0,0)
                
            is_newer = parse_ver(latest_version) > parse_ver(current_version)
            update_available = (is_newer and latest_version.startswith("v"))
            return {"current": current_version, "latest": latest_version, "update_available": update_available}
    except Exception as e:
        logger.exception(f"Fehler beim Prüfen auf Updates: ")
    return {"current": current_version, "latest": current_version, "update_available": False}

@app.post("/api/update_run")
def api_update_run(session_token: Optional[str] = Cookie(None)):
    if session_token not in active_sessions or active_sessions.get(session_token) != "admin":
        raise HTTPException(status_code=401, detail="Unauthorized (Admin only)")
    
    def run_update():
        logger.info("Starte Update-Prozess...")
        try:
            cwd = os.path.dirname(os.path.abspath(__file__))
            
            # Sichern in Memory und als Datei
            memory_cfg = None
            memory_log = None
            try:
                memory_cfg = load_config()
                if os.path.exists(os.path.join(cwd, "log.json")):
                    with open(os.path.join(cwd, "log.json"), "r", encoding="utf-8") as f:
                        memory_log = json.load(f)
            except Exception:
                pass

            if os.path.exists(os.path.join(cwd, CONFIG_FILE)):
                shutil.copy(os.path.join(cwd, CONFIG_FILE), os.path.join(cwd, CONFIG_FILE + ".bak"))
            if os.path.exists(os.path.join(cwd, "log.json")):
                shutil.copy(os.path.join(cwd, "log.json"), os.path.join(cwd, "log.json.bak"))
                
            # Auf Linux/Docker kann es zu 'dubious ownership' Fehlern kommen, wenn der Owner abweicht.
            # Um dies zuverlässig für diesen Aufruf zu beheben, nutzen wir -c safe.directory=*
            def run_git(args, **kwargs):
                try:
                    subprocess.run(["git", "-c", "safe.directory=*"] + args, check=True, cwd=cwd, capture_output=True, text=True, **kwargs)
                except subprocess.CalledProcessError as e:
                    logger.error(f"Git Kommando fehlgeschlagen: {e.cmd}\nStderr: {e.stderr}")
                    raise

            run_git(["fetch", "--tags", "--force"])
            
            resp = requests.get("https://api.github.com/repos/Jupiter79/alarm_durchsage/releases/latest", timeout=5)
            latest_version = resp.json().get("tag_name")
            
            if latest_version:
                run_git(["reset", "--hard"])
                run_git(["checkout", latest_version])
                
                # Sicherstellen, dass log nicht getrackt wird
                subprocess.run(["git", "-c", "safe.directory=*", "rm", "--cached", "log.json"], cwd=cwd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            
            # Wiederherstellen aus Memory (100% sicher gegen Datei-Wipe)
            if memory_cfg:
                if latest_version:
                    memory_cfg["version"] = latest_version
                save_config(memory_cfg)
            elif os.path.exists(os.path.join(cwd, CONFIG_FILE + ".bak")):
                shutil.copy(os.path.join(cwd, CONFIG_FILE + ".bak"), os.path.join(cwd, CONFIG_FILE))
                if latest_version:
                    try:
                        c = load_config()
                        c["version"] = latest_version
                        save_config(c)
                    except Exception:
                        pass
                
            if memory_log:
                with open(os.path.join(cwd, "log.json"), "w", encoding="utf-8") as f:
                    json.dump(memory_log, f, indent=4, ensure_ascii=False)
            elif os.path.exists(os.path.join(cwd, "log.json.bak")):
                shutil.copy(os.path.join(cwd, "log.json.bak"), os.path.join(cwd, "log.json"))

            # Sicherstellen, dass gitignore existiert und Logs sowie Modelle enthält
            gitignore_path = os.path.join(cwd, ".gitignore")
            ignore_content = ""
            if os.path.exists(gitignore_path):
                with open(gitignore_path, "r", encoding="utf-8") as f:
                    ignore_content = f.read()
            missing_ignores = [entry for entry in ("log.json", "system.log", "tts_models/") if entry not in ignore_content]
            if missing_ignores:
                with open(gitignore_path, "a", encoding="utf-8") as f:
                    f.write("\n" + "\n".join(missing_ignores) + "\n")

            is_docker = os.path.exists("/.dockerenv")
            if is_docker:
                logger.info("Docker Installation erkannt. Installiere Abhängigkeiten und baue Container neu...")
                try:
                    subprocess.run([sys.executable, "-m", "pip", "install", "--no-cache-dir", "-r", "requirements.txt"], cwd=cwd, check=True)
                except Exception as e:
                    logger.error(f"Fehler beim Installieren der Abhängigkeiten im Container: {e}")
                time.sleep(1)
                try:
                    services = subprocess.check_output(["docker", "compose", "ps", "--services"], text=True, cwd=cwd).strip().split('\n')
                    services = [s for s in services if s]
                    if services:
                        subprocess.run(["docker", "compose", "up", "-d", "--build"] + services, check=True, cwd=cwd)
                    else:
                        subprocess.run(["docker", "compose", "up", "-d", "--build"], check=True, cwd=cwd)
                except Exception as ex:
                    logger.error(f"Fehler beim Docker Compose Build/Restart: {ex}")
                os._exit(0)
            elif platform.system() == "Windows":
                logger.info("Windows Installation erkannt. Starte externes Update-Skript (vermeidet DLL-Sperren)...")
                bat_start = os.path.join(cwd, "start_alarm_durchsage.bat")
                vbs_start = os.path.join(cwd, "start_alarm_durchsage.vbs")
                script_path = os.path.abspath(__file__)
                if os.path.exists(bat_start):
                    restart_cmd = f'start "" /min cmd /c "{bat_start}"'
                elif os.path.exists(vbs_start):
                    restart_cmd = f'wscript "{vbs_start}"'
                else:
                    restart_cmd = f'start "" /min "{sys.executable}" "{script_path}"'

                update_bat = os.path.join(cwd, "update_restart.bat")
                with open(update_bat, "w", encoding="utf-8") as bf:
                    bf.write("@echo off\r\n")
                    bf.write(f'cd /d "{cwd}"\r\n')
                    bf.write("ping 127.0.0.1 -n 3 >nul\r\n")
                    bf.write(f'"{sys.executable}" -m pip install -r requirements.txt\r\n')
                    bf.write(f"{restart_cmd}\r\n")
                    bf.write('del "%~f0"\r\n')

                creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
                subprocess.Popen(["cmd", "/c", update_bat], cwd=cwd, creationflags=creation_flags, close_fds=True)
                time.sleep(1)
                os._exit(0)
            else:
                logger.info("Native Linux Installation erkannt. Installiere Abhängigkeiten und starte neu...")
                try:
                    subprocess.run([sys.executable, "-m", "pip", "install", "-r", "requirements.txt"], check=True, cwd=cwd)
                except Exception as ex:
                    logger.error(f"Fehler bei pip install: {ex}")
                time.sleep(2)
                os.execv(sys.executable, [sys.executable, os.path.abspath(__file__)])
        except Exception as e:
            logger.exception(f"Fehler beim Update: ")
            # Auch bei Fehler Config zurückspielen
            if os.path.exists(os.path.join(cwd, CONFIG_FILE + ".bak")):
                shutil.copy(os.path.join(cwd, CONFIG_FILE + ".bak"), os.path.join(cwd, CONFIG_FILE))

    threading.Thread(target=run_update, daemon=True).start()
    return {"status": "Update gestartet"}

@app.post("/api/change_password", dependencies=[Depends(verify_admin_session)])
def api_change_password(data: LoginData):
    if len(data.password) < 3:
        raise HTTPException(status_code=400, detail="Passwort zu kurz")
    cfg_live = load_config()
    cfg_live["ui"]["password"] = data.password
    cfg_live["ui"]["password_changed"] = True
    save_config(cfg_live)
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

@app.post("/api/config", dependencies=[Depends(verify_admin_session)])
def api_save_config(new_config: dict = Body(...)):
    cfg_live = load_config()
    # Neues Passwort wird nicht via config update gespeichert, sondern nur über change_password
    if "password" in new_config.get("ui", {}):
        new_config["ui"]["password"] = cfg_live["ui"]["password"]
        
    old_voice = cfg_live.get("audio", {}).get("voice", "")
    new_voice = new_config.get("audio", {}).get("voice", "")
    
    if old_voice != new_voice:
        logger.info(f"Stimme wurde von '{old_voice}' auf '{new_voice}' geändert. Starte Download falls nötig...")
        ensure_tts_model(voice_setting=new_voice)
            
    save_config(new_config)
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
            "additionalAddressInfo": f"{req.strasse or ''}, {req.ort or ''}".strip(" ,"),
            "placeLAWZ": req.gemeinde or "",
            "description": req.zusatzinfo or ""
        }
        final_text = create_announcement_text(fake_payload)
        
    log_payload = {
        "type": "Manuelle Durchsage" if not is_alarm else f"Manuell: {req.stichwort}, {req.schlagwort or ''}",
        "gong_used": req.gong,
        "additionalAddressInfo": req.text if not is_alarm else f"{req.strasse or ''}, {req.ort or ''}".strip(" ,"),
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
    success = login_external()
    if success:
        connection_error_msg = None
        if sio.connected:
            sio.disconnect()
        return {"success": True}
    else:
        connection_error_msg = "Login fehlgeschlagen. Bitte Zugangsdaten für feuerwehreinsatz.info in den Einstellungen prüfen!"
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

@app.delete("/api/uninstall")
def api_uninstall(session_token: Optional[str] = Cookie(None)):
    if session_token not in active_sessions or active_sessions.get(session_token) != "admin":
        raise HTTPException(status_code=401, detail="Unauthorized (Admin only)")
        
    logger.warning("Benutzer hat Deinstallation angefordert. Führe Uninstaller aus...")
    
    def do_uninstall():
        time.sleep(2)
        install_dir = os.path.dirname(os.path.abspath(__file__))
        is_docker = os.path.exists("/.dockerenv")
        
        if is_docker:
            logger.info("Docker Installation erkannt. Lösche Container...")
            try:
                subprocess.Popen(["docker", "compose", "down", "--rmi", "all", "-v"], cwd=install_dir)
            except Exception as e:
                logger.error(f"Docker uninstall failed: {e}")
            os._exit(0)
        
        elif platform.system() == "Windows":
            logger.info("Windows Native Installation erkannt. Erstelle Uninstall-Skript...")
            import tempfile
            temp_dir = tempfile.gettempdir()
            bat_path = os.path.join(temp_dir, "alarm_durchsage_uninstall.bat")
            
            appdata = os.environ.get('APPDATA', '')
            shortcut_path = os.path.join(appdata, "Microsoft", "Windows", "Start Menu", "Programs", "Startup", "AlarmDurchsageServer.lnk")
            
            with open(bat_path, "w", encoding="utf-8") as f:
                f.write("@echo off\n")
                f.write("timeout /t 2 /nobreak >nul\n")
                f.write(f"taskkill /F /PID {os.getpid()} >nul 2>&1\n")
                f.write(f"if exist \"{shortcut_path}\" del /f /q \"{shortcut_path}\"\n")
                f.write("set count=0\n")
                f.write(":retry\n")
                f.write("timeout /t 1 /nobreak >nul\n")
                f.write(f"rmdir /s /q \"{install_dir}\" >nul 2>&1\n")
                f.write(f"if exist \"{install_dir}\" (\n")
                f.write("    set /a count+=1\n")
                f.write("    if %count% lss 10 goto retry\n")
                f.write(")\n")
                f.write(f"del \"%~f0\"\n")
            
            CREATE_NO_WINDOW = getattr(subprocess, 'CREATE_NO_WINDOW', 0x08000000)
            subprocess.Popen(["cmd.exe", "/c", "start", "/b", "", bat_path], creationflags=CREATE_NO_WINDOW, cwd=temp_dir)
            os._exit(0)
            
        else:
            logger.info("Linux Native Installation erkannt. Erstelle Uninstall-Skript...")
            sh_path = "/tmp/alarm_durchsage_uninstall.sh"
            with open(sh_path, "w", encoding="utf-8", newline='\n') as f:
                f.write("#!/bin/bash\n")
                f.write("sleep 2\n")
                f.write(f"kill -9 {os.getpid()} 2>/dev/null || true\n")
                f.write("if systemctl is-active --quiet alarm-network-fix.service; then\n")
                f.write("  systemctl stop alarm-network-fix.service || true\n")
                f.write("  systemctl disable alarm-network-fix.service || true\n")
                f.write("  rm -f /etc/systemd/system/alarm-network-fix.service\n")
                f.write("  systemctl daemon-reload || true\n")
                f.write("fi\n")
                f.write(f"rm -rf \"{install_dir}\"\n")
                f.write(f"rm -f \"$0\"\n")
            
            os.chmod(sh_path, 0o777)
            subprocess.Popen(["nohup", "bash", sh_path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, preexec_fn=os.setsid)
            os._exit(0)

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
            crit_error = "Fehler: Keine Verbindung zu feuerwehreinsatz.info möglich (Timeout > 20s)."
            
    network_disabled = os.environ.get("NETWORK_MANAGEMENT_DISABLED", "false").lower() == "true"
    cfg_live = load_config()
    return {
        "ffmpeg_installed": has_ffmpeg,
        "os": platform.system(),
        "network_disabled": network_disabled,
        "critical_error": crit_error,
        "alarm_mode": cfg_live.get("ui", {}).get("alarm_mode", "full")
    }


@app.get("/api/gongs", dependencies=[Depends(verify_session)])
def api_get_gongs():
    cfg_live = load_config()
    return cfg_live.get("gongs", [])

@app.post("/api/gongs", dependencies=[Depends(verify_admin_session)])
def api_add_gong(name: str = Form(...), is_alarm: bool = Form(...), file: UploadFile = File(...)):
    cfg_live = load_config()
    gongs = cfg_live.get("gongs", [])
    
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
        
    gongs.append({"id": new_id, "name": name, "is_alarm": is_alarm})
    cfg_live["gongs"] = gongs
    save_config(cfg_live)
    return {"status": "ok", "id": new_id}

@app.put("/api/gongs/{gong_id}", dependencies=[Depends(verify_admin_session)])
def api_update_gong(gong_id: int, data: dict = Body(...)):
    cfg_live = load_config()
    gongs = cfg_live.get("gongs", [])
    for g in gongs:
        if g["id"] == gong_id:
            g["name"] = data.get("name", g["name"])
            g["is_alarm"] = data.get("is_alarm", g["is_alarm"])
            save_config(cfg_live)
            return {"status": "ok"}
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
        return FileResponse(filename, media_type="audio/mpeg")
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
    return HTMLResponse(content=content)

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
    while True:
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
            connection_error_msg = "Login fehlgeschlagen. Bitte Zugangsdaten für feuerwehreinsatz.info in den Einstellungen prüfen!"
            update_tray_status("red", "Login fehlgeschlagen")
            if last_disconnect_time is None:
                last_disconnect_time = time.time()
            retry_delay = min(retry_delay * 2, max_delay)
            logger.warning(f"Login fehlgeschlagen. Warte {retry_delay} Sekunden vor dem nächsten Versuch...")
        time.sleep(retry_delay)


if __name__ == "__main__":
    logger.info("--- ALARM SERVER GESTARTET ---")
    
    def init_background():
        cfg = load_config()
        voice_setting = cfg.get("audio", {}).get("voice", DEFAULT_TTS_VOICE)
        if ensure_tts_model(voice_setting):
            try:
                with tts_lock:
                    get_tts_engine(voice_setting)
            except Exception as e:
                logger.warning(f"Vorladen des Sprachmodells '{voice_setting}' fehlgeschlagen: {e}")
            
    # Sprachmodell beim Start sicherstellen, damit es offline verfügbar ist
    threading.Thread(target=init_background, daemon=True).start()
    
    t_socket = threading.Thread(target=start_socket_service, daemon=True)
    t_socket.start()

    t_reconnect = threading.Thread(target=scheduled_reconnect_loop, daemon=True)
    t_reconnect.start()

    cfg_live = load_config()
    uvicorn.run(app, host=cfg_live["server"]["host"], port=cfg_live["ui"]["port"], log_level="error")
