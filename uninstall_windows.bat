@echo off
setlocal enabledelayedexpansion

:: =====================================================================
::  Alarm Durchsage Server - Windows Deinstallation
::  Unterstuetzt manuellen Aufruf (Doppelklick) und automatischen
::  entkoppelten Aufruf aus der Weboberflaeche.
:: =====================================================================

if not defined UNINSTALL_AUTO set "UNINSTALL_AUTO=0"
if not defined UNINSTALL_DELETE_DIR set "UNINSTALL_DELETE_DIR=0"
if not defined UNINSTALL_FROM_TEMP set "UNINSTALL_FROM_TEMP=0"
if not defined UNINSTALL_CONFIRMED set "UNINSTALL_CONFIRMED=0"

:: Optionale CLI-Argumente verarbeiten (--auto, --delete-dir, "<install_dir>", <pid>)
set "_ARG_IDX=0"
for %%A in (%*) do (
    if /I "%%~A"=="--auto" (
        set "UNINSTALL_AUTO=1"
    ) else if /I "%%~A"=="--delete-dir" (
        set "UNINSTALL_DELETE_DIR=1"
    ) else (
        set /a _ARG_IDX+=1
        if !_ARG_IDX!==1 (
            if not defined UNINSTALL_DIR set "UNINSTALL_DIR=%%~A"
        ) else if !_ARG_IDX!==2 (
            if not defined UNINSTALL_PID set "UNINSTALL_PID=%%~A"
        )
    )
)

:: Installationsverzeichnis bestimmen
set "SCRIPT_DIR=%~dp0"
if "%SCRIPT_DIR:~-1%"=="\" set "SCRIPT_DIR=%SCRIPT_DIR:~0,-1%"

if not defined UNINSTALL_DIR (
    if exist "%SCRIPT_DIR%\durchsage.py" (
        set "UNINSTALL_DIR=%SCRIPT_DIR%"
    ) else if exist "%SCRIPT_DIR%\config.json" (
        set "UNINSTALL_DIR=%SCRIPT_DIR%"
    ) else (
        set "UNINSTALL_DIR=%USERPROFILE%\alarm_durchsage"
    )
)

:: Abschliessenden Backslash entfernen (ausser bei Laufwerkswurzel wie C:\)
if "%UNINSTALL_DIR:~-1%"=="\" (
    if not "%UNINSTALL_DIR:~-2%"==":\" set "UNINSTALL_DIR=%UNINSTALL_DIR:~0,-1%"
)

set "TEMP_SELF=%TEMP%\alarm_durchsage_uninstall.bat"

:: Interaktive Bestaetigung bei manuellem Start
if not "%UNINSTALL_AUTO%"=="1" if not "%UNINSTALL_CONFIRMED%"=="1" (
    echo =====================================================
    echo  Alarm Durchsage Server - Deinstallation
    echo =====================================================
    echo.
    echo Der laufende Server wird beendet und der
    echo Autostart-Eintrag wird entfernt.
    echo Installationsordner: %UNINSTALL_DIR%
    echo.
    set /p "CONFIRM=Wirklich deinstallieren? (j/N): "
    if /I not "!CONFIRM!"=="j" if /I not "!CONFIRM!"=="y" (
        echo Deinstallation abgebrochen.
        pause
        exit /b 0
    )
    set /p "DEL_CONFIRM=Sollen auch alle Dateien und der Installationsordner (%UNINSTALL_DIR%) restlos geloescht werden? (j/N): "
    if /I "!DEL_CONFIRM!"=="j" set "UNINSTALL_DELETE_DIR=1"
    if /I "!DEL_CONFIRM!"=="y" set "UNINSTALL_DELETE_DIR=1"
    set "UNINSTALL_CONFIRMED=1"
)

:: Falls manuell direkt aus dem Installationsordner gestartet:
:: nach %TEMP% kopieren und von dort starten, damit der Ordner nicht gesperrt bleibt.
if not "%UNINSTALL_AUTO%"=="1" if not "%UNINSTALL_FROM_TEMP%"=="1" (
    if /I not "%~f0"=="%TEMP_SELF%" (
        copy /Y "%~f0" "%TEMP_SELF%" >nul 2>&1
        set "UNINSTALL_FROM_TEMP=1"
        start "" cmd.exe /c ""%TEMP_SELF%""
        exit /b 0
    )
)

:: 1. Kurz warten, damit laufende HTTP-Antworten sauber abgeschlossen werden
ping 127.0.0.1 -n 3 >nul

if not "%UNINSTALL_AUTO%"=="1" (
    echo.
    echo [1/4] Beende laufende Server-Prozesse...
)

:: 2. Laufende Server-Prozesse beenden
if defined UNINSTALL_PID (
    taskkill /F /T /PID %UNINSTALL_PID% >nul 2>&1
)

