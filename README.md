# 🚒 Feuerwehr Alarmdurchsage Server
<img src="https://repository-images.githubusercontent.com/1300434201/d2036409-19cc-4129-9d8c-eb0a8fe46c80">

**Willkommen beim Alarmdurchsage Server!** Dieses Dokument erklärt in einfachen Worten, was dieses System macht, wie es dir und deiner Feuerwehr im Einsatzfall hilft und wie man es installiert und bedient.

<img src="https://github.com/user-attachments/assets/63941f2a-043c-4ad1-9797-6b7efd7d1730" />

---

## ℹ️ Worum geht es?

Stell dir vor, der Piepser geht und es gibt einen Einsatz. Anstatt dass die ankommenden Kameraden erst auf einen kleinen Pager oder einen Einsatzmonitor an der Wand schauen müssen, um zu wissen, worum es überhaupt geht, übernimmt dieses System die Informationsweitergabe: **Es spricht zu euch!**

Das Programm läuft als „unsichtbarer“ Helfer im Hintergrund und lauscht vollautomatisch auf Alarme der Leitstelle (Leitstellenverbund Kärnten / LAWZ). Wenn ein echter Einsatz für deine Feuerwehr eingeht, passiert sofort Folgendes:

1. **Aufmerksamkeit (Der Gong):** Es ertönt ein lauter Alarm-Gong im Feuerwehrhaus, damit jeder weiß: Jetzt geht's los.
2. **Information (Die Sprachausgabe):** Eine sehr deutliche und natürliche Computerstimme liest sofort alle wichtigen Einsatzdaten vor (z. B. *„Brandeinsatz! Hauptstraße 5! Information: Rauchentwicklung im Gebäude!“*).
3. **Wiederholungen für Nachzügler:** Weil bei einer Alarmierung nicht alle gleichzeitig im Rüsthaus eintreffen, wiederholt das System die komplette Durchsage nach ein paar Minuten automatisch (z. B. nach 1,5 und nach 3 Minuten). So sind auch die Nachzügler sofort informiert, während sie sich in der Umkleide umziehen.

**Der große Vorteil:** Zeitersparnis und sofortige, unüberhörbare Information für alle anwesenden Einsatzkräfte, ohne dass jemand aktiv etwas ablesen muss.

*(Hinweis: Bei selbst angelegten Einsätzen über Kommando-Login erfolgt keine automatische Durchsage.)*

---

## 👥 Bedienung: Admin- und User-Ansicht

Das System bietet eine einfache Webseite (Web-Interface) zur Steuerung. Es gibt zwei Ansichten:

### 🔴 Admin-Ansicht
In der passwortgeschützten Admin-Ansicht hast du die volle Kontrolle. Hier konfigurierst du das System, passt Wartezeiten und die Stimme an, verwaltest WLAN-Netzwerke, pflegst eigene Gongs und führst Systemupdates durch.

### 🔵 User-Ansicht (Eingeschränkter Modus)
Diese Ansicht ist für den alltäglichen Gebrauch gedacht – ideal für einen Touch-PC direkt neben dem Funk in der Funkfixstation.
Über einen speziellen Direkt-Link gelangt man sofort in diesen Modus, ganz ohne Passwort. Hier kann man manuelle Durchsagen starten (z. B. für Übungen), laufende Durchsagen und Wiederholungen per **Durchsage HALT** sofort stoppen, den **Alarmmodus** umstellen (z. B. auf *Stumm* oder *Nur Gong*), verfügbare **Gongs vorhören** und die **Historie** einsehen. Alle kritischen Einstellungen sind unsichtbar und gesperrt – so kann nichts versehentlich verstellt werden!

---

## 🔌 Voraussetzungen & Hardware

Um das System zuverlässig zu betreiben, wird nur wenig Ausstattung benötigt:

