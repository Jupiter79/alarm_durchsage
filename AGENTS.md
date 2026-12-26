# AGENTS.md — Verbindliche Projektrichtlinien (`alarm_durchsage`)

Diese Datei beschreibt alle verbindlichen Regeln, Konventionen und technischen Vorgaben für die Arbeit an diesem Repository.

---

## 1. Git- & Release-Workflow

- **Standard-Branch für Änderungen ist `dev`:** Nach jeder Änderung auf `dev` **immer committen und auf `origin/dev` pushen** (sofern der Nutzer nicht ausdrücklich `main` verlangt).
- **Keine direkten Änderungen auf `main`**, außer auf ausdrückliche Anweisung für einen gezielten Hotfix.
- **Releases laufen über PR `dev` → `main`:**
  1. `"version"` in `config.json` auf die neue Versionsnummer (z. B. `v1.5.0`) hochzählen, committen und nach `origin/dev` pushen.
  2. Pull Request von `dev` nach `main` erstellen und per Merge-Commit zusammenführen (den Branch `dev` **nicht** löschen).
  3. **Vor dem Erstellen des GitHub-Releases prüfen, ob ein altes Tag gleichen Namens existiert** (lokal & remote). Falls ja, altes Tag erst löschen (`git tag -d <tag>` und `git push origin :refs/tags/<tag>`), damit GitHub das Release nicht versehentlich an einen veralteten Commit hängt.
  4. Release auf `--target main` erstellen (`gh release create <tag> --target main ...`) und anschließend prüfen, dass `git rev-parse <tag>` exakt `git rev-parse origin/main` entspricht.
  5. Nach Hotfixes oder Releases `main` wieder in `dev` zurückmergen, damit beide Branches synchron bleiben.
- **Installer & Release-Modus:**
  - Beide Installer (`install_linux.sh` und `install_windows.bat`) laden standardmäßig immer das **neueste GitHub-Release** (mit Fallback auf den neuesten Git-Tag) statt einfach `main` zu klonen/ziehen.
  - Beide Installer unterstützen `--dev --v <version>` (z. B. `--dev --v 1.3.1` oder `--dev --v v1.3.1`), um gezielt eine bestimmte Version zu installieren (`--v` ist nur zusammen mit `--dev` erlaubt).
  - Beide Installer unterstützen `--dev` und installieren/aktualisieren dann vom Branch `dev`.
  - Auf `dev` prüft der Updater (`/api/update_check` und `/api/update_run`) **commit-basiert** gegen `origin/dev` (nicht gegen `/releases/latest`) und setzt `version` auf `dev-<kurzer_sha>`.
  - Im Web-Interface erhält der Header auf `dev` einen **orangenen Hintergrund** (`.navbar.navbar-dev`).

---

## 2. Release-Notes-Format

- **Ausschließlich reiner Text (kein Markdown!)**, weil das Update-Banner (`#update-notes-container`) den Text sicher über `textContent` mit `white-space: pre-wrap` anzeigt.
- Keine `###`-Überschriften, kein `**fett**`, keine Backticks `` ` ``.
- Stattdessen eine kurze Einleitung und eine einfache Liste mit `-`:

```text
Was ist neu / geändert in vX.Y.Z:

- Kurzer Stichpunkt 1
- Kurzer Stichpunkt 2
- Kurzer Stichpunkt 3
```

- Dasselbe gilt für Commit-Messages auf `dev`, da diese im `dev`-Update-Banner direkt angezeigt werden: klar, kurz und verständlich formulieren.

---

## 3. Sprache, Zielgruppe & Dokumentation

- **Sprache:** Deutsch für UI, Fehlermeldungen, Release-Notes und `README.md`.
- **Verständlich ohne Programmierjargon:** In der `README.md` und im Web-Interface keine Code-Ausdrücke wie `state == 2`, `data: []` oder interne Konfigurationskeys ohne Erklärung verwenden – alles normal und für Feuerwehr-Anwender nachvollziehbar erklären.
- **Manuelle Linux-Installation in `README.md`:** Immer als Einzeiler angeben, der herunterlädt **und** direkt per `bash install_linux.sh` startet (ohne extra `chmod`, und nicht `| bash`, damit interaktive `read`-Abfragen auf dem Raspberry Pi funktionieren).
- **Korrekte FWEI-Domain:** In Fehlermeldungen und Texten `feuerwehr.einsatz.or.at` verwenden (nicht `feuerwehreinsatz.info`).
- **Datenschutzhinweis (Externes TTS):** Im Hinweis-Popover und in der `README.md` dokumentieren, dass Telefonnummern aus den Einsatzdetails (`description`) vorab automatisch herausgeschnitten und nicht an Microsoft übertragen werden.

---

## 4. Kompatibilität mit allen 3 Installationsarten

Jede Änderung (Installer, Uninstaller, Updater, Audio, Pfade, UI) muss auf **allen 3 offiziellen Installationsarten** zuverlässig funktionieren (plus nativem Linux als Fallback):

1. **Fertiges DietPi OS Image (64-bit, Raspberry Pi):** `install_files/Automation_Custom_Script.sh` ruft `install_linux.sh --install-networkmanager` auf (Docker + `alarm-network-fix.service` + NetworkManager).
2. **Manuelle Installation auf Linux / Raspberry Pi (Docker / Podman):** `install_linux.sh` (inkl. `--dev`, `--dev --v <version>` und `--install-networkmanager`; Standard: neuestes Release).
3. **Manuelle Installation auf Windows (portable Python 3.11 Embeddable):** `install_windows.bat` (inkl. `--dev` und `--dev --v <version>`; Standard: neuestes Release, Autostart- und Startmenü-Verknüpfung `Alarmdurchsage Server.lnk`, System-Tray via `pystray`/`Pillow`).
4. **Manuelle Installation auf macOS (Homebrew + `.venv` + `launchd`):** `install_macos.sh` / `uninstall_macos.sh` (inkl. `--dev` und `--dev --v <version>`; Standard: neuestes Release, Apple Silicon & Intel).

---

## 5. Aufwärtskompatibilität & Updates

- **Benutzerdaten niemals überschreiben:** Bei Updates und Migrationen müssen `config.json` (Passwort, `password_changed`, `output_device`, `gain_db`, Gongs, Abkürzungen, Zugangsdaten usw.) und `log.json` vollständig erhalten bleiben.
- **Defensives Migrieren in `load_config()`:** Neue Konfigurationsfelder nur ergänzen, wenn sie fehlen – bestehende Benutzerwerte dürfen niemals stillschweigend zurückgesetzt werden.
- **Nahtloses Weiterlaufen nach Updates:** Nach einem Update auf einen neuen Sprachmodus-Stand läuft die bisherige Konfiguration im Hintergrund weiter, bis sich ein Admin einloggt und einmalig den Modus bestätigt (`tts_mode_selected`).
- **Kein Polling ohne Zugangsdaten:** Ohne hinterlegte FWEI-Zugangsdaten werden keine Login-/API-Anfragen an `feuerwehr.einsatz.or.at` gesendet (keine `401`-Log-Flut).
- **Cache-Handling im Web-Interface:**
  - `serve_index()` muss `Cache-Control: no-store, no-cache, must-revalidate` und `Pragma: no-cache` setzen.
  - `style.css` und `app.js` werden mit `?v={{VERSION}}` eingebunden (auf `dev` `dev-<kurzer_sha>`), damit der Browser nach jedem Update garantiert neue Assets lädt.
- **Timeouts für GitHub-API-Aufrufe:** Mindestens `timeout=15` verwenden (5 s führt auf langsamen Leitungen / Raspberry Pi zu SSL-Handshake-Timeouts).

---

## 6. Technische Regeln & bekannte Stolperfallen

### Docker & Podman
- Container-Umgebung **immer** mit beiden Checks erkennen:
  `os.path.exists("/.dockerenv") or os.path.exists("/run/.containerenv")` (Podman legt `/run/.containerenv` statt `/.dockerenv` an).
- **Niemals voraussetzen, dass `docker` oder `docker compose` CLI im Container installiert sind.** Stattdessen direkt über den gemounteten Unix-Socket `/var/run/docker.sock` (`http.client` + `socket.AF_UNIX`) arbeiten (`_docker_sock_request()`).
- In `uninstall_linux.sh` `sudo` nur verwenden, wenn `id -u != 0` **und** `command -v sudo` existiert.

### Deinstallation
- Deinstallationslogik nicht inline in `durchsage.py` pflegen, sondern in den eigenständigen Skripten `uninstall_linux.sh` und `uninstall_windows.bat`.
- Über die Weboberfläche muss die Deinstallation auf **allen** Betriebssystemen sichtbar (für Admins) sein und **komplett entkoppelt als eigener Prozess** starten:
  - Container (DietPi / Linux Docker / Podman): Host-Helper über `/var/run/docker.sock` + `nsenter` + `systemd-run --collect` (Fallback: `cgroup.procs` + `nohup`; sekundärer Fallback: Sibling-Container über `docker.sock`).
  - Natives Linux: nach `/tmp/alarm_durchsage_uninstall.sh` kopieren und mit `start_new_session=True` starten.
  - Windows: nach `%TEMP%\alarm_durchsage_uninstall.bat` kopieren und mit `DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP | CREATE_NO_WINDOW` starten.
- **Immer nachfragen, ob Dateien/Installationsordner ebenfalls gelöscht werden sollen** (`j/N` in beiden Skripten, expliziter `confirm()`-Dialog + `delete_files`-Parameter in der Weboberfläche).
- Vor jedem rekursiven Löschen Sicherheitsprüfungen durchführen (kein System-/Benutzerordner wie `/`, `/home`, `$HOME`, `%USERPROFILE%`, `%TEMP%`, `C:\`; Projektmarker wie `durchsage.py`, `docker-compose.yml` oder `config.json` muss vorhanden sein).

### Windows Batch-Dateien (`.bat`)
- **Immer reine CRLF-Zeilenenden (`\r\n`)** – keine einzelnen LF oder CR.
- **Keine unescapeten `)` innerhalb von `if (...)`-Blöcken** (sonst schließt `cmd.exe` den Block vorzeitig und bricht ab).
- **Keine `:label` oder `goto`-Sprünge innerhalb von `if (...)`-Blöcken** – immer Top-Level-Labels verwenden.
- **Kein `timeout /t`** in Skripten, die entkoppelt/ohne Konsole laufen können – stattdessen `ping 127.0.0.1 -n <sekunden+1> >nul`.
- Bei UAC-Erhöhung (`Start-Process ... -Verb RunAs`) übergebene Argumente (`%*`) mit `-ArgumentList` weitergeben, damit Flags wie `--dev` nicht verloren gehen.
- Vor dem Löschen des eigenen Installationsordners nach `%TEMP%` kopieren und von dort ausführen (und am Ende per `(goto) 2>nul & del /f /q "%~f0"` selbst löschen).
- Bei `cmd.exe /c` mit möglichen Leerzeichen im Pfad doppelte äußere Anführungszeichen nutzen (`cmd.exe /c ""{pfad}""`).
- Startmenü-Verknüpfung (`Alarmdurchsage Server.lnk`) beim Installieren anlegen und beim Deinstallieren (`%APPDATA%` und `%ProgramData%`) entfernen.

### TTS & Web-UI
- **Lokales TTS (Piper):** Standardgeschwindigkeit `-30%`, Standardwerte `local_sentence_silence: 0.4`, `local_noise_scale: 0.667`, `local_noise_w_scale: 0.8`, `local_normalize_audio: true`. Parameter dynamisch gegen `inspect.signature(SynthesisConfig).parameters` übergeben (inkl. Chunk-Fallback für ältere `piper-tts`-Versionen ohne `sentence_silence`).
- **Externes TTS (`edge-tts`):** Nur live getestete, funktionierende deutsche Stimmen in das Dropdown aufnehmen; Option zur manuellen Eingabe eigener Modellnamen und Link zur Microsoft-Stimmenliste immer beibehalten.
- **Eingeklappte Popovers / Hinweise:** Bei Hover-/Klick-Popovers (z. B. `.tts-privacy-popover`) immer zusätzlich inline `style="display:none;"` setzen und im CSS per `:hover` / `.open` mit `display: block !important;` öffnen – kein dauerhaft klebendes `:focus-within`.
- **Konfigurations-UI:** Wake on LAN steht als eigener Abschnitt mit eigener Überschrift ganz unten. Checkboxen in `saveConfig()` explizit als Boolean (`el.checked`) speichern.

---

## 7. Pflicht-Checks vor jedem Commit/Push

Je nach geänderten Dateien mindestens ausführen:

- Python: `python3 -m py_compile durchsage.py` (und ggf. `__pycache__` entfernen)
- JavaScript: `node --check static/app.js`
- Shell: `bash -n install_linux.sh uninstall_linux.sh install_macos.sh uninstall_macos.sh`
- Windows Batch: reines CRLF (`\r\n`), keine `:label` in `(...)`-Blöcken, keine unescapeten `)` in `(...)`-Blöcken, kein `timeout /t`
- Git: `git status -s` prüfen (keine temporären Dateien, keine Testartefakte oder `__pycache__` committen)
