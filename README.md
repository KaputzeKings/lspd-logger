# 👮‍♂️ LSPD / GOV Log Assistent (v1.7.5)

[![GitHub Release](https://img.shields.io/github/v/release/KaputzeKings/lspd-logger?color=4bd4a3&label=Version%201.7.5)](https://github.com/KaputzeKings/lspd-logger/releases)
[![GrandRP DE1](https://img.shields.io/badge/GrandRP-DE1-blue.svg)](https://gta5grand.com)
[![Platform](https://img.shields.io/badge/Plattform-Windows-0078d7.svg)](https://microsoft.com)

Ein leistungsstarkes, automatisiertes **Logging-, Bodycam-, Auswertungs- und Dienst-Tool** für Beamte des **LSPD** und der **Regierung (GOV)** auf GrandRP (DE1). 

Inklusive **LSPD- & GOV-Modus**, **integriertem GOVomat (`Ende` – Waffenschein-Prüfung, Beamter, Hausratsversicherung & Smart-Paste)**, **1-Klick An/Aus-Schaltern für Makro- & GOVomat-Hotkeys**, **frei verschiebbarem Live-`● REC`-Mini-HUD**, Echtzeit-HUD mit **100 geprüften fehlerfreien Schriftarten**, **Smart `Strg+V` Auto-Queue im Sicheren Lokal-Modus (0 % Bann-Risiko)**, **offiziellem Discord-Webhook-Modus**, automatischem **GOV Schicht-Log System**, **Bodycam-Makros, Bodycam-Anforderungs-Assistent (Video-Skip ±3 Min. & 1-Klick Makro-Upload)** sowie im LSPD-Modus dem blitzschnellen **Dienst-Rechner (F12)** & **Teleprompter (F10)**.

---

## 🚀 Neu in Version 1.7.5

* **🎛️ 1-Klick An/Aus-Schalter für Makro- & GOVomat-Hotkeys:**
  * **Bodycam-Makro-Hotkeys (`ALT+1`–`ALT+4`):** Jetzt jederzeit mit 1 Klick an- oder ausschaltbar — direkt im **F12 Bodycam-Tab (`Makro-Hotkeys: AN/AUS`)**, im **System-Tray → Bodycam-Makros** sowie unter *Einstellungen → Bodycam & Makros*.
  * **GOVomat-Hotkeys (`Ende` & In-Game Tasten):** Ebenfalls jederzeit global per 1-Klick im **System-Tray (`GOVomat-Hotkeys aktiv`)** oder in den Einstellungen an- und ausschaltbar.
* **🎯 Frei verschiebbares Aufnahme-Symbol (`● REC` / `BODYCAM AUS`):**
  * Das Live-Aufnahme-Symbol (standardmäßig oben links) lässt sich jetzt **frei mit der Maus an jede beliebige Stelle auf dem Bildschirm verschieben** (auch auf Zweitmonitore!).
  * Startbar über **F12 → Bodycam-Tab → `REC verschieben`**, über **System-Tray → Bodycam-Makros → `REC-Symbol frei verschieben (Maus)`** oder in den **Einstellungen → Bodycam & Makros**.
  * Im Verschiebe-Modus einfach mit der Maus ziehen und mit **`✓ Fixieren`** (oder Rechtsklick / `ESC`) speichern — danach ist das Symbol sofort wieder 100 % Click-Through im Spiel. Position lässt sich jederzeit auf *Oben Links* zurücksetzen oder das Symbol direkt ausblenden.

---

## 🚀 Neu in Version 1.7.4

* **🏛️ GOVomat 1:1 unverändert im LSPD / GOV Log Assistent integriert:**
  * Der komplette **GOVomat** läuft jetzt direkt mit in einer einzigen App — kein separates Starten mehr nötig!
  * **100 % unverändertes Original-Design & Verhalten:**
    * **Waffenschein – Bürger:** Name, ID & Datum → interaktive 7-Fragen-Prüfung (4 Pflicht, 2 Mittel, 1 K.O.) im In-Game-Modus über `[7]` / `[8]` / `[9]`, `[Enter]` (Richtig), `[X]` (Falsch), `[0]` (Andere Frage).
    * **Waffenschein – Beamter:** Name, ID & Organisations-Auswahl (ohne Prüfungsfragen).
    * **Hausratsversicherung:** Name, ID, Datum & Hausnummer mit Live-Vorschau.
    * **Smart-Paste (`Strg+V`):** Kopiert automatisch erst den **Forum-Titel**, wechselt nach `Strg+V` auf die **Nachricht** und ergänzt `:ja`/`:nein` + `Tab` automatisch.
  * **Bedienung:** Jederzeit über die Taste **`Ende`** ein-/ausblenden (Hotkey in den GOVomat-Einstellungen anpassbar) oder direkt über das **System-Tray-Menü** (*GOVomat öffnen / ausblenden* & *GOVomat Einstellungen & Vorlagen*).
  * Eigener Datenordner `govomat_data/` für deine GOVomat-Vorlagen, Prüfungsfragen & Verlauf (sauber getrennt von `config.json`).

---

## 🚀 Neu in Version 1.7.3

* **⚡ Grandkasten (`F12`) Sofort-Start – 1:1 Original-Design, massiv schneller:**
  * **100 % unverändertes 1:1 Original-Design** und alle vertrauten Funktionen exakt wie gewohnt — nur extrem optimiert unter der Haube!
  * **Stilles Hintergrund-Prewarming:** Alle 104 Straftat-Karten, Stylesheets und Layouts werden direkt nach dem App-Start unsichtbar im Hintergrund vorgewärmt — selbst das **allererste** Öffnen von `F12` ruckelt nicht mehr!
  * **Sofortiges Ein- & Ausblenden ohne DWM-Lag:** Keine schwere `190 ms`-Slide/Transparenz-Animation mehr, die auf schwächeren PCs während GTA V ruckelt — `F12` popt verzögerungsfrei auf und zu.
  * **Kein UI-Blockieren durch Medal-/OBS-Scans:** Alle Prozess-, Log- und Video-Ordner-Prüfungen laufen jetzt komplett asynchron im Hintergrund-Thread mit Cache statt den UI-Thread zu blockieren.
  * **Lazy-Galerie & PNG-Thumbnail-Cache:** Beim Öffnen von `F12` wird die Bodycam-Galerie nicht mehr jedes Mal blind neu aufgebaut oder alle PNGs neu von der Festplatte eingelesen — plus kein unnötiger 104-Karten-Grid-Neuaufbau bei unveränderter Fenstergröße.

---

## 🚀 Neu in Version 1.7.2

* **⚡ Ultra-einfacher Sicherer Lokal-Modus (Smart `Strg+V` Auto-Queue – 0 % Bann-Risiko, keine Server-Rechte nötig):**
  * **`[1] START` & Aktivitäten `[3]`–`[7]`:** Legt automatisch dein **Foto** in die Zwischenablage → du drückst in Discord **1× `Strg+V`** (Foto wird angehängt) → nach 0,3 Sekunden wechselt die Zwischenablage **vollautomatisch** auf den fertigen Text (`START / Datum / Dienstbeginn` oder Aktivitätsname) → einfach **nochmal `Strg+V` + `Enter`**!
  * **`[2] ENDE` (3-Schritt-Auto-Queue):** `1× Strg+V` = **ENDE-Foto** → `2× Strg+V` = **`ENDE`** (+ Enter) → `3× Strg+V` = fertig aktualisierter **`START`-Text** mit `Dienstende`, ausgerechneter `Gesamtzeit` und allen `Aktivitäten` zum schnellen Bearbeiten deines ersten Posts!
  * Inklusive kompakter schwebender **GOV Lokal-Paste-Leiste** mit Schrittanzeige (`Schritt 1/2 · Strg+V`) und 1-Klick-Buttons für jeden Schritt.

---

## 🚀 Neu in Version 1.7.1

* **🛡️ Offizieller Discord-Webhook-Modus für GOV (Empfohlen – 100 % bannfrei):**
  * Trage unter *Einstellungen → Dienst & Discord* deine offizielle Discord-Webhook-URL (`https://discord.com/api/webhooks/...`) plus optional die Thread-ID ein: `START`, Aktivitäten `[3]`–`[7]`, das automatische Bearbeiten der `START`-Nachricht bei `ENDE` sowie `[9]` Löschen laufen komplett über die offizielle Discord-Webhook-API — ganz ohne persönlichen Account-Token!
* **📋 Optionaler Sicherer Lokal-Modus (0 % Bann-Risiko ohne Server-Rechte):**
  * Trackt deine GOV-Schicht komplett offline und kopiert bei `[1] START`, `[3]`–`[7]` und `[2] ENDE` sofort den fertigen Text (inkl. ausgerechneter Gesamtzeit & Aktivitäten) in die Zwischenablage.
* **🔍 Ehrliche Verbindungstest- & HUD-Fehlerdiagnose:**
  * Der Verbindungstest prüft jetzt wirklich den HTTP-Zugriff auf den Ziel-Thread (meldet z. B. sofort `HTTP 403: Kein Zugriff (Code 50001)` inkl. erkanntem Discord-Benutzernamen statt fälschlich „Verbindung erfolgreich“).
  * Direkte Steuerung für aktive GOV-Schichten in den Einstellungen (*Schicht-Text kopieren* / *Schicht zurücksetzen*) + Schutz gegen Doppel-Speichern & schnelles Mehrfach-Senden.

---

## 🚀 Neu in Version 1.7.0

* **🏛️ Neuer GOV-Modus (umschaltbar unter *Einstellungen → Dienst & Discord*):**
  * **Eigener separater GOV-Discord:** Eigene Felder für deinen neuen GOV-Discord (Thread-/Channel-Link, optional GOV Forum-ID & GOV Name/Badge) — deine LSPD-Einstellungen bleiben getrennt erhalten.
  * **GOV Schicht-Log System (eigener Post pro Aktivität + automatische START-Bearbeitung):**
    * **`[1] START`:** Postet deinen Start-Screenshot mit automatisch ausgefülltem Schicht-Template (`Datum`, `Dienstbeginn`, `Dienstende: -`, `Gesamtzeit: -`, `Aktivitäten: -`).
    * **`[3]`–`[7]` Aktivitäten (jeweils als eigener Post mit Foto):** Standardmäßig `Schleuse`, `Event`, `Schutzanfragen`, `Personenschutz`, `Bankenschutz` — alle 5 frei umbenennbar unter *Einstellungen → Log-Beschriftung & Stil*.
    * **`[2] ENDE`:** Bearbeitet **automatisch** deine erste `START`-Nachricht im Discord (trägt `Dienstende`, ausgerechnete `Gesamtzeit` wie `5 Std` / `2 Std 30 Min` sowie alle gemachten `Aktivitäten` ein) **und** sendet zusätzlich deinen `ENDE`-Screenshot als eigenen Post!
    * **`[9]` / `[ENTF]`:** Löscht den letzten Discord-Post und synchronisiert dabei auch die laufende GOV-Aktivitätsliste.
  * **Volle Feature-Parität ohne Strafenkatalog & Rechte:** Bodycam-Makros (`ALT+1`–`ALT+4`), Bodycam-Galerie (`F12` / `ALT+G`), Live-`● REC`-HUD, Bodycam-Anforderungen, Autostart, Themes & 100 Schriftarten funktionieren im GOV-Modus genauso — **Bußgeld/TOW-Katalog** und **Teleprompter/Rechte (`F10`)** sind im GOV-Modus sauber ausgeblendet.
* **🔤 100 geprüfte, fehlerfreie Schriftarten:**
  * Über **80 gebündelte moderne Google Fonts** (Roboto, Montserrat, Poppins, Outfit, Space Grotesk, Plus Jakarta Sans, DM Sans, Manrope, Geist, JetBrains Mono, Chakra Petch, Rajdhani u. v. m.) + saubere Windows-Vektorfonts.
  * Jede einzelne Schriftart wird zur Laufzeit automatisch auf **Vektor-Skalierbarkeit, deutsche Umlaute (`äöüÄÖÜß§`) und saubere UI-Höhe/Breite** geprüft — garantiert keine verbuggten, abgeschnittenen oder Symbol-Schriften!
  * Inklusive **Live-Schriftart-Vorschau** direkt in den Einstellungen.

---

## 🚀 Neu in Version 1.6.1

* **Kein falsches „MEDAL REC“ mehr bei „Clipt jetzt: GTA V“ (15m Clip-Buffer):**
  * Medals normaler Clip-Buffer (`Clipt jetzt: GTA V`) wird jetzt sauber als **`BEREIT (Standby)`** behandelt — das HUD zeigt ehrlich **`● BODYCAM AUS · ALT+1`** statt fälschlich `MEDAL REC`, solange keine echte **Lange Aufzeichnung** läuft.
* **Sofort-Erkennung (< 0,05 Sek.) für Medal „Lange Aufzeichnung“ (z. B. Taste `END`):**
  * Trage unter *Einstellungen → Bodycam & Makros* deine Aufnahme-Taste (z. B. **`END`** für Medal *Lange Aufzeichnung* oder `F9` für OBS) ein:
    * Drückst du **`END`** direkt selbst, erkennt LSPD Logger das passiv in **Millisekunden** und schaltet sofort auf **`● MEDAL REC 00:00:01 · Makros: ALT+1`** (beim zweiten Drücken sofort wieder aus).
    * **Doppel-Toggle-Schutz:** Hast du `END` schon manuell gedrückt und schickst danach mit **`ALT + 1`** deine Dienstbeginn-Makros ab, drückt die App `END` **nicht** versehentlich ein zweites Mal!

---

## 🚀 Neu in Version 1.6.0

* **Auto-Stopp bei Spielende (kein 22-Stunden-Geister-Timer mehr!):**
  * Sobald du **GrandRP / GTA V schließt**, beendet der LSPD Log Assistent deine laufende Bodycam-Schicht nach **8 Sekunden** vollautomatisch und setzt den REC-Timer sauber zurück.
  * Zusätzlich bereinigt die App beim Start automatisch liegengebliebene Sessions vom Vortag, sodass niemals eine falsche „22 Stunden“-Aufnahme angezeigt wird.
* **Blitzschnelle Medal-/OBS-Erkennung (≤ 1 Sekunde Reaktionszeit):**
  * Prüft `recorder-management.log` und `discord-rpc.log` jetzt jede Sekunde direkt (<1 ms ohne langsames Ordner-Walken) — sobald du in Medal die Aufnahme startest oder stoppst, reagiert das Live-HUD innerhalb von **1 Sekunde**!

---

## 🚀 Neu in Version 1.5.9

* **Kein falsches „Medal nimmt auf“ mehr (Clip-Buffer vs. echte Vollaufnahme):**
  * Unterscheidet jetzt exakt zwischen Medals passivem **Clip-Buffer / Instant Replay** (`Clipping ...` → zeigt neutral *BEREIT* statt fälschlich `REC`!) und einer **echten aktiven Vollaufnahme** (aktiv wachsende Video-Datei oder explizites `Recording`).
* **Nur aktiv, wenn GrandRP / GTA V wirklich läuft (Standard AN):**
  * Ist GrandRP (`GTA5.exe`, `ragemp_v.exe`, `FiveM.exe` etc.) **nicht gestartet**, bleibt das REC-Overlay komplett unsichtbar auf dem Desktop und die Bodycam-Makros (`ALT + 1` bis `ALT + 4`) werden ignoriert. Sobald GrandRP startet, erscheint das HUD automatisch.
* **Automatisch zusammen mit GrandRP starten (2 komfortable Wege):**
  * **Windows-Autostart im Standby** (Einstellungen & System-Tray): Startet unsichtbar mit Windows (ohne Admin-Rechte), bleibt auf dem Desktop komplett ausgeblendet und aktiviert sich automatisch, sobald du GrandRP startest.
  * **1-Klick „GrandRP + LSPD Desktop-Starter“** (*Einstellungen → Bodycam & Makros*): Erstellt eine fertige Desktop-Verknüpfung, die GrandRP / RAGEMP und den LSPD Log Assistent zusammen mit einem Doppelklick startet.

---

## 🚀 Neu in Version 1.5.8

* **Sofortige Aufnahme-Erkennung im Live-Mini-HUD (auch vor `ALT + 1`!):**
  * Das Mini-HUD prüft den echten Medal-/OBS-Status jetzt immer alle **2 Sekunden** — auch wenn `ALT + 1` noch nicht gedrückt wurde!
  * Sobald Medal (*Screen Recording*, *GTA V*, *RAGEMP*, *FiveM*) oder OBS aktiv aufnimmt, zeigt das Mini-HUD sofort grün **`● MEDAL REC · Makros: ALT+1`** statt fälschlich `BODYCAM AUS`.
* **Kein Fehlalarm mehr bei GrandRP / RAGEMP / FiveM:**
  * Sobald `GTA5.exe` / `ragemp_v.exe` / `FiveM.exe` läuft und Medal aktiv im `capturing`-Modus ist, wird die Aufnahme zuverlässig als aktiv erkannt (auch bei abweichenden Fensternamen im Medal-RPC).
* **Auto-Sync beim Loggen (keine nervige Falsch-Warnung):**
  * Nimmst du bereits aktiv auf und loggst im Discord-Log-HUD, synchronisiert die App die Schicht-Timeline automatisch im Hintergrund mit, statt fälschlich *„Bodycam noch INAKTIV“* zu melden.
* **AltGr-Fix für deutsche Tastaturen:**
  * Sowohl **Links-Alt** als auch **Rechts-Alt (`AltGr`)** funktionieren jetzt zuverlässig für `ALT + 1` bis `ALT + 4`.

---

## 🚀 Neu in Version 1.5.7

* **Präzise Medal-Spielerkennung (keine Fehl-Anzeige mehr bei falschem Fenster!):**
  * Gleicht Medal `recorder-management.log` jetzt zusätzlich live mit `discord-rpc.log` ab.
  * Wenn Medal im Hintergrund versehentlich ein anderes Programm aufnimmt (z. B. *DaVinci Resolve* oder ein anderes Spiel) statt **GTA V / FiveM / RAGEMP / Screen**, zeigt das HUD **nicht** mehr fälschlich `● REC` an, sondern warnt sofort gelb (**`● NICHT GTA! · Medal: ...`**).
* **Schnelle 2-Sekunden Live-Aktualisierung:**
  * Sowohl das **`● REC`-Mini-HUD** als auch der **Bodycam-Tab** aktualisieren den echten Aufnahmestatus jetzt sofort bei Statuswechseln (`force_probe`) sowie laufend **alle 2 Sekunden** statt alle 10 Sekunden — keine hängengebliebene `REC`-Anzeige mehr!

---

## 🚀 Neu in Version 1.5.6

* **Echte aktive Aufnahme-Erkennung (3-Stufen-Status statt nur „Programm offen“):**
  * **Medal:** Liest live `%APPDATA%\Medal\.logs\recorder-management.log` (`active -> capturing` vs. `capturing -> ready`) sowie `Medal\Temp\RecordingBuffer`!
  * **OBS Studio:** Liest live das aktuelle OBS-Log (`==== Recording Start ====` vs. `==== Recording Stop ====`) + aktive Video-Dateien!
  * **ShadowPlay / ReLive / Sonstige:** Prüft aktiv wachsende & zum Schreiben gesperrte Video-Dateien im Aufnahme-Ordner!
  * **Klare 3-Stufen-Anzeige & Warnung:**
    * 🟢 **`● Medal NIMMT AUF`** — echte Aufnahme läuft aktiv!
    * 🟡 **`● Medal BEREIT (nimmt nicht auf)`** — Programm offen, aber Aufnahme läuft **nicht**! Warnt bei Dienstbeginn (`ALT + 1`) sofort per Signalton & Toast!
    * 🔴 **`● Medal AUS!`** — Programm gar nicht gestartet!
* **Live-Abbruch-Warnung im `● REC`-Mini-HUD:**
  * Bricht Medal/OBS mitten im Dienst ab oder wird versehentlich gestoppt, springt das Live-Mini-HUD innerhalb von Sekunden automatisch auf gelb (**`● REC STOP! · Aufnahme prüfen!`**).
* **Sekundengenaue Medal-Startzeit aus dem Dateinamen:**
  * Liest die eingebettete Startzeit direkt aus Medal-Aufnahmen (`MedalTV...20261209153012.mp4`), damit der `±3 Min.`-Zeitcode auch bei mehrstündigen Full-Session-Videos exakt stimmt.

---

## 🚀 Neu in Version 1.5.5

* **Automatischer Aufnahmeprogramm-Check (Medal / OBS / ShadowPlay / ReLive):**
  * Prüft bei **Dienstbeginn (`ALT + 1`)** sowie live im Bodycam-Tab über die Windows-Prozessliste, ob dein Aufnahmeprogramm (`Medal.exe`, `obs64.exe`, `NVIDIA Overlay.exe` oder eigener Prozess) wirklich läuft — und warnt sofort per Signalton & Toast, falls du es vergessen hast.
* **Bodycam-Anforderungs-Assistent (Automatisch + Manuell):**
  * **Discord-Überwachung:** Überwacht optional deinen Discord Anforderungs-Channel (Text-Channel *oder* Forum-Channel) auf deine `@Mention`, Reisepassnummer/Badge oder deinen Namen, liest Datum & Uhrzeit automatisch aus und benachrichtigt dich sofort per No-AltTab-Toast.
  * **Exakter Zeitcode (±3 Min.):** Findet über dein persistentes **Schicht-Archiv** (exakte Aufnahme-Startzeit) und deinen Video-Ordner sofort die richtige Aufnahme und berechnet **Skip-Start (`-3 Min.`)**, **Exakte Uhrzeit** und **Clip-Ende (`+3 Min.`)**.
  * **Bodycam skippen & verlustfrei schneiden:** Öffnet das passende Video direkt an `Zeitcode - 3 Min.` (VLC / MPV) oder schneidet mit einem Klick via **FFmpeg** verlustfrei (`-c copy`) einen fertigen **±3-Minuten-Clip (`.mp4`)** aus deiner langen Dienst-Aufnahme.
  * **1-Klick Makro-Screenshots in Discord senden:** Wählt vollautomatisch die passenden Makro-Nachweise genau dieser Schicht aus (**Dienstbeginn** + **Abspeicherung / Situation gesichert / Dienstende** + ggf. **Uniformwechsel**) und lädt sie inklusive Zeitcode-Antworttext mit einem Klick direkt in den Discord-Anforderungs-Thread hoch!

---

## 🚀 Neu in Version 1.5.4

* **Dezentes Live `● REC` Mini-HUD im Spiel (100% No-AltTab & Click-Through):**
  * Zeigt dir mit `WS_EX_NOACTIVATE` & `WS_EX_TRANSPARENT` jederzeit dezent an, ob deine Bodycam aktiv ist, wie lange deine Dienst-Aufnahme läuft (`● REC 01:24:10`) und wie viele Situationen/Logs bereits markiert wurden — ohne Fokusverlust, ohne Audio-Unterbrechung und ohne Maus-Blockade.
  * Position (`Oben Links`, `Oben Rechts`, `Oben Mitte`, `Unten Links`, `Unten Rechts`) und Anzeige-Modus (*Immer dezent*, *Nur bei aktiver Bodycam*, *Aus*) frei wählbar.
* **Bodycam-Vergessen-Schutz:**
  * Loggst du im Dienst einen Einsatz über das Log-HUD, während die Bodycam noch auf **INAKTIV** steht, blitzt das Mini-HUD kurz gelb auf und erinnert dich per dezentem Toast (`Bodycam noch INAKTIV! Start mit ALT+1`).
* **Perfekt für 1 durchgehende Dienst-Aufnahme (OBS / ShadowPlay / Medal):**
  * **Automatischer Aufnahme-Start & -Stopp:** Hinterlege unter *Einstellungen → Bodycam & Makros* optional deine Aufnahme-Taste (z. B. `F9` / `ALT+F9`). Bei **Dienstbeginn (`ALT+1`)** startet deine Aufnahme automatisch vor den Makros — bei **Dienstende (`ALT+3`)** stoppt sie automatisch *nach* den Abschluss-Makros & dem Screenshot (damit alles vollständig im Video ist).
  * **Exakte Video-Zeitstempel (`Video 01:14:22`):** Jeder Bodycam-Screenshot und jeder abgeschickte Discord-Log (Inhaftierung, Shoprob, Event, FZ-Raid etc.) bekommt vollautomatisch den genauen Zeitstempel seit Dienstbeginn — nie wieder durch 3 Stunden Video spulen!
  * **1-Klick Schicht-Timeline kopieren:** In der Bodycam-Galerie und im System-Tray kopierst du mit einem Klick alle Video-Zeitstempel deiner gesamten Schicht als saubere Kapitel-Übersicht.

---

## 🚀 Neu in Version 1.5.3

* **1-Knopfdruck Bodycam-Makros (nach offiziellem LSPD Bodycam-Leitfaden):**
  * Sendet alle vorschriftsmäßigen `/me`- und `/do`-Makros vollautomatisch in den Ingame-Chat (inkl. voller deutscher Umlaute-Unterstützung `ä/ö/ü/ß` & automatischer Modifier-Freigabe):
    * 🟢 **`ALT + 1` – Aktivierung bei Dienstbeginn:** Bodycam aktivieren & rote Kontrollleuchte prüfen (`/me` + `/do`).
    * 💾 **`ALT + 2` – Nach einer Situation (Bodycam speichern):** Aufnahmen auf LSPD-Server sichern, Aufnahme läuft weiter (`/me` + `/do`).
    * 🔴 **`ALT + 3` – Beim Dienstende:** Aufnahmen sichern & Bodycam deaktivieren (`/me` + `/do`).
    * 👕 **`ALT + 4` – Nach einem Uniformwechsel:** Ordnungsgemäße Funktion der Bodycam prüfen (`/me`).
* **Automatischer Pflichtnachweis-Screenshot bei jedem Makro:**
  * Direkt nachdem die Makros im Ingame-Chat gesendet wurden, erstellt die App vollautomatisch einen sauberen Nachweis-Screenshot (ohne Overlay-Störung) und speichert ihn getrennt in `bodycam_screenshots/` (löst das Discord-Log-HUD nicht fälschlich aus).
  * **Medal-/Clip-Tasten kompatibel:** Alle Hotkeys sind unter *Einstellungen → Bodycam & Makros* per Klick-Recorder frei belegbar und blockieren keine Tasten — du kannst *„Nach Situation (Bodycam speichern)“* direkt auf deine Clip-Taste legen, damit Clip, Chat-Makros & Screenshot gleichzeitig laufen.
* **Integrierte Bodycam-Galerie mit Bezeichnungen (`F12` Tab 4 · `ALT + G` · System-Tray):**
  * Zeigt alle gespeicherten Bodycam-Screenshots mit farbigen Kategorie-Badges (`Dienstbeginn`, `Situation gesichert`, `Dienstende`, `Uniformwechsel`), exaktem Zeitstempel und Live-Status (`● BODYCAM AKTIV` / `● BODYCAM INAKTIV`).
  * Kategorie-Filter mit Live-Zähler, Echtzeit-Suche, eigene Notizen/Bezeichnungen pro Screenshot, **Vollbild-Lightbox** (`←`/`→`), **1-Klick Kopieren ins Clipboard** (für Discord/Beschwerden), Explorer-Shortcut und Löschen.
  * Inklusive kompakter **24/7-Shop Bodycam-Info** (Selbstzahler & erlaubte Westen: Männlich `1, 2, 4, 6` | Weiblich `1, 2`).
* **No-AltTab Ingame-Toast:**
  * Dezente Bestätigungsmeldung am oberen Bildschirmrand (`WS_EX_NOACTIVATE` & `WS_EX_TRANSPARENT`) nach gespeichertem Screenshot — ohne Fokus- oder Audioverlust im Spiel.

---

## 🚀 Neu in Version 1.5.2

* **Kein Raustabben bei Screenshots (FiveM Game Focus & Audio Preservation):**
  * **Native Windows Non-Activate Flags (`WS_EX_NOACTIVATE` & `SWP_NOACTIVATE`):** Beim Erstellen eines Screenshots blendet sich das Ingame-HUD geschmeidig ein, ohne FiveM jemals den Fensterfokus zu entziehen. Der Ingame-Sound von GTA V / FiveM läuft zu 100% unterbrechungsfrei weiter!
* **Vollständiges Klick-Durchgangsverhalten (Click-Through / Mouse Passthrough):**
  * Durch das native `WS_EX_TRANSPARENT`-Flag und `WA_TransparentForMouseEvents` werden Mausbewegungen und Klicks direkt an FiveM durchgereicht. Beamte können mitten in Verfolgungsjagden oder Schusswechseln Screenshots machen, ohne dass der Mauscursor am HUD hängenbleibt oder das Zielen beeinträchtigt wird.
* **100% Reine Tastatur-Bedienung:**
  * Das Log-HUD wird komfortabel und fehlerfrei über die Zifferntasten `[1]`–`[7]` gesteuert (sowie `[8]`/`[Z]` für Zusammenfassung, `[9]`/`[ENTF]` für Löschen und `[ESC]` zum Schließen).
  * Der Teleprompter (`[F10]`) läuft mit Autoplay flüssig im Hintergrund mit und lässt sich jederzeit per `[F10]` oder `[ESC]` schließen.
* **Grandkasten Bußgeldrechner (F12) unverändert voll interaktiv:**
  * Wie gewünscht bleibt der F12 Bußgeld- & TOW-Rechner vollständig fokussierbar und mit Maus bedienbar (Tatbestände anklicken, Aktenvermerk kopieren, Suchleiste bedienen).

---

## 🚀 Neu in Version 1.5.1

* **Universelle Logbuch- & Token-Erkennung (Multi-User Kompatibilität):**
  * **Intelligente Thread-Zuordnung:** Findet Logbücher jetzt immer zuverlässig – egal ob die Badge mit `#` (z.B. `#12345`), ohne `#`, mit Ingame-Name eingegeben wurde oder das Feld leer gelassen wurde (Zuordnung über verifizierte Discord `owner_id`).
  * **Direkte Discord Thread-Link Unterstützung:** Beamte können jetzt einfach in Discord per Rechtsklick auf ihr Logbuch *„Link kopieren“* auswählen und den vollständigen Link in den Einstellungen einfügen – die App extrahiert die ID automatisch.
  * **Multi-Source Token Reader:** Liest Discord-Tokens aus Discord Desktop, Canary, PTB sowie Browsern (Chrome, Opera GX, Brave, Edge) mit shared read (verhindert Dateisperren bei geöffnetem Discord).
  * **Neuer Diagnose-Button in den Einstellungen:** Unter *Dienst & Discord* prüft der Button *„🔍 Discord & Logbuch-Verbindung testen“* sofort live den Account und das gefundene Logbuch mit verständlichen Handlungsempfehlungen.

---

## 🚀 Neu in Version 1.5.0

* **Intelligenter Zähler-Schutz (Verhindert fehlerhafte Altzahlen):**
  * Verhindert zuverlässig, dass weitergeleitete oder alte Nachrichten aus der Vorwoche (z.B. alte Texte mit `17. Inhaftierung`) die Zählung einer neuen Woche verfälschen.
  * Zählt strikt die **tatsächlichen Logs im aktuellen Wochen-Logbuch** (bei 2 vorhandenen Inhaftierungen wird die nächste zutreffend als `3. Inhaftierung` gezählt, statt fälschlicherweise als `18.`).
* **Manuelle Zähler-Steuerung in den Einstellungen:**
  * Unter *Log-Beschriftung & Stil* gibt es nun neben jeder Kategorie das Feld **Nächste Nr.**.
  * Beamte können den Zähler auf `Auto` belassen oder jederzeit eine eigene Start-/Folgenummer eintragen (z.B. `1`).
* **1:1 Synchronisation:**
  * Vollkommener Gleichklang zwischen HUD-Statistik (z.B. `Inh: 2/7`) und den Button-Ziffern (`[1] 3. Inhaftierung`).

---

## 🚀 Neu in Version 1.4.9

* **Automatisches Logbuch mit höchster Kalenderwoche (KW):**
  * Erkennt im Discord-Forum automatisch das **aktuelle Logbuch mit der höchsten KW-Nummer** (z.B. `KW 46` statt `KW 45`).
  * **Perfekt für den wöchentlichen Samstag-Reset:** Sobald jeden Samstag ein neues Logbuch (z.B. KW 46, KW 47) erstellt wird, wechselt der Log-Assistent vollautomatisch in den neuen Thread – ganz ohne manuelle Konfiguration!
  * **Live KW-Badge im HUD:** Der Ingame-Header zeigt jetzt direkt an, in welche Woche geloggt wird (z.B. `#317108 KW 46`).
  * Berücksichtigt Archivierungsstatus und Discord-Snowflakes für maximale Ausfallsicherheit.

---

## 🚀 Neu in Version 1.4.8

* **Flüssige Fenster-Animationen (Smooth Window Transitions):**
  * **[F12] Grandkasten Dienst-Rechner:** Sanftes Einblenden mit feinem Micro-Slide-Up beim Öffnen, flüssiges Ausblenden mit Slide-Down beim Schließen (F12, ESC oder [✕]-Button).
  * **Ingame-HUD (Echtzeit-Overlay):** Geschmeidiges Auftauchen beim Eintreffen neuer Screenshots und elegantes Wegblenden nach Auswahl eines Buttons oder Druck auf [ESC].
  * **[F10] Teleprompter (Rechte & Miranda):** Butterweicher Übergang beim Aufrufen und Schließen des Floating-Prompters.
  * **Einstellungen (Setup):** Fließende Öffnungs- und Schließanimation bei "Einstellungen speichern" oder "Abbrechen".
* **DWM Hardware-Beschleunigung (60–144Hz):**
  * Berechnet via Windows Desktop Window Manager mit `OutCubic` / `InCubic` Kurven – butterweich ohne Mikroruckler oder FPS-Verlust in FiveM.
* **Re-Entrance Schutz:**
  * Zuverlässiges Verhindern von Darstellungsfehlern bei schnellem Mehrfachdrücken von [F12] oder [ESC].

---

## 🚀 Neu in Version 1.4.7

* **Systemfehler (+ Vermerk) integriert (1:1 Grandkasten):**
  * Neuer Schalter im F12 Dienst-Rechner: **Systemfehler (+ Vermerk)**.
  * Hängt vorschriftsmäßig `+ Systemfehler` an den MDT-Aktenvermerk an (z.B. `05.11 21:53 - ... + Systemfehler` oder `05.11 21:53 - StGB §4.1 + Systemfehler`).
  * Ermöglicht Beamten die saubere Dokumentation von unvorhergesehenen Spiel-, Fahrzeug- oder Anti-Cheat-Fehlern.
* **1:1 Grandkasten Switch-Toggles:**
  * Moderne Pill-Switches mit dynamischen Farbakzenten (Orange für Wiederholungstäter, Lila für §35 Reue, Blau für Systemfehler).
* **Reset-Unterstützung:**
  * Ein Klick auf *Alles Zurücksetzen* setzt auch den Systemfehler-Schalter wieder zurück.

---

## 🚀 Neu in Version 1.4.6

* **Grandkasten Dienst-Rechner gefixt:**
  * Zuverlässiges Laden aller 104 Straftatbestände auch in PyInstaller onedir/internal Umgebungen.
  * Kein leeres Fenster mehr: Alle Paragraphen (StVO, StGB, WaffG, BtMG, BDG etc.) werden sauber im 3-Spalten-Raster gerendert.
* **1:1 Ember Inter-Typografie:**
  * Originale `InterVariable.ttf` Schriftart für gestochen scharfe Lesbarkeit mit nativer Kantenglättung (`PreferAntialias`).
  * Saubere Schriftgewichte (700 für Paragraphen & Zahlen, 600 für Badges/Kategorien, 500 für Namen).
* **Farbige Status-Punkte (Ember Design System):**
  * **Ingame-HUD:** Echte, antialiased Farb-Icons an allen 7 Action-Buttons (Mint `#4bd4a3` für Inhaftierung, Crimson `#ef4444` für Global, Blau `#5ea2ef` für Local, Lila `#a87ffb` für Event, Amber `#f7bd2e` für Shoprob, Cyan `#2dd4bf` für FZ-Raid, Pink `#ec5ba3` für Streifenpartner).
  * **Dienst-Rechner:** Farbige Status-Punkte auf jedem Kategorie-Pill (`Alle`, `StVO`, `StGB Integrität`, `StGB Wirtschaft`, `StGB Beamte`, `WaffG`, `BtMG`, `Sperrzonen`, `BDG`) und auf jeder einzelnen Delikt-Karte.
* **Aktenvermerk & Terminal-Bereich überarbeitet:**
  * Samtiges Dark-Card Design (`#101012`) ohne grelle Rahmenlinien.
  * Dezente Velvet-Buttons für Kopieren (Mint) und Zurücksetzen (Subtiles Rot).

---

## 🌟 Kernfunktionen

### 1. ⚖️ Dienst-Rechner & Aktenvermerk ([F12])
Mit einem Tastendruck auf **[F12]** öffnet sich der Rechner direkt über dem Spiel.

* **Multi-Auflösung & Flexible Größen (25% bis 100%):**
  * **25% (Mini):** Ultrakompakte 1-Spalten-Ansicht – ideal für kleine Monitore, Laptops oder Nebenbeiblick.
  * **50% (Halb):** 2-Spalten-Ansicht – halbe Bildschirmbreite für entspanntes Multitasking.
  * **75% / 82% / 88% / 95% / 100%:** Volle 3-Spalten-Kartenansicht.
  * **Live-Größenwähler im Header:** Ohne Neustart direkt im F12-Fenster zwischen 25%, 50%, 75%, 82%, 88%, 95% und 100% wechseln.
  * **Anpassung an jede Bildschirmauflösung:** Automatische Ausrichtung für 4K, 1440p, 1080p, 720p/Laptops und Ultrawide (21:9) ohne Taskleisten-Clipping.
* **Bußgeld- & Strafenkatalog nach Grandkasten (GrandRP DE1):**
  * Über **100 offizielle Straftaten** in 9 Kategorien (`StVO`, `StGB Integrität`, `StGB Wirtschaft`, `StGB Beamte`, `WaffG`, `BtMG`, `Sperrzonen`, `BDG`, `StPO`).
  * **Echtzeit-Suchleiste:** Suche blitzschnell nach Paragraphen oder Stichwörtern (z.B. *Mord*, *Flucht*, *Drogen*, *§4*, *101*).
  * **Höchststrafe-Regel (1:1 Grandkasten):** Weder Bußgelder noch Wanteds addieren sich willkürlich auf – es zählt immer nur das schwerste Delikt für Gesamtstrafe und Fahndungslevel.
  * **Graue Wanteds (`voluntaryWanteds`):** Beamten-Ermessensspielraum per Knopfdruck auswählbar inkl. exakter automatischer Bußgelderhöhung.
  * **Reue & Kooperation (StGB §35):** Reduziert Wanteds automatisch um 2 (min. 1) und vermerkt das Delikt im Aktenvermerk.
  * **Systemwanteds:** Bereits vorhandene Fahndungssterne können eingegeben und in Gesamt-Wanteds & Akte einberechnet werden.
  * **Originales 1:1 Aktenvermerk-Format:** Erzeugt den vorschriftsmäßigen Text mit ` + ` Trennzeichen:
    * `04.11 16:01 - StGB §4.1`
    * `04.11 16:01 - StGB §5 + StGB §3.3`
    * `04.11 16:02 - StGB §5 + StGB §35`
    * `04.11 16:02 - StGB §5 + 2 Systemwanteds`
    * `04.11 16:05 - StVO §10 Art. 16 @LSPD Alex Springfield`
  * **Lizenz-Entzug:** Prominente rote Warn-Badges bei Delikten, die den Entzug von Führerschein oder Waffenschein verlangen.
  * **1-Klick-Kopieren:** Klick auf den Aktenvermerk oder den Button kopiert den Text sofort ins Clipboard fürs MDT.

* **TOW Rechner (StVO §25 Abschlepp- & Blitzerrechner):**
  * Zonen: *Verkehrsberuhigt (50 km/h)*, *Innerorts (150 km/h)*, *Außerorts (200 km/h)*, *Freeway (300 km/h)*, *Highway (350 km/h)*.
  * Exakte 4 Stufen für Geschwindigkeitsüberschreitungen (10-40 km/h: $5.000, 41-60 km/h: $10.000, 61-100 km/h: $15.000, ab 101 km/h: $20.000).
  * Checkbox für **Wiederholungstäter (StVO §25 lit. 2)** mit Verdopplung des Bußgeldes.
  * Generiert sofort die fertige Akte mit Kennzeichen und Ort: `04.11 16:05 - StVO §8 @Market - ABC-123`.

---

### 2. 📜 Teleprompter, Rechtebelehrung & Anwalts-Timer ([F10])
* **Exakte Miranda-Rechte:**
  1. *Sie haben das Recht zu schweigen, alles was Sie sagen kann und wird gegen Sie verwendet werden.*
  2. *Ab 2 Wanteds haben Sie das Recht auf einen staatlich anerkannten Anwalt, den Sie selbst benennen müssen.*
  3. *Wenn kein Anwalt verfügbar ist, wird Ihnen ein Pflichtverteidiger gestellt.*
  4. *Die Judikative übernimmt der Exekutivbeamte.*
  5. *Wenn ein Anwalt hinzugezogen wird, kann es länger als 25 Minuten dauern.*
  6. *Haben Sie ihre Rechte verstanden?*
* **Automatischer Auto-Play:** Startet beim Öffnen mit **[F10]** direkt.
* **Auto-Close:** Schließt sich nach dem ersten Durchlauf automatisch selbst.
* **Einstellbarer Takt (3 bis 10 Sekunden):**
  * Im F12-Rechner (Tab 3) oder im F10 Mini-HUD kann die Durchlaufzeit flexibel von **3s bis 10s** eingestellt werden.
* **Integrierter 5-Minuten Anwalts-Timer:** Fristüberwachung mit akustischem Signal und 1-Klick Vermerkerstellung.

---

### 3. 🔊 Sound-Einstellungen (Piepton Ein / Aus)
* Der Signalton (Piep-Sound) bei Uploads, Aktionen und Timer-Ablauf kann flexibel **ein- und ausgeschaltet** werden:
  * In den **Einstellungen (⚙️ HUD & Aussehen)**.
  * Direkt im **System-Tray Menü** mit einem Klick auf `🔊 Signalton (Piep-Sound)`.

---

### 4. 🎨 Vollständig anpassbares Design & Themes
* **Live-Themes:**
  * 🌐 *Grandkasten Cyberpunk* (Original Grandkasten DE1 Navy / Blue)
  * ⚫ *Schwarz-Grau-Weiß (Monochrome)*
  * 🟣 *Schwarz-Lila (Standard)*
  * 🔵 *LSPD Cyber Blue*
  * 🔴 *Tactical Stealth Red*
  * 🟢 *Emerald Special Forces*
* **Windows Light Mode Bugfix:** Keine weißen Balken oder Anzeigefehler mehr bei hellem Windows-Design.

---

## ⌨️ Tastenbelegung im Überblick

| Taste | Funktion |
| :--- | :--- |
| **`F12`** | Bußgeld-, Wanteds-, TOW-Rechner & Bodycam-Galerie öffnen / schließen |
| **`F10`** | Teleprompter & Rechtebelehrung (Automatischer Auto-Play & Auto-Close) |
| **`ALT + 1`** | 🟢 Bodycam-Makros **Dienstbeginn** senden + Auto-Screenshot *(frei belegbar)* |
| **`ALT + 2`** | 💾 Bodycam-Makros **Nach Situation (Speichern)** senden + Auto-Screenshot *(frei belegbar)* |
| **`ALT + 3`** | 🔴 Bodycam-Makros **Dienstende** senden + Auto-Screenshot *(frei belegbar)* |
| **`ALT + 4`** | 👕 Bodycam-Makro **Uniformwechsel** senden + Auto-Screenshot *(frei belegbar)* |
| **`ALT + G`** | 🖼️ **Bodycam-Galerie** direkt öffnen / schließen *(frei belegbar)* |
| **`1` bis `7`** | Screenshot-Kategorie auswählen (wenn HUD aktiv ist) |
| **`Z`** | Tages-Zwischenstand manuell an Discord senden |
| **`ESC`** | Rechner, Teleprompter oder Screenshot-Overlay schließen |

---

## 👥 Mitwirkende & Credits
- **Entwickelt für:** LSPD Beamte auf GrandRP DE1
- **Credits & Stimmen:** Justin Liebermann, Alex Springfield, Stefan Grand
- **Datenbasis Strafenkatalog:** Nach offizieller Vorlage von [Grandkasten](https://grandkasten.com/)
- **Repository & Updates:** [KaputzeKings/lspd-logger](https://github.com/KaputzeKings/lspd-logger)
