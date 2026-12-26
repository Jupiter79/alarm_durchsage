@echo off
setlocal enabledelayedexpansion

:: --- Administratorrechte anfordern ---
net session >nul 2>&1
if %errorLevel% NEQ 0 (
    echo Fordere Administratorrechte an... Bitte Bestaetigen.
    if "%*"=="" (
        powershell -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    ) else (
        powershell -Command "Start-Process -FilePath '%~f0' -ArgumentList '%*' -Verb RunAs"
    )
    exit /b
)
:: -------------------------------------

set "DEV_MODE=0"
set "TARGET_VERSION="
set "RESOLVED_REF="

:parse_args
if "%~1"=="" goto parse_done
if /I "%~1"=="--dev" goto arg_dev
if /I "%~1"=="--v" goto arg_version
if /I "%~1"=="--version" goto arg_version
shift
goto parse_args

:arg_dev
set "DEV_MODE=1"
shift
goto parse_args

:arg_version
if "%~2"=="" goto err_missing_version
set "TARGET_VERSION=%~2"
shift
shift
goto parse_args

:err_missing_version
echo FEHLER: Nach --v muss eine Versionsnummer angegeben werden, z.B.: install_windows.bat --dev --v 1.3.1
pause
exit /b 1

:parse_done
if not "%TARGET_VERSION%"=="" if not "%DEV_MODE%"=="1" goto err_v_requires_dev
goto args_valid

:err_v_requires_dev
echo FEHLER: Die Option --v bzw. --version ist nur zusammen mit --dev erlaubt, z.B.: install_windows.bat --dev --v %TARGET_VERSION%
pause
exit /b 1

:args_valid

set "LOGFILE=%~dp0install.log"
echo ========================================= > "%LOGFILE%"
echo  Alarm Durchsage Server - Installationslog >> "%LOGFILE%"
echo  Datum: %date% %time% >> "%LOGFILE%"
if not "%TARGET_VERSION%"=="" echo  Ziel-Version: %TARGET_VERSION% >> "%LOGFILE%"
if "%TARGET_VERSION%"=="" if "%DEV_MODE%"=="1" echo  Branch: dev >> "%LOGFILE%"
if "%TARGET_VERSION%"=="" if "%DEV_MODE%"=="0" echo  Modus: Neuestes Release >> "%LOGFILE%"
echo ========================================= >> "%LOGFILE%"

echo =========================================
echo  Alarm Durchsage Server - Windows Installation
if not "%TARGET_VERSION%"=="" echo  Ziel-Version: %TARGET_VERSION%
if "%TARGET_VERSION%"=="" if "%DEV_MODE%"=="1" echo  Branch: dev
if "%TARGET_VERSION%"=="" if "%DEV_MODE%"=="0" echo  Modus: Neuestes Release
echo =========================================
echo.
echo Installationsprotokoll wird gespeichert unter:
echo %LOGFILE%
echo.

:: 1. System-Pakete installieren
echo [1/5] Installiere System-Pakete (Git und VC Redistributable)...
echo [1/5] Installiere System-Pakete... >> "%LOGFILE%"
winget --version >nul 2>&1
if %ERRORLEVEL% NEQ 0 (
    echo Winget nicht gefunden. Versuche Winget AppInstaller nachzuinstallieren...
    echo Versuche Winget zu installieren... >> "%LOGFILE%"
    
    :: VCLibs und UI.Xaml Abhaengigkeiten herunterladen, die oft (z.B. in der Sandbox) fehlen
    powershell -Command "[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; $ProgressPreference = 'SilentlyContinue'; Invoke-WebRequest -UseBasicParsing -Uri 'https://aka.ms/Microsoft.VCLibs.x64.14.00.Desktop.appx' -OutFile 'vclibs.appx'" >> "%LOGFILE%" 2>&1
    powershell -Command "Add-AppxPackage -Path 'vclibs.appx'" >> "%LOGFILE%" 2>&1
    
    powershell -Command "[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; $ProgressPreference = 'SilentlyContinue'; Invoke-WebRequest -UseBasicParsing -Uri 'https://github.com/microsoft/winget-cli/releases/latest/download/Microsoft.DesktopAppInstaller_8wekyb3d8bbwe.msixbundle' -OutFile 'winget.msixbundle'" >> "%LOGFILE%" 2>&1
    powershell -Command "Add-AppxPackage -Path 'winget.msixbundle'" >> "%LOGFILE%" 2>&1
    
    if exist vclibs.appx del vclibs.appx
    if exist uixaml.appx del uixaml.appx
    if exist winget.msixbundle del winget.msixbundle
    
    :: Path für winget aktualisieren
    set "PATH=%LOCALAPPDATA%\Microsoft\WindowsApps;%PATH%"
)