powershell -NoProfile -ExecutionPolicy Bypass -Command "$dir = $env:UNINSTALL_DIR; if ($dir) { $dirLower = $dir.ToLower(); Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object { ($_.Name -match '^pythonw?\.exe$') -and ( ($_.ExecutablePath -and $_.ExecutablePath.ToLower().StartsWith($dirLower)) -or ($_.CommandLine -and ($_.CommandLine.ToLower().Contains($dirLower) -or $_.CommandLine.ToLower().Contains('durchsage.py'))) ) } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue } }" >nul 2>&1

:: 3. Autostart-Verknuepfungen entfernen
if not "%UNINSTALL_AUTO%"=="1" (
    echo [2/4] Entferne Autostart-Eintraege...
)

if exist "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\AlarmDurchsageServer.lnk" (
    del /f /q "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\AlarmDurchsageServer.lnk" >nul 2>&1
)
if exist "%ProgramData%\Microsoft\Windows\Start Menu\Programs\Startup\AlarmDurchsageServer.lnk" (
    del /f /q "%ProgramData%\Microsoft\Windows\Start Menu\Programs\Startup\AlarmDurchsageServer.lnk" >nul 2>&1
)
if exist "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Alarmdurchsage Server.lnk" (
    del /f /q "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Alarmdurchsage Server.lnk" >nul 2>&1
)
if exist "%ProgramData%\Microsoft\Windows\Start Menu\Programs\Alarmdurchsage Server.lnk" (
    del /f /q "%ProgramData%\Microsoft\Windows\Start Menu\Programs\Alarmdurchsage Server.lnk" >nul 2>&1
)

:: 4. Arbeitsverzeichnis aus dem Installationsordner weglegen
cd /d "%TEMP%" >nul 2>&1

:: 5. Sicherheitspruefung vor dem Loeschen des Installationsordners
set "SAFE_TO_DELETE=0"
if defined UNINSTALL_DIR if exist "%UNINSTALL_DIR%" (
    if /I not "%UNINSTALL_DIR%"=="%USERPROFILE%" (
        if /I not "%UNINSTALL_DIR%"=="%TEMP%" (
            if /I not "%UNINSTALL_DIR%"=="C:\" (
                if /I not "%UNINSTALL_DIR%"=="%SystemDrive%\" (
                    if exist "%UNINSTALL_DIR%\durchsage.py" set "SAFE_TO_DELETE=1"
                    if exist "%UNINSTALL_DIR%\config.json" set "SAFE_TO_DELETE=1"
                    if exist "%UNINSTALL_DIR%\start_alarm_durchsage.bat" set "SAFE_TO_DELETE=1"
                )
            )
        )
    )
)

if not "%UNINSTALL_AUTO%"=="1" (
    echo [3/4] Loesche Installationsverzeichnis...
)

if not "%UNINSTALL_DELETE_DIR%"=="1" goto skip_delete
if not "%SAFE_TO_DELETE%"=="1" goto unsafe_delete

attrib -r -h -s "%UNINSTALL_DIR%\*.*" /s /d >nul 2>&1
set "COUNT=0"

:retry_delete
if not exist "%UNINSTALL_DIR%" goto after_delete
set /a COUNT+=1
rmdir /s /q "%UNINSTALL_DIR%" >nul 2>&1
if exist "%UNINSTALL_DIR%" (
    powershell -NoProfile -ExecutionPolicy Bypass -Command "Remove-Item -LiteralPath $env:UNINSTALL_DIR -Recurse -Force -ErrorAction SilentlyContinue" >nul 2>&1
)
if exist "%UNINSTALL_DIR%" if !COUNT! LSS 15 (
    ping 127.0.0.1 -n 2 >nul
    goto retry_delete
)
goto after_delete

:unsafe_delete
if not "%UNINSTALL_AUTO%"=="1" (
    echo HINWEIS: Verzeichnis "%UNINSTALL_DIR%" wurde aus Sicherheitsgruenden nicht geloescht
    echo          ^(nicht gefunden oder keine Alarmdurchsage-Dateien enthalten^).
)
goto after_delete

:skip_delete
if not "%UNINSTALL_AUTO%"=="1" (
    echo Installationsordner wurde wie gewuenscht behalten: %UNINSTALL_DIR%
)

:after_delete

if not "%UNINSTALL_AUTO%"=="1" (
    echo [4/4] Fertig!
    echo.
    echo =====================================================
    echo  Deinstallation abgeschlossen!
    if "%UNINSTALL_DELETE_DIR%"=="1" (
        if exist "%UNINSTALL_DIR%" (
            echo  Einzelne Dateien konnten evtl. nicht geloescht werden.
            echo  Bitte pruefe manuell: %UNINSTALL_DIR%
        ) else (
            echo  Der Installationsordner wurde vollstaendig entfernt.
        )
    ) else (
        echo  Server und Autostart entfernt. Ordner behalten: %UNINSTALL_DIR%
    )
    echo =====================================================
    echo.
    pause
)

:: 6. Selbstloeschung, falls aus %TEMP% ausgefuehrt
if /I "%~f0"=="%TEMP_SELF%" (
    (goto) 2>nul & del /f /q "%~f0"
)
exit /b 0
