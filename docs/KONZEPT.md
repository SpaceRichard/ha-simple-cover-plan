# SimpleCoverPlan – Konzept (kompakt, Stand 0.9.1)

Kompakte Fassung des Konzeptdokuments, passend zum Code 0.9.1.

## Leitsatz
**Simple.** Funktionen dürfen dazukommen, die Lösung darf funktionaler werden, nie komplexer.
Vier Bausteine (Rollladen, Gruppe, Plan, Zuweisung). Jede Einstellung hat genau einen Ort.
Gute Standardwerte. Jede Entscheidung ist erklärbar. Neue Konzepte kommen nicht rein.

## Bausteine
- **Rollladen:** Cover-Entity mit Positionsangabe, Ausrichtung (16 Richtungen), Sichtfeld (±75°),
  Fensterhöhe unten/oben, Einfallstiefe, Mindestposition, Mindeständerung. 0 % = zu, 100 % = offen.
- **Gruppe:** Mitglieder mit Fahrreihenfolge, Abstand, Zufallsversatz.
- **Plan:** Zeitplan, Sonnenschutz (Steuerung); Sonderplan, Schutzplan (Zusätze).
- **Zuweisung:** Plan an Haus, Gruppe oder Rollladen, mit Priorität.

## Pläne
- **Zeitplan:** Fenster je Tagestyp und eine Position. Zeiten fest oder Sonnenereignis (±60 min),
  optional Zufall (±120 min, pro Tag fest), „nicht früher/später als“.
- **Sonnenschutz:** Saison und Bedingungen als Freigabe; Position berechnet oder fest; Sonne muss im
  Sichtfeld stehen; höchste Mindestposition gewinnt.
- **Sonderplan:** Zeitplan für einen wiederkehrenden Datumsbereich.
- **Schutzplan:** Bedingungen; Wirkung Position, Sperre oder Begrenzung; Haltezeit.
- **Bedingung:** Sensor, `= ≠ < ≤ > ≥`, Wert; alle (UND) oder eine (ODER).

## Neu in 0.7.0
- **Zeitsteuerung:** Laufzeit auf/zu, Position geschätzt; über 90 % / unter 10 % ganz mit Zugabe.
  Unbekannte Position: erst in eine Endlage. Neustart während der Fahrt: Stop, Position unbekannt.
- **Dachfenster:** Unterkante, Länge entlang der Schräge, Neigung.
- **Gestaffeltes Öffnen:** ab „Bis“ Zwischenhöhe, nach Minuten oder zur Uhrzeit ganz auf.
  Handbedienung dazwischen pausiert bis zum nächsten Start.

## Auflösung
1. Alle Zuweisungen von Haus, Gruppen und Rollladen sammeln.
2. Zeitplan und Sonnenschutz: je ein Platz, die spezifischste Zuweisung gewinnt.
3. Nach Priorität (Schutz 80–100, Sonderplan 60, Zeitplan 40, Sonnenschutz 20) fragen; der erste
   Plan mit Meinung gewinnt. Begrenzungen gelten für Pläne mit niedrigerer Priorität.
4. Sonst Standard: öffnen.

**Bis: Keine Aktion** (nur Zeitplan): Am Ende wird nicht geöffnet. Der Rollladen bleibt bis zum
nächsten Start, auch Pläne mit niedrigerer Priorität fahren ihn nicht.

## Debug
Die letzten 1000 Zeilen stehen im Diagnose-Download (`state.debug_log`), live im HA-Log mit Level debug.

## Tagestyp
Sondertag > Feiertag > Ferien > Abwesend > Wochenende > Werktag. Definiert im Reiter Einstellungen.
Fehlt einem Plan die Zeile, gilt die nächste zutreffende. Ein Feiertag zählt auch als Wochenende.

## Fahren und Pause
- Beim ersten Sehen fährt nichts. Gefahren wird nur bei geändertem Soll.
- Manuelle Fahrt: Pause bis zum nächsten Start im Zeitplan oder für eine Dauer; danach zurück auf die Planposition.
- „Nächster Start“ = Beginn eines Zeitfensters (Zeitplan oder Sonderplan). Fensterende, Planende und
  Beginn des Sonnenschutzes beenden die Pause nicht. Ohne Zeitfenster endet sie nach der Pausendauer.
