# Test-Checkliste (echtes System)

Vorher: Backup. Ordner ersetzen, Home Assistant neu starten, Browser hart neu laden.
Zum Start zwei bis drei Rollläden und ein Zeitplan am Haus.

- [ ] Panel „Cover Plan“ lädt (Desktop und Handy), Icons und Spalten passen
- [ ] Beim Einrichten fährt nichts
- [ ] Zeitplan schließt und öffnet zur Zeit; „Nächster Start“ stimmt
- [ ] Fahrabstand in der Gruppe
- [ ] Sonnenereignis mit Versatz; Zufallszeit liegt im Bereich
- [ ] Taster/Handfahrt wird erkannt (Status: pausiert); eigene Fahrten lösen keine Pause aus
- [ ] Gruppe Pausieren, Aus, An; Haus-Schalter
- [ ] Manuell fahren (Rollladen und Gruppe, Position und Zeit), Stopp, „Fortsetzen“ fährt zurück
- [ ] Manuell bei aktivem Schutzplan gesperrt, Stopp geht
- [ ] Kontakt: Tür offen → fährt nicht zu / fährt hoch; Tür zu → holt nach; auch während der Fahrt
- [ ] Sensor abziehen: nach 30 Minuten Reparatureintrag, Verhalten wie gewählt
- [ ] Sonnenkarte: Verlauf und Fensterrichtungen stimmen mit dem Haus überein; Vorschau plausibel
- [ ] Nach Neustart/Verbindungsabbruch: Panel lädt wieder; `panel_error` in der Diagnose
- [ ] Sonnenschutz fest und berechnet; „Nächste Freigabe“ plausibel
- [ ] Schutzplan (Sturm: Position, Frost: Begrenzung)
- [ ] „Bis: Keine Aktion“ (Wochenende): morgens öffnet nichts, abends schließt er wieder
- [ ] Schulferien laden, Tabelle erscheint
- [ ] Neustart von Home Assistant: keine unerwartete Fahrt, Pausen bleiben
- [ ] Testmodus: Taster ohne Pause; Tür auf/zu fährt; endet nach 60 Minuten, alle zurück auf Plan
- [ ] Schutzplan und Tür fahren auch nach Taster-Bedienung
- [ ] Pause bleibt am Fensterende (Rollladen fährt nicht hoch) und endet beim nächsten Zeitplan-Start
- [ ] Bei Rollläden ohne Zeitfenster endet die Pause nach der Pausendauer
- [ ] Schalter Pause (Haus, Gruppe) per Oberfläche und Sprache; Aus fährt auf Planposition
- [ ] Tagesbalken: Zeiten stimmen, Heute/Morgen, Antippen zeigt Zeiten (Handy)
- [ ] Neustart bei aktivem Sturm- oder Sonnenschutz: keine Fahrt

Bei Fehlern melden: Reiter, Schritte, Meldung; bei Fahrverhalten die Attribute `chain` und `reason`
des Sensors „Entscheidung“ oder den Diagnose-Download der Integration.