winget --version >nul 2>&1
if %ERRORLEVEL% EQU 0 (
    echo Winget gefunden. Installiere Git und VC Redist... >> "%LOGFILE%"
    winget install -e --id Git.Git --accept-package-agreements --accept-source-agreements --silent >> "%LOGFILE%" 2>&1
    winget install -e --id Microsoft.VCRedist.2015+.x64 --accept-package-agreements --accept-source-agreements --silent >> "%LOGFILE%" 2>&1
) else (
    echo Winget konnte nicht installiert werden. Lade VC Redistributable manuell herunter...
    echo Winget ist nicht verfuegbar. Installiere VC Redist manuell... >> "%LOGFILE%"
    
    powershell -Command "[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; $ProgressPreference = 'SilentlyContinue'; Invoke-WebRequest -UseBasicParsing -Uri 'https://aka.ms/vs/17/release/vc_redist.x64.exe' -OutFile 'vc_redist.exe'" >> "%LOGFILE%" 2>&1
    if exist vc_redist.exe (
        start /wait vc_redist.exe /install /quiet /norestart
        del vc_redist.exe
    )
)

:: PATH in dieser Session aktualisieren (damit Git sofort verfuegbar ist)
echo Aktualisiere Umgebungsvariablen...
echo Aktualisiere Umgebungsvariablen... >> "%LOGFILE%"
for /f "tokens=2*" %%A in ('reg query "HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\Environment" /v Path 2^>nul') do set "SYS_PATH=%%B"
for /f "tokens=2*" %%A in ('reg query "HKCU\Environment" /v Path 2^>nul') do set "USR_PATH=%%B"
set "PATH=%SYS_PATH%;%USR_PATH%;%PATH%;C:\Program Files\Git\cmd"
echo PATH wurde aktualisiert. >> "%LOGFILE%"

:: 2. Projekt herunterladen
echo.
echo [2/5] Lade Projekt herunter...
echo [2/5] Lade Projekt herunter... >> "%LOGFILE%"
set "INSTALL_DIR=%USERPROFILE%\alarm_durchsage"

git --version >nul 2>&1
if %ERRORLEVEL% NEQ 0 goto install_git_fallback
goto git_ready

:install_git_fallback
if exist "%INSTALL_DIR%" goto git_missing_existing
echo Winget konnte Git nicht installieren. Installiere Git als Notloesung direkt...
echo Lade Git Installer herunter... >> "%LOGFILE%"
powershell -Command "[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; $ProgressPreference = 'SilentlyContinue'; Invoke-WebRequest -UseBasicParsing -Uri 'https://github.com/git-for-windows/git/releases/download/v2.46.0.windows.1/Git-2.46.0-64-bit.exe' -OutFile 'git_installer.exe'" >> "%LOGFILE%" 2>&1
if exist git_installer.exe (
    echo Installiere Git im Hintergrund...
    start /wait git_installer.exe /VERYSILENT /NORESTART /NOCANCEL /SP- /CLOSEAPPLICATIONS /RESTARTAPPLICATIONS
    del git_installer.exe
    set "PATH=%PATH%;C:\Program Files\Git\cmd"
)
git --version >nul 2>&1
if %ERRORLEVEL% EQU 0 goto git_ready
echo FEHLER: Git wurde auf diesem System nicht gefunden! >> "%LOGFILE%"
echo =========================================================
echo FEHLER: Git ist nicht installiert oder nicht verfuegbar!
echo.
echo Da Winget auf diesem System fehlt oder fehlschlug,
echo konnte Git nicht automatisch installiert werden.
echo Git ist jedoch zwingend erforderlich, damit das Projekt
echo heruntergeladen und spaeter aktualisiert werden kann.
echo.
echo Bitte lade Git manuell herunter und installiere es:
echo https://git-scm.com/download/win
echo =========================================================
pause
exit /b 1

:git_missing_existing
echo Git nicht verfuegbar, Update uebersprungen. >> "%LOGFILE%"
cd /d "%INSTALL_DIR%"
goto after_checkout