- Schalter „Pause“ fürs Haus und je Gruppe: an, wenn alle betroffenen Rollläden pausieren; Aus = Fortsetzen.
  „Aus“ (bis Widerruf) wird durch Einschalten nicht ersetzt (0.9.1).
- Nach Handbedienung fahren Schutzplan und Kontakt auch dann, wenn ihr Soll unverändert ist.
- Begrenzungen von Schutzplänen gelten auch während Pause (bei „durchbricht die Pause“) und „Keine Aktion“.
- Automatik aus verwirft auch gestaffelte, noch nicht gesendete Fahrten.
- **Testmodus** (Haus): Handbedienung pausiert nicht, endet nach 60 Minuten, dann fahren alle auf den Plan.
  Tür auf fährt hoch, Tür zu holt den Plan nach. Die Sperre durch Schutzpläne bleibt.
- **Neustart:** fehlende Sensoren halten 5 Minuten den alten Stand; Sonnenschutz, Abwesenheit und offene
  Fahrten werden gemerkt.
- Zeitfenster, die durch die Sonne ins Leere laufen (6:00 bis Sonnenaufgang 4:50), entfallen an dem Tag.
- Anwesenheit: eine Person in einer anderen Zone gilt als abwesend.
- Manuell aus dem Panel (Status je Rollladen und Gruppe mit Fahrabstand, Rollläden unten): danach immer
  Pause bis zum nächsten Start; „Aus“ bleibt „Aus“. Aktiver Schutzplan (auch Begrenzung) sperrt das Fahren,
  Stopp geht immer. Bei ausgeschalteter Automatik keine Sperre.
- „Fortsetzen“ (auch nach Taster-Fahrten und per Dienst) fährt sofort auf die Planposition.
- Panel-Fehler landen im Debug-Protokoll (`panel_error`), Laden wird automatisch wiederholt.
- Gruppe „Aus“: Pause bis Widerruf. Schutzpläne mit „durchbricht die Pause“ greifen trotzdem.
- Eine Minute nach der Fahrt wird die Position geprüft; kein automatischer Wiederholversuch.

## Aussperrschutz, Sensorausfall, Übersicht (0.8.0)
- Kontakt je Rollladen mit Mindestposition (Standard 100 %). Offen: nie tiefer, auch nicht durch Schutzpläne;
  ein tieferer Rollladen fährt hoch, laufende und geplante Zu-Fahrten werden abgebrochen. Nachholen nach dem
  Schließen. Nicht verfügbar: letzter bekannter Zustand. Aus und Stehenlassen bleiben unberührt; in einer Pause fährt er nur beim Öffnen hoch (0.9.0). Ebenso
  Wandtaster. Manuell aus dem Panel nicht unter die Mindestposition.
- Sensorausfall (30 Min) je Schutzplan: wie ausgelöst (Standard), ignorieren, stehen lassen (sperrt das
  manuelle Fahren nicht). Reparatureintrag für jeden ausgefallenen Sensor oder Kontakt.
- Status: Sonnenkarte (einmal, Auswahl wird im Browser gemerkt) und Tagesbalken heute/morgen aus den Zeitfenstern (0.9.0).

## Seitenleiste (0.9.0)
Name, Icon (Auswahl) und Anzeige stehen in den Einstellungen. Ohne Eintrag: Adresse `/simple-cover-plan`
oder der Knopf „SimpleCoverPlan settings“ auf der Seite der Integration.

## Schulferien (optional)
`https://schulferien-api.de/api/v2/{Jahr}?states={Land}`, wöchentlich oder manuell. Nur der Datumsteil zählt.

## Offen
vordefinierte Feiertage, „ausgelöst ja/nein“ beim Schutzplan,
Ziehen statt Pfeiltasten, Test an echten Geräten, Aufnahme in den Marketplace-Katalog.
