<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="custom_components/simple_cover_plan/brand/dark_logo@2x.png">
    <img src="custom_components/simple_cover_plan/brand/logo@2x.png" alt="SimpleCoverPlan" width="480">
  </picture>
</p>

# SimpleCoverPlan

**Rollläden in Home Assistant mit Plänen steuern. / Control covers in Home Assistant with plans.**

[Deutsch](#deutsch) · [English](#english)

---

## Deutsch

SimpleCoverPlan ist aus einer kleinen Idee entstanden: Die Rollladensteuerung soll übersichtlich an einem Ort
liegen, statt über viele einzelne Automationen verteilt zu sein. Dabei beschränkt sie sich auf das
Wesentliche. Sie hat nicht den Anspruch, jede Funktion abzudecken, sondern will eine solide Basis sein.

### Motto: Simple
Funktionen dürfen dazukommen, aber die Bedienung darf nicht komplizierter werden. Alles besteht aus vier Bausteinen:

| Baustein | Aufgabe |
|---|---|
| **Rollladen** | Cover-Entity mit Ausrichtung und Fenstermaßen |
| **Gruppe** | Fasst Rollläden zusammen, mit Fahrreihenfolge und Abstand |
| **Plan** | Was wann passiert |
| **Zuweisung** | Plan an Haus, Gruppe oder Rollladen, mit Priorität |

### Einordnung: andere Lösungen
Für die Rollladensteuerung gibt es gute Projekte. Sie setzen andere Schwerpunkte:

| Projekt | Schwerpunkt | Einrichtung | Passt, wenn du … |
|---|---|---|---|
| **SimpleCoverPlan** | Wenige Bausteine, klare Rangfolge | Eigenes Panel; Pläne an Haus, Gruppe oder Rollladen | eine Regel einmal festlegen und nachvollziehen willst, warum ein Rollladen so steht |
| [Shutter Pilot](https://github.com/fschubi/shutter_pilot) | Großer Funktionsumfang, auch Markisen und Dachfenster | Eigenes Panel; Steuerung je Bereich | viele Sonderfunktionen und Sprachen brauchst |
| [Adaptive Cover Pro](https://github.com/jrhubott/adaptive-cover-pro) | Position nach Sonnenstand und Fenstergeometrie, Klimamodus | Integration; Dashboard-Karte als eigenes Projekt | Lamellen hast oder die Beschattung genau berechnen willst |
| [Cover Control Automation](https://community.home-assistant.io/t/cover-control-automation-cca-a-comprehensive-and-highly-configurable-roller-blind-blueprint/680539) | Sehr fein einstellbare Automation, auch mit Kalender und Lüften | Blueprint: Automation je Rollladen mit Text-Helfer | lieber mit HA-Automationen und Traces arbeitest |

**Was SimpleCoverPlan anders macht**
- Zeitplan, Sonnenschutz, Sonder- und Schutzplan sind getrennte Pläne. Jeder wird für sich dem Haus, einer
  Gruppe oder einem Rollladen zugewiesen, die Priorität entscheidet.
- Der Status nennt zu jedem Rollladen den gewinnenden Plan, den Grund und den nächsten Schritt.
- Cover ohne Positionsrückmeldung werden über die Laufzeit gesteuert.

**Wofür andere besser passen:** Lamellen, Markisen mit eigener Logik, weitere Sprachen als Deutsch und
Englisch, ältere HA-Versionen als 2026.11. SimpleCoverPlan ist außerdem noch jung (Version 0.9).

*Stand Januar 2027, nach den Angaben der Projektseiten. Korrekturen gern als Issue.*

### Beispiele
Alle Bilder zeigen Beispieldaten.

**Status: was gilt gerade und warum**

![Status mit Gruppen Erdgeschoss und Obergeschoss](docs/images/status_de.png)

**Sonne und Vorschau**

![Sonnenkarte und Tagesbalken für heute und morgen](docs/images/sun_de.png)

**Prioritäten: Schutzpläne fürs Haus, Zeitplan und Sonnenschutz je Gruppe**

![Prioritäten mit Rauchalarm und Sturm](docs/images/priorities_de.png)

**Pläne: Sonnenschutz und Rauchalarm**

![Plan Sonnenschutz und Schutzplan Rauchalarm](docs/images/plans_de.png)

**Rollladen mit Türkontakt**

![Einstellungen der Terrassentür](docs/images/covers_de.png)

**Gruppen mit Fahrreihenfolge**

![Gruppe Erdgeschoss](docs/images/groups_de.png)

### Funktionen
- **Zeitplan** je Tagestyp: Uhrzeit oder Sonnenereignis mit Versatz, optional Zufall. „Bis: Keine Aktion“
  lässt den Rollladen zu, bis er von Hand geöffnet wird.
- **Zeitsteuerung** für Cover ohne Positionsrückmeldung und **Dachfenster** mit Neigung.
- **Gestaffeltes Öffnen:** erst eine Zwischenhöhe, später ganz auf.
- **Sonnenschutz:** berechnet aus Sonnenstand und Fenster oder feste Position, mit Saison,
  Sensor-Bedingungen und Mindestposition.
- **Sonderplan** für einen Zeitraum (z. B. Advent) und **Schutzplan** (Frost, Sturm, Alarm) mit
  Position, Sperre oder Begrenzung.
- **Tagestypen:** Werktag, Wochenende, Feiertag, Ferien, Abwesend, Sondertag. Schulferien optional.
- **Manuelle Bedienung** wird erkannt und pausiert die Automatik für diesen Rollladen.
- **Pause** endet erst, wenn im Zeitplan der nächste Start kommt. Das Ende eines Zeitfensters bewegt nichts.
  Schalter *Pause* fürs Haus und je Gruppe, auch per Sprache.
- **Testmodus:** eine Stunde lang ohne Pause, zum Prüfen von Fahrten und Türkontakten.
- **Tür-/Fensterkontakt** je Rollladen als Aussperrschutz, stärker als jeder Plan.
- **Sensorausfall:** je Schutzplan wählbar, immer mit Reparatureintrag in HA.
- **Sonnenkarte** (Sonnenlauf und Fensterrichtungen) und **Tagesbalken** für heute und morgen.
- **Manuell fahren** aus dem Panel, je Rollladen oder Gruppe, mit Stopp. Bei aktivem Schutzplan gesperrt.
- **Eigenes Panel** (Deutsch/Englisch) mit Status: warum ein Rollladen so steht, was als Nächstes kommt
  und was passiert ist.

### Voraussetzungen
- Home Assistant 2026.11.0 oder neuer (automatisierte Tests mit 2026.2.3, Start und Panel mit 2026.12.3 geprüft)
- Cover-Entities mit **Position**, oder mit Öffnen, Schließen und Stop (dann Zeitsteuerung). Positionen wie in HA: 0 % zu, 100 % offen.

### Installation

**1. Über den Marketplace-Katalog** – *geplant, noch nicht verfügbar*

SimpleCoverPlan soll später direkt unter *Einstellungen → Marketplace* zu finden sein.

**2. Als eigenes Repository im Marketplace**

Braucht den Marketplace (ab Home Assistant 2026.11 eingebaut, früher HACS) mit verbundenem GitHub-Konto.

1. *Einstellungen → Marketplace* öffnen, im Menü ⋮ *Benutzerdefinierte Repositories* wählen.
2. Repository `https://github.com/SpaceRichard/ha-simple-cover-plan`, Typ *Integration*.
3. **SimpleCoverPlan** herunterladen und Home Assistant neu starten.

**3. Manuell**

1. Repository herunterladen: [github.com/SpaceRichard/ha-simple-cover-plan](https://github.com/SpaceRichard/ha-simple-cover-plan) → *Code → Download ZIP*.
2. Den Ordner `custom_components/simple_cover_plan` nach `config/custom_components/` kopieren.
3. Home Assistant neu starten.

**Danach:** *Einstellungen → Geräte & Dienste → Integration hinzufügen → SimpleCoverPlan*. Das Panel
**Cover Plan** erscheint in der Seitenleiste (nur für Administratoren). Name, Icon und Anzeige stellst du im
Panel unter *Einstellungen → Seitenleiste* ein.

**Update:** im Marketplace aktualisieren bzw. den Ordner ersetzen, neu starten, Browser hart neu laden.

### Erste Schritte
1. **Einstellungen:** Wochenende, Feiertage, bei Bedarf Anwesenheit und Schulferien.
2. **Rollläden:** hinzufügen, Ausrichtung und Fensterhöhe eintragen.
3. **Gruppen:** was gemeinsam fahren soll.
4. **Pläne:** zum Start ein Zeitplan.
5. **Prioritäten:** Plan dem Haus oder einer Gruppe zuweisen.

Neu eingerichtete Rollläden fahren nicht sofort, erst bei der nächsten Änderung.
Vorher andere Automationen für dieselben Rollläden abschalten (Node-RED, Geräte-Zeitpläne).

### So wird entschieden
Ein Rollladen erhält alle Pläne von Haus, seinen Gruppen und sich selbst. Der Plan mit der höchsten
Priorität, der etwas will, gewinnt. Zeitplan und Sonnenschutz gibt es je einmal pro Rollladen, die
spezifischste Zuweisung zählt. Ohne Plan ist der Rollladen offen.
Standardprioritäten: Schutzplan 90, Sonderplan 60, Zeitplan 40, Sonnenschutz 20.

Tagestyp, höchster zuerst: Sondertag, Feiertag, Ferien, Abwesend, Wochenende, Werktag. Fehlt im Plan
die Zeile, gilt die nächste zutreffende. Ein Feiertag zählt auch als Wochenende. Die Endzeit richtet
sich nach dem Tag, an dem sie eintritt (Freitagabend endet nach der Wochenend-Zeile).

**Pause:** dauert bis zum nächsten Start im Zeitplan (oder eine feste Dauer, siehe Einstellungen; ohne
Zeitfenster immer die Dauer). Auch der Sonnenschutz wartet so lange. Den Schalter *Pause* auszuschalten
heißt „Fortsetzen“: die Rollläden fahren sofort auf die Planposition. Eine Gruppe auf **Aus** bleibt aus.

**Gruppe „Aus“** pausiert bis auf Widerruf. Schutzpläne mit „gilt auch während einer Pause“ greifen trotzdem.

### Entitäten, Dienste, Ereignisse
- Pro Rollladen: Sensor *Entscheidung* und Schalter *Automatik*
- Pro Gruppe: Schalter *Pause* (Gerät mit dem Gruppennamen)
- Haus: Schalter *Automatik* und *Pause*, Sensor *Tagestyp*, Binärsensor *Sonnenschutz freigegeben*
- Dienste: `simple_cover_plan.pause`, `resume`, `set_special_day`, `refresh_holidays`
- Ereignisse: `simple_cover_plan_moved`, `simple_cover_plan_move_failed`

Taster und Schalter bleiben normale HA-Automationen. Eine so ausgelöste Fahrt wird als manuell erkannt.

### Fehlersuche und Datenschutz
*Einstellungen → Geräte & Dienste → SimpleCoverPlan → ⋮ → Diagnose herunterladen* enthält Konfiguration
und die letzten 1000 Protokollzeilen (inklusive Entity-Namen, vor dem Teilen prüfen). Live-Meldungen:
*Debug-Protokollierung aktivieren*.

Die Integration arbeitet lokal. Nur wenn Schulferien aktiviert sind, wird wöchentlich
[schulferien-api.de](https://schulferien-api.de) mit Jahr und Bundesland abgefragt.

### Grenzen
Nur Deutschland bei den Schulferien. Keine Lamellenverstellung. Cover ohne Positionsrückmeldung werden über Laufzeiten geschätzt.
Frost- und Sturmschutz sind Komfortfunktionen ohne Gewähr und ersetzen keine Sicherheitsabschaltung
am Antrieb.

Fehler und Wünsche: [Issues](https://github.com/SpaceRichard/ha-simple-cover-plan/issues)

---

## English

SimpleCoverPlan started from a small idea: cover control should be clearly arranged in one place instead of
being spread over many separate automations. At the same time it sticks to the essentials. It does not aim to
cover every function, but to be a solid base.

### Motto: simple
Features may be added, but using it must not become more complex. It consists of four building blocks:

| Block | Purpose |
|---|---|
| **Cover** | A cover entity with orientation and window size |
| **Group** | Collects covers, with driving order and gap |
| **Plan** | What happens when |
| **Assignment** | Binds a plan to the house, a group or a cover, with a priority |

### How it compares
There are good projects for controlling covers. They focus on different things:

| Project | Focus | Setup | Fits if you … |
|---|---|---|---|
| **SimpleCoverPlan** | Few building blocks, clear priorities | Own panel; plans on the house, a group or a cover | want to define a rule once and see why a cover is where it is |
| [Shutter Pilot](https://github.com/fschubi/shutter_pilot) | Wide range of functions, including awnings and roof windows | Own panel; control per area | need many special functions and languages |
| [Adaptive Cover Pro](https://github.com/jrhubott/adaptive-cover-pro) | Position from sun and window geometry, climate mode | Integration; dashboard card as a separate project | have slats or want precisely calculated shading |
| [Cover Control Automation](https://community.home-assistant.io/t/cover-control-automation-cca-a-comprehensive-and-highly-configurable-roller-blind-blueprint/680539) | Finely adjustable automation, also with calendar and ventilation | Blueprint: one automation per cover with a text helper | prefer working with HA automations and traces |

**What SimpleCoverPlan does differently**
- Schedule, sun protection, special and protection plan are separate plans. Each is assigned on its own to
  the house, a group or a cover, and the priority decides.
- The status names the winning plan, the reason and the next step for every cover.
- Covers without position feedback are driven by travel time.

**Where others fit better:** slats, awnings with their own logic, languages other than German and English,
HA versions older than 2026.11. SimpleCoverPlan is also still young (version 0.9).

*As of January 2027, based on the project pages. Corrections are welcome as an issue.*

### Examples
All pictures show sample data.

**Status: what applies now and why**

![Status with ground floor and upper floor](docs/images/status_en.png)

**Sun and preview**

![Sun card and drives of today and tomorrow](docs/images/sun_en.png)

**Priorities: protection plans for the house, schedule and sun protection per group**

![Priorities with smoke alarm and storm](docs/images/priorities_en.png)

**Plans: sun protection and smoke alarm**

![Sun protection plan and smoke alarm protection plan](docs/images/plans_en.png)

**Cover with a door contact**

![Settings of the patio door](docs/images/covers_en.png)

**Groups with driving order**

![Group ground floor](docs/images/groups_en.png)

### Features
- **Schedule** per day type: clock time or sun event with offset, optional randomness. “Until: No action”
  leaves the cover closed until it is opened by hand.
- **Control by travel time** for covers without position feedback, and **roof windows** with pitch.
- **Staged opening:** a step in between first, fully open later.
- **Sun protection:** calculated from sun position and window, or a fixed position, with season,
  sensor conditions and a minimum position.
- **Special plan** for a date range (for example Advent) and **protection plan** (frost, storm, alarm)
  with a position, a hold or a limit.
- **Day types:** workday, weekend, public holiday, school holidays, away, special day.
- **Manual operation** is detected and pauses the automation for that cover.
- A **pause** ends only when the next schedule starts. The end of a time window moves nothing.
  *Pause* switch for the house and per group, also by voice.
- **Test mode:** one hour without pauses, to check drives and door contacts.
- **Door/window contact** per cover as lockout protection, stronger than every plan.
- **Failed sensors:** selectable per protection plan, always with a repair notice in HA.
- **Sun card** (sun path and window directions) and **day bars** for today and tomorrow.
- **Drive by hand** from the panel, per cover or group, with stop. Locked while a protection plan is active.
- **Own panel** (English/German) with a status view: why a cover is where it is, what comes next and
  what happened.

### Requirements
- Home Assistant 2026.11.0 or newer (automated tests on 2026.2.3, setup and panel checked on 2026.12.3)
- Cover entities with a **position**, or with open, close and stop (then control by time). Positions as in HA: 0 % closed, 100 % open.

### Installation

**1. From the Marketplace catalog** – *planned, not available yet*

Later SimpleCoverPlan should be listed directly under *Settings → Marketplace*.

**2. As a custom repository in the Marketplace**

Needs the Marketplace (built into Home Assistant since 2026.11, formerly HACS) with a connected GitHub
account.

1. Open *Settings → Marketplace* and choose *Custom repositories* in the ⋮ menu.
2. Repository `https://github.com/SpaceRichard/ha-simple-cover-plan`, type *Integration*.
3. Download **SimpleCoverPlan** and restart Home Assistant.

**3. Manual**

1. Download the repository: [github.com/SpaceRichard/ha-simple-cover-plan](https://github.com/SpaceRichard/ha-simple-cover-plan) → *Code → Download ZIP*.
2. Copy the folder `custom_components/simple_cover_plan` to `config/custom_components/`.
3. Restart Home Assistant.

**Then:** *Settings → Devices & services → Add integration → SimpleCoverPlan*. The **Cover Plan** panel
appears in the sidebar (administrators only). Name, icon and visibility are set in the panel under
*Settings → Sidebar*.

**Update:** update in the Marketplace or replace the folder, restart, hard-reload the browser.

### Getting started
1. **Settings:** weekend days, public holidays, optionally presence and school holidays.
2. **Covers:** add them, set orientation and window height.
3. **Groups:** what should move together.
4. **Plans:** start with one schedule.
5. **Priorities:** assign the plan to the house or a group.

Newly added covers do not move right away, only with the next change. Disable other automations for the
same covers first (Node-RED, device schedules).

### How decisions are made
A cover gets all plans of the house, its groups and itself. The plan with the highest priority that has
an opinion wins. Schedule and sun protection exist once per cover, the most specific assignment counts.
Without a plan the cover is open. Default priorities: protection 90, special 60, schedule 40, sun 20.

Day type, highest first: special day, public holiday, school holidays, away, weekend, workday. A plan
without a row for a day uses the next applicable one. A public holiday also counts as weekend. The end
time follows the day it occurs on (a Friday evening ends by the weekend row).

**Pause:** lasts until the next schedule start (or a fixed duration, see Settings; without time windows
always the duration). Sun protection waits as well. Turning the *Pause* switch off means “Resume”: the
covers drive to their plan position at once. A group switched **Off** stays off.

A group switched **Off** is paused until you turn it on. Protection plans set to apply during a pause
still act.

### Entities, services, events
- Per cover: *Decision* sensor and *Automation* switch
- Per group: *Pause* switch (device named like the group)
- House: *Automation* and *Pause* switch, *Day type* sensor, *Sun protection released* binary sensor
- Services: `simple_cover_plan.pause`, `resume`, `set_special_day`, `refresh_holidays`
- Events: `simple_cover_plan_moved`, `simple_cover_plan_move_failed`

Wall buttons stay normal HA automations. A movement triggered that way is detected as manual.

### Troubleshooting and privacy
*Settings → Devices & services → SimpleCoverPlan → ⋮ → Download diagnostics* contains the configuration
and the last 1000 log lines (including entity names, check before sharing). For live messages use
*Enable debug logging*.

The integration works locally. Only if school holidays are enabled it asks
[schulferien-api.de](https://schulferien-api.de) once a week, sending year and federal state.

### Limitations
School holidays for Germany only. No slat tilting. Covers without position feedback are estimated from travel times. Frost and storm
protection are convenience functions without guarantee and do not replace a safety cut-off of the motor.

Bugs and ideas: [issues](https://github.com/SpaceRichard/ha-simple-cover-plan/issues)

### Development
Python 3.13 with `pytest-homeassistant-custom-component` and `home-assistant-frontend`: `python -m pytest`.
Panel tests (Node 22 and jsdom): `node --test tests/js/panel.test.mjs`. Details in [CLAUDE.md](CLAUDE.md).

## Lizenz / License
[MIT](LICENSE)