:git_ready
if exist "%INSTALL_DIR%" goto repo_exists
echo Git gefunden, klone Repository... >> "%LOGFILE%"
git clone https://github.com/Jupiter79/alarm_durchsage.git "%INSTALL_DIR%" >> "%LOGFILE%" 2>&1
if not exist "%INSTALL_DIR%" (
    echo FEHLER: Das Projekt konnte nicht heruntergeladen werden.
    echo Bitte ueberpruefe deine Internetverbindung.
    pause
    exit /b 1
)
goto repo_enter

:repo_exists
echo Verzeichnis existiert bereits. Hole neueste Updates...
echo Verzeichnis existiert bereits. Hole neueste Updates... >> "%LOGFILE%"

:repo_enter
cd /d "%INSTALL_DIR%"
echo Wechsle in Verzeichnis: %INSTALL_DIR% >> "%LOGFILE%"

:: Vorhandene config.json, log.json und eigene Gongs vor dem Checkout sichern
set "CFG_BAK=%TEMP%\alarm_install_config.bak.json"
set "LOG_BAK=%TEMP%\alarm_install_log.bak.json"
set "GONGS_BAK=%TEMP%\alarm_install_gongs_bak"
if exist "%CFG_BAK%" del /f /q "%CFG_BAK%" >nul 2>&1
if exist "%LOG_BAK%" del /f /q "%LOG_BAK%" >nul 2>&1
if exist "%GONGS_BAK%" rmdir /s /q "%GONGS_BAK%" >nul 2>&1
if exist "%INSTALL_DIR%\config.json" copy /y "%INSTALL_DIR%\config.json" "%CFG_BAK%" >nul 2>&1
if exist "%INSTALL_DIR%\log.json" copy /y "%INSTALL_DIR%\log.json" "%LOG_BAK%" >nul 2>&1
if exist "%INSTALL_DIR%\gongs" xcopy /e /i /y "%INSTALL_DIR%\gongs" "%GONGS_BAK%" >nul 2>&1

git fetch --all --tags --force >> "%LOGFILE%" 2>&1

if not "%TARGET_VERSION%"=="" goto checkout_specific_version
if "%DEV_MODE%"=="1" goto checkout_dev_branch
goto checkout_latest_release

:checkout_specific_version
set "RESOLVED_REF="
git rev-parse --verify "refs/tags/%TARGET_VERSION%" >nul 2>&1
if %ERRORLEVEL% EQU 0 set "RESOLVED_REF=%TARGET_VERSION%"
if not "%RESOLVED_REF%"=="" goto do_checkout_version
git rev-parse --verify "refs/tags/v%TARGET_VERSION%" >nul 2>&1
if %ERRORLEVEL% EQU 0 set "RESOLVED_REF=v%TARGET_VERSION%"
if not "%RESOLVED_REF%"=="" goto do_checkout_version
git rev-parse --verify "%TARGET_VERSION%^{commit}" >nul 2>&1
if %ERRORLEVEL% EQU 0 set "RESOLVED_REF=%TARGET_VERSION%"
if not "%RESOLVED_REF%"=="" goto do_checkout_version
git rev-parse --verify "origin/%TARGET_VERSION%^{commit}" >nul 2>&1
if %ERRORLEVEL% EQU 0 set "RESOLVED_REF=origin/%TARGET_VERSION%"
if not "%RESOLVED_REF%"=="" goto do_checkout_version
goto err_version_not_found

:err_version_not_found
echo FEHLER: Version '%TARGET_VERSION%' wurde im Repository nicht gefunden!
echo FEHLER: Version '%TARGET_VERSION%' nicht gefunden! >> "%LOGFILE%"
echo Verfuegbare Releases:
git tag --sort=-v:refname
if exist "%CFG_BAK%" del /f /q "%CFG_BAK%" >nul 2>&1
if exist "%LOG_BAK%" del /f /q "%LOG_BAK%" >nul 2>&1
if exist "%GONGS_BAK%" rmdir /s /q "%GONGS_BAK%" >nul 2>&1
pause
exit /b 1

:do_checkout_version
echo Installiere angegebene Version: %RESOLVED_REF%
echo Installiere angegebene Version: %RESOLVED_REF% >> "%LOGFILE%"
git reset --hard >> "%LOGFILE%" 2>&1
git checkout "%RESOLVED_REF%" >> "%LOGFILE%" 2>&1
goto restore_backups

:checkout_dev_branch
set "RESOLVED_REF=dev"
echo Installiere Branch: dev
echo Installiere Branch: dev >> "%LOGFILE%"
git fetch origin dev >> "%LOGFILE%" 2>&1
git reset --hard >> "%LOGFILE%" 2>&1
git checkout dev >> "%LOGFILE%" 2>&1 || git checkout -b dev origin/dev >> "%LOGFILE%" 2>&1
git reset --hard origin/dev >> "%LOGFILE%" 2>&1
goto restore_backups

