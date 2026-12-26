# 🚒 Feuerwehr Alarmdurchsage Server
<img src="https://repository-images.githubusercontent.com/1300434201/d2036409-19cc-4129-9d8c-eb0a8fe46c80">

## Willkommen beim Alarm Durchsage Server! Dieses Dokument erklärt in ganz einfachen Worten, was dieses System macht, wie es dir und deiner Feuerwehr im Einsatzfall hilft und wie man es bedient.


<img src="https://github.com/user-attachments/assets/63941f2a-043c-4ad1-9797-6b7efd7d1730" />

---

## 👨‍🔧 Instandhaltung & Kontakt

Falls es Probleme, Vorschläge oder Fragen gibt, bitte per E-Mail an mich wenden: **kamerafotos32@gmail.com**. Alternativ können neue Features oder Probleme jederzeit mittels eines Issues auf der GitHub-Seite eröffnet werden.

#### ⚠️ DISCLAIMER
Dieses Projekt ist eine Eigenentwicklung von mir. Es steht in absolut keinem Zusammenhang mit dem KLFV, der Feuerwehr Spittal/Drau oder der Feuerwehreinsatzinfo.
Der Gebrauch dieser Anwendung erfolgt auf eigene Gefahr und es wird keine Haftung für eventuelle Schäden übernommen, die durch die Verwendung dieser Anwendung entstehen könnten. Ebenfalls wird keine Garantie für die Funktionalität oder Zuverlässigkeit dieses Projekts übernommen.

## 🔒 Datenschutz & Sicherheit

Für dieses System bestehen **keinerlei Bedenken bezüglich des Datenschutzes**. 
Die Einsatzdaten werden verschlüsselt von der FeuerwehrEinsatzInfo (FWEI) bezogen. Für die Umwandlung von Text zu Sprache (TTS) kann bei der Ersteinrichtung (sowie jederzeit in den Einstellungen) zwischen zwei Modi gewählt werden:
- **Lokal (`piper-tts`):** Läuft **ausschließlich lokal und offline** auf dem eigenen Gerät. Es werden keine Audiodaten oder Texte in die Cloud gesendet. Die Aussprache ist allerdings bei vielen Wörtern nicht gut und teils schwer verständlich.
- **Extern (`edge-tts` / Microsoft Bing TTS API):** Sehr schnelle Generierung und sehr gute, natürliche Aussprache. Hierbei werden die Durchsagetexte zur Echtzeit-Synthese an Microsoft-Server übertragen (Telefonnummern aus der Einsatz-Zusatzinfo werden zuvor automatisch herausgeschnitten und **nicht** übertragen) – die Nutzung erfolgt **auf eigene Verantwortung** (siehe Datenschutz- & Haftungshinweis im Web-Interface).

### Anonyme Nutzungsstatistiken (optional)

Zur laufenden Verbesserung des Systems und um zu erkennen, welche Versionen, Betriebssysteme und Sprach-Engines im Einsatz sind, sendet das Programm standardmäßig **alle 15 Minuten** eine rein anonyme Statusmeldung an **ff-spittal.at**:
- **Übertragen werden ausschließlich technische Kennzahlen:** eine zufällige anonyme Geräte-ID, Programmversion, Update-Kanal (`release` oder `dev`), Betriebssystem, Installationsart (z. B. Raspberry Pi Docker, Windows), gewählte Sprach-Engine und Stimme, Sprechgeschwindigkeit, Alarmmodus, Lautstärke-Anhebung, Anzahl der Gongs und Wiederholungen, ob Funktionen wie FWEI-Login, Webhook oder Wake on LAN eingerichtet sind, sowie die Laufzeit.
- **Niemals übertragen oder gespeichert werden:** Zugangsdaten, Passwörter, Einsatztexte, Adressen, Namen, Wörterbücher, Gong-Dateien oder Namen, Webhook-URLs, MAC-Adressen oder IP-Adressen.
- **Jederzeit abschaltbar:** In den Einstellungen unter **„Anonyme Nutzungsstatistiken“** kannst du den Versand mit einem Klick deaktivieren.

---

## ℹ️ Worum geht es?

Stell dir vor, der Piepser geht und es gibt einen Einsatz. Anstatt dass die ankommenden Kameraden erst auf einen kleinen Pager oder einen Einsatzmonitor an der Wand schauen müssen, um zu wissen, worum es überhaupt geht, übernimmt dieses System die Informationsweitergabe: **Es spricht zu euch!**

Das Programm läuft als "unsichtbarer" Helfer im Hintergrund und lauscht vollautomatisch auf Alarme der Leitstelle (Leitstellenverbund Kärnten / LAWZ). Wenn ein echter Einsatz für deine Feuerwehr eingeht, passiert sofort Folgendes:

1. **Aufmerksamkeit (Der Gong):** Es ertönt ein lauter Alarm-Gong im Feuerwehrhaus, damit jeder weiß: Jetzt geht's los.
2. **Information (Die Sprachausgabe):** Eine sehr deutliche und natürliche Computerstimme liest sofort alle wichtigen Einsatzdaten vor (z. B. "Brandeinsatz! Hauptstraße 5! Information: Rauchentwicklung im Gebäude!").
3. **Wiederholungen für Nachzügler:** Weil bei einer Alarmierung nicht alle gleichzeitig im Rüsthaus eintreffen, wiederholt das System die komplette Durchsage nach ein paar Minuten automatisch (z.B. nach 1,5 und nach 3 Minuten). So sind auch die Nachzügler sofort informiert, während sie sich in der Umkleide umziehen.

**Der große Vorteil:** Zeitersparnis und sofortige, unüberhörbare Information für alle anwesenden Einsatzkräfte, ohne dass jemand aktiv etwas ablesen muss.

*(Hinweis: Bei selbst angelegten Einsätzen über Kommando-Login erfolgt keine automatische Durchsage).*

---

## 👥 Bedienung: Admin- und User-Ansicht

Das System bietet eine einfache Webseite (Web-Interface) zur Steuerung. Es gibt zwei Ansichten:

### 🔴 Admin-Ansicht
In der passwortgeschützten Admin-Ansicht hast du die volle Kontrolle. Hier konfigurierst du das System, passt Wartezeiten und die Stimme an, verwaltest WLAN-Netzwerke, lädst neue Gongs hoch und machst Systemupdates.

### 🔵 User-Ansicht (Eingeschränkter Modus)
Diese Ansicht ist für den alltäglichen Gebrauch gedacht – ideal für einen Touch-PC direkt neben dem Funk in der Funkfixstation.
Über einen speziellen Direkt-Link gelangt man sofort in diesen Modus, ganz ohne Passwort. Hier kann man lediglich manuell Durchsagen starten z.B. für Übungen und die Historie einsehen. Alle kritischen Einstellungen sind unsichtbar und gesperrt. So kann nichts versehentlich verstellt werden!

---

## 🔌 Voraussetzungen & Hardware

Um das System zuverlässig zu betreiben, wird nur wenig Ausstattung benötigt:

* **Hardware:** Ein kleiner Rechner, am besten ein **Raspberry Pi (Linux)**, ein günstiger **Mini-PC mit Windows** oder ein **Mac (macOS)**. Das System läuft auf allen drei Plattformen problemlos.
* **Audio-Ausgabe (Lautsprecher):** Du bist hier völlig flexibel, wie der Ton im Haus wiedergegeben wird:
  * **Große Hausanlage:** Über ein Adapterkabel (meist AUX auf Cinch) kannst du den Rechner direkt an die große Lautsprecher- oder ELA-Anlage des Feuerwehrhauses anschließen.
  * **PC-Lautsprecher:** Keine große Anlage vorhanden? Schließe einfach normale PC-Lautsprecher an und platziere sie gut hörbar in der Umkleide.
  * **Bluetooth-Lautsprecher:** Die kabellose und modernste Variante! Verbinde deinen Raspberry Pi oder PC einfach per Bluetooth mit einem handelsüblichen Bluetooth-Lautsprecher (z.B. JBL Box, Soundbar). Das erspart lästiges Kabelverlegen und funktioniert hervorragend!
* **Netzwerk:** Das System unterstützt sowohl **LAN (Kabel)** als auch **WLAN (Drahtlos)**. Für maximale Ausfallsicherheit im Feuerwehrhaus wird ein LAN-Kabel empfohlen, WLAN funktioniert aber ebenso einwandfrei und lässt sich direkt über das Web-Interface einrichten.
* **FWEI Zugang:** Um die Einsatzdaten der Leitstelle empfangen zu können, wird ein **Mannschafts- oder Kommando-Login** der FWEI (FeuerwehrEinsatzInfo) benötigt. **ZWINGEND mit Benutzername und Passwort.** Login-Token werden nicht unterstützt.

---

## 🚀 Installation

Es gibt 4 verschiedene Wege, den Alarm Durchsage Server zu installieren, je nachdem, welche Hardware du nutzt:

### 1. Fertiges Image (DietPi OS - 64bit)

Die absolut einfachste Variante für den Raspberry Pi. Befolge einfach diese simplen Schritte, damit es garantiert klappt:

1. **Pi Imager laden:** Lade dir das offizielle Programm [Raspberry Pi Imager](https://www.raspberrypi.com/software/) herunter und installiere es auf deinem Computer.
2. **SD-Karte flashen:** Starte den Pi Imager. Wähle das Betriebssystem aus, wähle deine eingesteckte SD-Karte und klicke auf "Schreiben", um das System auf die Karte zu flashen.
3. **Dateien kopieren:** Wenn der Imager fertig ist, öffnest du die SD-Karte an deinem PC. Lade dir hier aus dem Projekt den Ordner `install_files` herunter und kopiere **beide Dateien** daraus direkt auf das Hauptverzeichnis deiner SD-Karte. **WICHTIG:** Wenn du gefragt wirst, ob Dateien ersetzt werden sollen, musst du das unbedingt mit **Ja (Überschreiben)** bestätigen!
4. **LAN-Kabel anschließen (ZWINGEND):** Stecke die fertige SD-Karte in deinen Raspberry Pi. Bevor du ihm Strom gibst, **musst** du ihn zwingend per LAN-Kabel an dein Netzwerk anschließen. Über WLAN wird diese erste Installation fehlschlagen!
5. **Einschalten & Warten:** Schließe den Strom an. Der Raspberry Pi installiert nun alles komplett vollautomatisch im Hintergrund. Je nach deiner Internetverbindung dauert das ca. **20 bis 30 Minuten**. Bitte lass den Pi in dieser Zeit einfach in Ruhe arbeiten und trenne nicht den Strom.
6. **Fertig:** Danach ist dein System einsatzbereit! Du kannst nun von jedem anderen Gerät über deinen normalen Webbrowser auf das Web-GUI zugreifen. Die Adresse lautet meistens `http://alarmdurchsage.local:8122`.

**🔊 Wichtiger Hinweis zur Audioausgabe:** 
Das System erkennt automatisch alle verfügbaren Audioanschlüsse:
* **Klassisch (AUX/Kopfhörer):** Einfach das AUX-Kabel einstecken.
* **Bluetooth:** Verbinde den Pi über das Betriebssystem mit dem Lautsprecher. Das System erkennt den Bluetooth-Lautsprecher sofort als wählbares Ausgabegerät auf der Webseite!
* **HDMI & USB:** Das Audiosignal kann auch über HDMI oder eine angesteckte USB-Soundkarte ausgegeben werden. Im Einstellungs-Menü der Webseite kannst du das gewünschte Gerät jederzeit auswählen.

### 2. Manuelle Installation auf Linux / Pi (via Docker)

Wenn du bereits ein Linux (z.B. Ubuntu oder Raspberry Pi OS) am Laufen hast, empfehlen wir die Nutzung von **Docker**. Das Programm wird dabei isoliert und sicher ausgeführt.

1. Führe folgenden Befehl im Terminal aus (lädt das Skript herunter und startet es direkt – kein `chmod` nötig):
   ```bash
   curl -fsSL -O https://raw.githubusercontent.com/Jupiter79/alarm_durchsage/main/install_linux.sh && bash install_linux.sh
   ```
   *(Für inkludierte WLAN-Verwaltung: `curl -fsSL -O https://raw.githubusercontent.com/Jupiter79/alarm_durchsage/main/install_linux.sh && bash install_linux.sh --install-networkmanager`)*
2. Das Skript lädt den Code, baut den Container und richtet einen **Autostart** ein. Bei einem Neustart fährt das System ganz von alleine wieder hoch.

### 3. Manuelle Installation auf Windows

Wenn du lieber einen klassischen Windows Mini-PC im Feuerwehrhaus stehen hast:

1. Lade dir die Datei herunter: [👉 install_windows.bat herunterladen](https://github.com/Jupiter79/alarm_durchsage/blob/main/install_windows.bat)  
2. Mache einen Doppelklick auf die Datei `install_windows.bat`.
3. Das Skript erledigt alles: Es installiert Python, alle Hilfsprogramme und erstellt eine Verknüpfung im Windows-Autostart. Das System läuft danach automatisch unsichtbar im Hintergrund.

### 4. Manuelle Installation auf macOS (ungeprüft)

> [!WARNING]
> **Hinweis:** Die macOS-Installation ist **ungeprüft** und wird **nicht offiziell unterstützt**. Die Nutzung erfolgt auf eigene Gefahr.

Für Apple-Rechner (Apple Silicon und Intel Macs):

1. Öffne die App **Terminal** und führe folgenden Befehl aus:
   ```bash
   curl -fsSL -O https://raw.githubusercontent.com/Jupiter79/alarm_durchsage/main/install_macos.sh && bash install_macos.sh
   ```
2. Das Skript erledigt alles automatisch: Es installiert (falls noch nicht vorhanden) Homebrew, Git, Python 3.11 und FFmpeg, lädt die neueste Programmversion herunter und richtet den automatischen Hintergrundstart beim Anmelden ein.
3. Danach ist die Weboberfläche unter **http://localhost:8122** (bzw. unter der IP-Adresse des Macs) erreichbar.

---

## 🔔 Gong- & Statuscode-Ermittlung (Einsatz vs. Folgeeinsatz)

Das System unterscheidet automatisch zwischen einem Erstalarm (**Gong 1: Einsatz**) und einem Folgeeinsatz (**Gong 2: Folgeeinsatz**), damit die Mannschaft sofort am Klang des Gongs erkennt, ob es sich um ein neues Einsatzgeschehen oder einen zusätzlichen Folgeeinsatz handelt.

Da nicht jedes Feuerwehr-Konto bei *feuerwehreinsatz.info* (FWEI) denselben Funktionsumfang für Statusmeldungen hat, unterstützt das System ab Version **v1.3.0** zwei verschiedene Methoden:

1. **Methode 1 (Echtzeit-Status über FWEI):**
   Falls eure Feuerwehr das Statusmeldesystem nutzt, fragt das System den aktuellen Status direkt von der Leitstelle ab:
   * **Status 2 (Einsatzbereit im Rüsthaus):** Es läuft aktuell kein Einsatz ➔ Einstufung als **Neueinsatz (Gong 1)**.
   * **Jeder andere Status (z. B. bereits alarmiert oder ausgerückt):** Die Feuerwehr ist schon im Einsatz ➔ Einstufung als **Folgeeinsatz (Gong 2)**.

2. **Methode 2 (60-Minuten-Zeitfenster als automatische Alternative):**
   Für Feuerwehren, die noch kein Statusmeldesystem nutzen, liefert der FWEI-Server keine Statusdaten zurück. Das System erkennt das automatisch und wechselt in den 60-Minuten-Modus:
   * Der erste eingehende Einsatz gilt als **Neueinsatz (Gong 1)**.
   * Jeder weitere Einsatz innerhalb der nächsten **60 Minuten** gilt als **Folgeeinsatz (Gong 2)**.
   * Liegt der letzte Einsatz länger als 60 Minuten zurück, wird der nächste Alarm wieder als Erstalarm (Gong 1) eingestuft.

> [!NOTE]
> Unabhängig von der Methode: Durchsage, automatische Wiederholungen, Webhook-Aufrufe und Wake-on-LAN werden bei **jedem** Einsatz immer vollständig ausgeführt.

---

## ⚙️ Intelligente Textübersetzung

Die Computerstimme liest genau das vor, was sie bekommt. Da die Leitstelle oft mit Abkürzungen arbeitet (z.B. "T VU" oder "BMA"), besitzt das System ein anpassbares Wörterbuch. 
Du kannst auf der Webseite eintragen, dass "T VU" als "Technischer Einsatz, Verkehrsunfall!" und "verm." als "vermutlich" vorgelesen werden soll. So wird aus einem kryptischen Einsatztext eine saubere, verständliche Durchsage.

---

## 🔗 Webhook & Wake on LAN (Smart Home & Einsatz-Monitore)

Das System kann bei einem eingehenden Alarm externe Geräte ansteuern:

* **Webhook URL:** Sobald ein Alarm eingeht, wird eine von dir festgelegte URL aufgerufen. Damit lässt sich z.B. über ein Smart-Home-System (Home Assistant, Loxone) im Feuerwehrhaus automatisch das Licht einschalten oder das Rolltor öffnen.
* **Wake on LAN (WoL):** Trage die MAC-Adresse (z.B. `AA:BB:CC:DD:EE:FF`) eines Computers ein (z.B. dem Einsatz-Monitor an der Wand). Sobald ein Alarm eintrifft, sendet das System ein Aufweck-Signal ("Magic Packet") an diesen PC, wodurch er automatisch hochfährt. Interessant für den PC in der Funkfixstation oder Einsatzmonitore.

---

## 💻 Bedienung & Zugriff (Das Web-Interface)

Du musst kein Netzwerkingenieur sein, um das System zu bedienen!

1. Öffne auf einem beliebigen Gerät im Feuerwehr-Netzwerk den Internetbrowser.
2. Gib folgende Adresse ein: **http://alarmdurchsage.local:8122** (bzw. den gesetzten Hostname bzw. die IP-Adresse)
3. Das Standard-Passwort für den ersten Login lautet: **`122`**

**Funktionen im Überblick:**
* **Manuelle Durchsagen:** Tippe Texte ein und lass sie vorlesen oder spiele einfach nur einen Gong ab.
* **Test-Einsatz:** Löse einen vollständigen Probealarm aus, um Lautstärke und Verständlichkeit in Ruhe zu testen.
* **Historie:** Verfolge alle vergangenen Einsätze und Durchsagen nach.
* **Einstellungen:** Konfiguriere Wiederholungsintervalle, Lautstärke, Stimme und das Abkürzungs-Wörterbuch bequem über den Browser.

---
## Flowchart Logik
<img src="https://github.com/user-attachments/assets/a5ad57c6-a45e-430b-9c23-02856a5ade36" />