* **Hardware:** Ein kleiner Rechner, am besten ein **Raspberry Pi (Linux)** oder ein günstiger **Mini-PC mit Windows**. Das System läuft auf beiden Plattformen problemlos.
* **Audio-Ausgabe (Lautsprecher):** Du bist hier völlig flexibel, wie der Ton im Haus wiedergegeben wird:
  * **Große Hausanlage:** Über ein Adapterkabel (meist AUX auf Cinch) kannst du den Rechner direkt an die große Lautsprecher- oder ELA-Anlage des Feuerwehrhauses anschließen.
  * **Fernseher / Monitor über HDMI:** Das Audiosignal kann problemlos direkt über die Lautsprecher eines per HDMI angeschlossenen Fernsehers (z. B. Einsatzmonitor) abgespielt werden.
  * **PC-Lautsprecher oder USB-Soundkarte:** Keine große Anlage vorhanden? Schließe einfach normale PC-Lautsprecher (über Klinke oder USB) an und platziere sie gut hörbar in der Umkleide.
  * **Bluetooth-Lautsprecher:** Die kabellose und modernste Variante! Verbinde deinen Raspberry Pi oder PC einfach per Bluetooth mit einem handelsüblichen Bluetooth-Lautsprecher (z. B. JBL Box, Soundbar). Das erspart lästiges Kabelverlegen und funktioniert hervorragend!
* **Netzwerk:** Das System unterstützt sowohl **LAN (Kabel)** als auch **WLAN (Drahtlos)**. Für maximale Ausfallsicherheit im Feuerwehrhaus wird ein LAN-Kabel empfohlen, WLAN funktioniert aber ebenso einwandfrei und lässt sich auf dem Raspberry Pi direkt über das Web-Interface einrichten.
* **FWEI-Zugang:** Um die Einsatzdaten der Leitstelle empfangen zu können, wird ein **Mannschafts- oder Kommando-Login** für **feuerwehr.einsatz.or.at** (FWEI) benötigt – **zwingend mit Benutzername und Passwort** (Login-Token werden nicht unterstützt).

---

## 🚀 Installation

Es gibt 3 verschiedene Wege, den Alarmdurchsage Server zu installieren, je nachdem, welche Hardware du nutzt:

### 1. Fertiges Image (DietPi OS – 64-bit)

Die absolut einfachste Variante für den Raspberry Pi. Befolge einfach diese Schritte, damit es garantiert klappt:

1. **Pi Imager & DietPi laden:** Lade dir den offiziellen [Raspberry Pi Imager](https://www.raspberrypi.com/software/) sowie das passende **DietPi 64-bit Image** für deinen Raspberry Pi von [dietpi.com](https://dietpi.com/#download) herunter.
2. **SD-Karte flashen:** Starte den Pi Imager, wähle unter Betriebssystem **„Eigenes Image verwenden“** und wähle die heruntergeladene DietPi-Datei aus. Wähle danach deine eingesteckte SD-Karte und klicke auf „Schreiben“.
3. **Dateien kopieren:** Wenn der Imager fertig ist, öffnest du die SD-Karte an deinem PC. Lade dir hier aus dem Projekt die beiden Dateien **`dietpi.txt`** und **`Automation_Custom_Script.sh`** aus dem Ordner `install_files` herunter und kopiere **beide Dateien** direkt in das Hauptverzeichnis deiner SD-Karte. **WICHTIG:** Wenn du gefragt wirst, ob Dateien ersetzt werden sollen, musst du das unbedingt mit **Ja (Überschreiben)** bestätigen!
4. **LAN-Kabel anschließen (ZWINGEND):** Stecke die fertige SD-Karte in deinen Raspberry Pi. Bevor du ihm Strom gibst, **musst** du ihn zwingend per LAN-Kabel an dein Netzwerk anschließen. Über WLAN wird diese erste Installation fehlschlagen!
5. **Einschalten & Warten:** Schließe den Strom an. Der Raspberry Pi installiert nun alles komplett vollautomatisch im Hintergrund. Je nach deiner Internetverbindung dauert das ca. **20 bis 30 Minuten**. Bitte lass den Pi in dieser Zeit einfach in Ruhe arbeiten und trenne nicht den Strom.
6. **Fertig:** Danach ist dein System einsatzbereit! Du kannst nun von jedem anderen Gerät über deinen normalen Webbrowser auf die Weboberfläche zugreifen. Die Adresse lautet meistens `http://alarmdurchsage.local:8122`.

**🔊 Wichtiger Hinweis zur Audioausgabe:**
Das System erkennt automatisch alle verfügbaren Audioanschlüsse:
* **Klassisch (AUX/Kopfhörer):** Einfach das AUX-Kabel einstecken.
* **Bluetooth:** Verbinde den Pi über das Betriebssystem mit dem Lautsprecher. Das System erkennt den Bluetooth-Lautsprecher sofort als wählbares Ausgabegerät auf der Webseite!
* **HDMI & USB:** Das Audiosignal kann auch über HDMI (z. B. problemlos direkt über die Lautsprecher eines angeschlossenen Fernsehers) oder eine angesteckte USB-Soundkarte ausgegeben werden. Im Einstellungs-Menü der Webseite kannst du das gewünschte Gerät jederzeit auswählen.

### 2. Manuelle Installation auf Linux / Pi (via Docker)

Wenn du bereits ein Linux (z. B. Ubuntu oder Raspberry Pi OS) am Laufen hast, empfehlen wir die Nutzung von **Docker**. Das Programm wird dabei isoliert und sicher ausgeführt.

1. Führe folgenden Befehl im Terminal aus (lädt das Skript herunter und startet es direkt – kein `chmod` nötig):
   ```bash
   curl -fsSL -O https://raw.githubusercontent.com/Jupiter79/alarm_durchsage/main/install_linux.sh && bash install_linux.sh
   ```
   *(Für inkludierte WLAN-Verwaltung: `curl -fsSL -O https://raw.githubusercontent.com/Jupiter79/alarm_durchsage/main/install_linux.sh && bash install_linux.sh --install-networkmanager`)*
2. Das Skript lädt den Code, baut den Container und richtet einen **Autostart** ein. Bei einem Neustart fährt das System ganz von alleine wieder hoch.

### 3. Manuelle Installation auf Windows

Wenn du lieber einen klassischen Windows Mini-PC im Feuerwehrhaus stehen hast:

1. Öffne die Datei auf GitHub und lade sie herunter (rechts oben auf das Download-Symbol klicken): [👉 install_windows.bat herunterladen](https://github.com/Jupiter79/alarm_durchsage/blob/main/install_windows.bat)
2. Mache einen Doppelklick auf die heruntergeladene Datei `install_windows.bat`.
3. Das Skript erledigt alles: Es installiert Python sowie alle Hilfsprogramme und erstellt Verknüpfungen im Windows-Autostart und Startmenü. Das System läuft danach automatisch unsichtbar im Hintergrund (erkennbar am Symbol rechts unten in der Taskleiste).

---

## 🔔 Gong- & Statuscode-Ermittlung (Einsatz vs. Folgeeinsatz)

Das System unterscheidet automatisch zwischen einem Erstalarm (**Gong 1: Einsatz**) und einem Folgeeinsatz (**Gong 2: Folgeeinsatz**), damit die Mannschaft sofort am Klang des Gongs erkennt, ob es sich um ein neues Einsatzgeschehen oder einen zusätzlichen Folgeeinsatz handelt.

Da nicht jedes Feuerwehr-Konto bei **feuerwehr.einsatz.or.at** (FWEI) denselben Funktionsumfang für Statusmeldungen hat, unterstützt das System zwei verschiedene Methoden:

1. **Methode 1 (Echtzeit-Status über FWEI):**
   Falls eure Feuerwehr das Statusmeldesystem nutzt, fragt das System den aktuellen Status direkt von der Leitstelle ab:
   * **Status 2 (Einsatzbereit im Rüsthaus):** Es läuft aktuell kein Einsatz ➔ Einstufung als **Alarmierter Einsatz (Gong 1)**.
   * **Jeder andere Status (z. B. Einsatz übernommen oder am Einsatzort):** Die Feuerwehr ist schon im Einsatz ➔ Einstufung als **Folgeeinsatz (Gong 2)**.

2. **Methode 2 (60-Minuten-Zeitfenster als automatische Alternative):**
   Für Feuerwehren, die noch kein Statusmeldesystem nutzen, liefert der FWEI-Server keine Statusdaten zurück. Das System erkennt das automatisch und wechselt in den 60-Minuten-Modus:
   * Der erste eingehende Einsatz gilt als **alarmierter Einsatz (Gong 1)**.
   * Jeder weitere Einsatz innerhalb der nächsten **60 Minuten** gilt als **Folgeeinsatz (Gong 2)**.
   * Liegt der letzte Einsatz länger als 60 Minuten zurück, wird der nächste Alarm wieder als Erstalarm (Gong 1) eingestuft.

> [!NOTE]
> Unabhängig von der Methode: Durchsage, automatische Wiederholungen, Webhook-Aufrufe und Wake on LAN werden bei **jedem alarmierten** Einsatz immer vollständig ausgeführt.

---

## ⚙️ Intelligente Textübersetzung

Die Computerstimme liest genau das vor, was sie bekommt. Da die Leitstelle oft mit Abkürzungen arbeitet (z. B. „T VU“ oder „BMA“), besitzt das System ein anpassbares Wörterbuch.
Du kannst auf der Webseite eintragen, dass „T VU“ als „Verkehrsunfall“ und „verm.“ als „vermutlich“ vorgelesen werden soll. So wird aus einem kryptischen Einsatztext eine saubere, verständliche Durchsage.

---

## 🔗 Webhook, API-Status & Wake on LAN (Smart Home & Einsatz-Monitore)

Das System kann bei einem eingehenden Alarm externe Geräte ansteuern und Statusinformationen bereitstellen:

* **Webhook URL:** Sobald ein Alarm eingeht, wird eine von dir festgelegte URL aufgerufen. Damit lassen sich z. B. über ein Smart-Home-System (Home Assistant, Loxone) im Feuerwehrhaus – oder auch bei Kameraden zu Hause – automatisch Aktionen auslösen, etwa das Licht einschalten oder das Rolltor bzw. Garagentor öffnen.
* **API-Status-Link:** Über eine einfache Status-Adresse (direkt in den Einstellungen kopierbar) können Smart-Home-Systeme oder Einsatzmonitore jederzeit abfragen, ob gerade ein Einsatz aktiv ist.
* **Wake on LAN (WoL):** Trage die MAC-Adresse (z. B. `AA:BB:CC:DD:EE:FF`) eines Computers ein (z. B. dem Einsatz-Monitor an der Wand). Sobald ein Alarm eintrifft, sendet das System ein Aufweck-Signal („Magic Packet“) an diesen PC, wodurch er automatisch hochfährt. Ideal für den PC in der Funkfixstation oder Einsatzmonitore.

---

## 💻 Bedienung & Zugriff (Das Web-Interface)

Du musst kein Netzwerkingenieur sein, um das System zu bedienen!

1. Öffne auf einem beliebigen Gerät im Feuerwehr-Netzwerk den Internetbrowser.
2. Gib die passende Adresse ein:
   * **Auf dem Raspberry Pi (im Netzwerk):** `http://alarmdurchsage.local:8122` (oder die IP-Adresse des Pi mit `:8122`)
   * **Direkt am Windows- oder Linux-PC:** `http://localhost:8122` (von anderen Geräten im Netzwerk über `http://<IP-Adresse>:8122`)
3. Das Standard-Passwort für den ersten Login lautet: **`122`** (beim ersten Login wirst du aufgefordert, ein eigenes Passwort festzulegen und deinen gewünschten Sprachmodus zu wählen).

**Funktionen im Überblick:**
* **Manuelle Durchsagen:** Tippe Texte ein und lass sie vorlesen oder löse eine manuelle Alarmdurchsage mit frei wählbarem Gong aus.
* **Durchsage HALT & Alarmmodus:** Mit einem Klick auf **Durchsage HALT** werden alle laufenden Gongs, Sprachausgaben und geplanten Wiederholungen sofort gestoppt. Daneben lässt sich der Alarmmodus jederzeit auf *Alles*, *Nur Gong*, *Nur Durchsage* oder *Stumm* umschalten.
* **Eigene Gongs verwalten:** Lade eigene MP3-Gongs hoch, benenne sie um, wähle die Kategorie (*Durchsage* mit einfachem Textfeld oder *Einsatz / Alarm* mit allen Einsatzfeldern) und sortiere sie einfach per Ziehen. Die beiden Standard-Gongs *Einsatz* und *Folgeeinsatz* bleiben dabei fest geschützt (ihre Audiodatei kann aber bei Bedarf ersetzt oder zurückgesetzt werden).
* **Test-Einsatz:** Löse einen vollständigen Probealarm aus, um Lautstärke und Verständlichkeit in Ruhe zu testen.
* **Historie:** Verfolge alle vergangenen Einsätze und Durchsagen nach.
* **Einstellungen:** Konfiguriere Wiederholungsintervalle, Lautstärke, Ausgabegerät, Stimme und das Abkürzungs-Wörterbuch bequem über den Browser.
* **Updates & Deinstallation im Browser:** Neue Versionen werden automatisch erkannt und lassen sich mit einem Klick samt Live-Fortschrittsanzeige installieren – alle eigenen Einstellungen, Protokolle und Gongs bleiben dabei vollständig erhalten. Bei Bedarf kann das System auch direkt über die Einstellungen sauber deinstalliert werden.

---

## 🔒 Datenschutz & Sicherheit

Die Einsatzdaten werden verschlüsselt von der FeuerwehrEinsatzInfo (`feuerwehr.einsatz.or.at`) bezogen. Für die Umwandlung von Text zu Sprache (TTS) kann bei der Ersteinrichtung (sowie jederzeit in den Einstellungen) zwischen zwei Modi gewählt werden:
- **Lokal (`piper-tts`):** Läuft **ausschließlich lokal und offline** auf dem eigenen Gerät. Es werden keine Audiodaten oder Texte in die Cloud gesendet. Die Aussprache ist allerdings bei vielen Wörtern nicht gut und teils schwer verständlich.
- **Extern (`edge-tts` / Microsoft Bing TTS API):** Sehr schnelle Generierung und sehr gute, natürliche Aussprache. Hierbei werden die Durchsagetexte zur Echtzeit-Synthese an Microsoft-Server übertragen (Telefonnummern aus den Einsatzdetails werden zuvor automatisch herausgeschnitten und **nicht** übertragen) – die Nutzung erfolgt **auf eigene Verantwortung** (siehe Datenschutz- & Haftungshinweis im Web-Interface).

### Anonyme Nutzungsstatistiken (optional)

Zur laufenden Verbesserung des Systems und um zu erkennen, welche Versionen, Betriebssysteme und Sprach-Engines im Einsatz sind, sendet das Programm standardmäßig **alle 15 Minuten** eine rein anonyme Statusmeldung an **ff-spittal.at**:
- **Übertragen werden ausschließlich technische Kennzahlen:** eine zufällige anonyme Geräte-ID, Programmversion, Betriebssystem, Installationsart (z. B. Raspberry Pi Docker, Windows), gewählte Sprach-Engine und Stimme, Sprechgeschwindigkeit, Alarmmodus, Lautstärke-Anhebung, Anzahl der Gongs und Wiederholungen, ob Funktionen wie FWEI-Login, Webhook oder Wake on LAN eingerichtet sind, sowie die Laufzeit.
- **Niemals übertragen oder gespeichert werden:** Zugangsdaten, Passwörter, Einsatztexte, Adressen, Namen, Wörterbücher, Gong-Dateien oder Namen, Webhook-URLs, MAC-Adressen oder IP-Adressen.
- **Jederzeit abschaltbar:** In den Einstellungen unter **„Anonyme Nutzungsstatistiken“** kannst du den Versand mit einem Klick deaktivieren.

---

## 👨‍🔧 Instandhaltung & Kontakt

Falls es Probleme, Vorschläge oder Fragen gibt, bitte per E-Mail an mich wenden: **kamerafotos32@gmail.com**. Alternativ können neue Features oder Probleme jederzeit als Issue auf der GitHub-Seite gemeldet werden.

#### ⚠️ DISCLAIMER
Dieses Projekt ist eine Eigenentwicklung von mir. Es steht in absolut keinem Zusammenhang mit dem KLFV, der Feuerwehr Spittal/Drau oder der FeuerwehrEinsatzInfo.
Der Gebrauch dieser Anwendung erfolgt auf eigene Gefahr und es wird keine Haftung für eventuelle Schäden übernommen, die durch die Verwendung dieser Anwendung entstehen könnten. Ebenfalls wird keine Garantie für die Funktionalität oder Zuverlässigkeit dieses Projekts übernommen.

---

## Flowchart Logik
<img src="https://github.com/user-attachments/assets/a5ad57c6-a45e-430b-9c23-02856a5ade36" />