:checkout_latest_release
set "RESOLVED_REF="
for /f "usebackq delims=" %%R in (`powershell -NoProfile -Command "[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; try { (Invoke-RestMethod -Uri 'https://api.github.com/repos/Jupiter79/alarm_durchsage/releases/latest' -TimeoutSec 15).tag_name } catch { '' }"`) do set "RESOLVED_REF=%%R"
if "%RESOLVED_REF%"=="" for /f "delims=" %%T in ('git tag --sort=-v:refname') do if "!RESOLVED_REF!"=="" set "RESOLVED_REF=%%T"
if "%RESOLVED_REF%"=="" set "RESOLVED_REF=main"
echo Installiere neuestes Release: %RESOLVED_REF%
echo Installiere neuestes Release: %RESOLVED_REF% >> "%LOGFILE%"
git reset --hard >> "%LOGFILE%" 2>&1
git checkout "%RESOLVED_REF%" >> "%LOGFILE%" 2>&1
goto restore_backups

:restore_backups
if exist "%CFG_BAK%" copy /y "%CFG_BAK%" "%INSTALL_DIR%\config.json" >nul 2>&1
if exist "%CFG_BAK%" del /f /q "%CFG_BAK%" >nul 2>&1
if not "%RESOLVED_REF%"=="" if /I not "%RESOLVED_REF%"=="dev" if /I not "%RESOLVED_REF%"=="main" if exist "%INSTALL_DIR%\config.json" (
    powershell -NoProfile -Command "try { $p = '%INSTALL_DIR%\config.json'; $c = Get-Content -Raw -Encoding UTF8 $p | ConvertFrom-Json; $c.version = '%RESOLVED_REF%'; $utf8NoBom = New-Object System.Text.UTF8Encoding $false; [System.IO.File]::WriteAllText($p, ($c | ConvertTo-Json -Depth 20), $utf8NoBom) } catch {}" >> "%LOGFILE%" 2>&1
)
if exist "%LOG_BAK%" copy /y "%LOG_BAK%" "%INSTALL_DIR%\log.json" >nul 2>&1
if exist "%LOG_BAK%" del /f /q "%LOG_BAK%" >nul 2>&1
if exist "%GONGS_BAK%" xcopy /e /i /y "%GONGS_BAK%" "%INSTALL_DIR%\gongs" >nul 2>&1
if exist "%GONGS_BAK%" rmdir /s /q "%GONGS_BAK%" >nul 2>&1

:after_checkout
cd /d "%INSTALL_DIR%"

:: 3. Lokale (portable) Python-Umgebung einrichten
echo.
echo [3/5] Richte portable Python-Umgebung ein...
echo [3/5] Richte portable Python-Umgebung ein... >> "%LOGFILE%"

set "PYTHON_DIR=%INSTALL_DIR%\python-embed"
set "PYTHON_CMD=%PYTHON_DIR%\python.exe"

if not exist "%PYTHON_DIR%\python.exe" (
    echo Lade Python 3.11 Embeddable herunter... >> "%LOGFILE%"
    powershell -Command "[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; $ProgressPreference = 'SilentlyContinue'; Invoke-WebRequest -UseBasicParsing -Uri 'https://www.python.org/ftp/python/3.11.9/python-3.11.9-embed-amd64.zip' -OutFile 'python-embed.zip'" >> "%LOGFILE%" 2>&1
    
    echo Entpacke Python... >> "%LOGFILE%"
    powershell -Command "Expand-Archive -Path 'python-embed.zip' -DestinationPath '%PYTHON_DIR%' -Force" >> "%LOGFILE%" 2>&1
    del python-embed.zip
    
    echo Aktiviere site-packages... >> "%LOGFILE%"
    powershell -Command "(Get-Content '%PYTHON_DIR%\python311._pth') -replace '#import site', 'import site' | Set-Content '%PYTHON_DIR%\python311._pth'" >> "%LOGFILE%" 2>&1
    
    echo Lade get-pip.py herunter und installiere pip... >> "%LOGFILE%"
    powershell -Command "[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; $ProgressPreference = 'SilentlyContinue'; Invoke-WebRequest -UseBasicParsing -Uri 'https://bootstrap.pypa.io/get-pip.py' -OutFile 'get-pip.py'" >> "%LOGFILE%" 2>&1
    "%PYTHON_CMD%" get-pip.py >> "%LOGFILE%" 2>&1
    del get-pip.py
) else (
    echo Portable Python-Umgebung existiert bereits. >> "%LOGFILE%"
)

echo Installiere Python-Abhaengigkeiten...
echo Installiere Python-Abhaengigkeiten... >> "%LOGFILE%"
"%PYTHON_CMD%" -m pip install --upgrade pip >> "%LOGFILE%" 2>&1
"%PYTHON_CMD%" -m pip install -r requirements.txt static-ffmpeg >> "%LOGFILE%" 2>&1

:: 3b. FFmpeg lokal einrichten (100% verlaesslich, ohne PATH-Probleme)
echo.
echo [4/5] Richte FFmpeg lokal ein...
echo [4/5] Richte FFmpeg lokal ein... >> "%LOGFILE%"
%PYTHON_CMD% -c "import static_ffmpeg; static_ffmpeg.add_paths(); import shutil, os; shutil.copy(shutil.which('ffmpeg'), '.'); shutil.copy(shutil.which('ffprobe'), '.')" >> "%LOGFILE%" 2>&1

:: 4. Autostart einrichten
echo.
echo [5/5] Richte Autostart ein...
echo [5/5] Richte Autostart ein... >> "%LOGFILE%"
set "AUTOSTART_DIR=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup"
set "STARTMENU_DIR=%APPDATA%\Microsoft\Windows\Start Menu\Programs"
set "START_BAT=%INSTALL_DIR%\start_alarm_durchsage.bat"

:: Batch-Skript erstellen zum Starten
(
echo @echo off
echo cd /d "%INSTALL_DIR%"
echo "%PYTHON_CMD%" durchsage.py
) > "%START_BAT%"
echo Start-Skript erstellt unter: %START_BAT% >> "%LOGFILE%"

:: Shortcuts im Autostart-Ordner und Startmenue erstellen via PowerShell
set "SHORTCUT_SCRIPT=%INSTALL_DIR%\create_shortcut.ps1"
(
echo $WshShell = New-Object -comObject WScript.Shell
echo $Shortcut = $WshShell.CreateShortcut("%AUTOSTART_DIR%\AlarmDurchsageServer.lnk"^)
echo $Shortcut.TargetPath = "powershell.exe"
echo $Shortcut.Arguments = '-WindowStyle Hidden -Command "Start-Process cmd -ArgumentList ''/c \"%START_BAT%\"'' -WindowStyle Hidden"'
echo $Shortcut.WorkingDirectory = "%INSTALL_DIR%"
echo $Shortcut.Description = "Alarm Durchsage Server Autostart"
echo $Shortcut.Save^(^)
echo $MenuShortcut = $WshShell.CreateShortcut("%STARTMENU_DIR%\Alarmdurchsage Server.lnk"^)
echo $MenuShortcut.TargetPath = "powershell.exe"
echo $MenuShortcut.Arguments = '-WindowStyle Hidden -Command "Start-Process cmd -ArgumentList ''/c \"%START_BAT%\"'' -WindowStyle Hidden"'
echo $MenuShortcut.WorkingDirectory = "%INSTALL_DIR%"
echo $MenuShortcut.Description = "Alarmdurchsage Server starten"
echo $MenuShortcut.Save^(^)
) > "%SHORTCUT_SCRIPT%"

powershell -ExecutionPolicy Bypass -File "%SHORTCUT_SCRIPT%" >> "%LOGFILE%" 2>&1
del "%SHORTCUT_SCRIPT%"
echo Shortcuts im Autostart und Startmenue erstellt. >> "%LOGFILE%"

echo.
echo =========================================
echo Installation abgeschlossen!
echo =========================================
echo ========================================= >> "%LOGFILE%"
echo Installation abgeschlossen! >> "%LOGFILE%"
echo ========================================= >> "%LOGFILE%"

echo Das System wurde erfolgreich installiert und in den Autostart eingetragen.
echo.
echo Der Alarmdurchsage-Server wird nun gestartet...
echo Starte Server... >> "%LOGFILE%"
powershell -Command "Start-Process cmd -ArgumentList '/c \"\"%START_BAT%\"\"' -WindowStyle Hidden"
echo.
echo Der Server läuft nun unsichtbar im Hintergrund. 
echo Du kannst das Webinterface im Browser aufrufen unter:
echo http://localhost:8122
echo.
pause
