<img src="docs/images/icon.png" alt="" width="96" align="right">

# Heizkurven-Assistent (Heat Curve Advisor)

[![Release](https://img.shields.io/github/v/release/Necrite82/heat-curve-advisor)](https://github.com/Necrite82/heat-curve-advisor/releases) [![Downloads](https://img.shields.io/github/downloads/Necrite82/heat-curve-advisor/total?label=Downloads)](https://github.com/Necrite82/heat-curve-advisor/releases)

> ⚠️ **Beta – Nutzung auf eigene Gefahr.** Installation über HACS/Marketplace als benutzerdefiniertes Repository (siehe unten).
> 🇬🇧 [English version](README.md)

Eine Home-Assistant-Integration, die auswertet, **wie gut die Heizkurve deiner Heizung zu deinem Haus passt** – Wärmepumpe, Gas-/Ölkessel, Pellets oder Fernwärme – und in den Begriffen deines Herstellers sagt, was du ändern solltest.

## Grundsätze

- **Herstellerunabhängig:** funktioniert mit jeder witterungsgeführten Heizung, deren Werte in Home Assistant ankommen (EMS-ESP/Buderus/Bosch, Vaillant, Daikin, Viessmann, Panasonic, Stiebel Eltron, generisch per Modbus/MQTT …): Luft- und Sole-Wärmepumpen, Gas-/Öl-Brennwert- und Niedertemperaturkessel, Pellet-/Holzkessel, Fernwärme. Hybrid-Anlagen: vorerst den Haupterzeuger wählen. Du wählst nur Entitäten aus – mit automatischen Vorschlägen.
- **Nur lokal:** nutzt die Langzeitstatistik von Home Assistant. Keine Cloud, keine Telemetrie.
- **Berät, schaltet nicht:** Standardmäßig wird nichts an der Heizung verändert. Einzige Ausnahme (virtueller Raumfühler) musst du ausdrücklich selbst einschalten.
- **Ehrliche Zahlen:** Jeder Wert zeigt Datenbasis und Qualität. Zu wenig Daten → kein Wert statt geraten.

## Funktionen

- Gebäude-Wärmeverlust (kW/K), Heizgrenze und Heizlast bei −10/−15/−20 °C
- Gemessene gegen eingestellte Heizkurve
- Raumauswertung nachts → Engpassraum; Räume mit Fremdwärme (z. B. Kaminofen) werden gesondert behandelt
- Empfehlung: Kurve parallel verschieben oder steiler – mit Begründung und Kostenwirkung
- Effizienz: Arbeitszahl über Außentemperatur, Takten, Spreizung, Warmwasser-Anteil
- Mehrere Heizkreise (Heizkörper, Fußbodenheizung, gemischt)
- Verschiedene Messkonzepte (eigene Zähler, Kaskade, interne Werte) und Tarife
- Interaktive Seite in der Seitenleiste mit „Was wäre wenn“-Reglern

Geplant: Frost-Vorschau aus der Wetterprognose, getrennte Auswertung von Hybrid-Anlagen.

**Dokumentation:** [docs/dokumentation.md](docs/dokumentation.md) – Einrichtung und Einstellungen, Aktualisierung, Entitäten, Beispiele, Grenzen, Fehlersuche, Entfernen.

**Qualität:** Die Integration folgt der [Integration Quality Scale](https://developers.home-assistant.io/docs/core/integration-quality-scale/) von Home Assistant bis Gold – Stand je Regel in [quality_scale.yaml](custom_components/heat_curve_advisor/quality_scale.yaml).

Ursprüngliches Konzept (historisch): [docs/concept.de.md](docs/concept.de.md)

## Installation (Beta)

1. HACS → drei Punkte → *Benutzerdefinierte Repositories* → URL dieses Repositorys eintragen, Typ *Integration*.
2. **Heat Curve Advisor** installieren, Home Assistant neu starten.
3. *Einstellungen → Geräte & Dienste → Integration hinzufügen → Heat Curve Advisor*. Vorschläge für deine Entitäten sind schon eingetragen – bitte prüfen.

Brauchbare Ergebnisse gibt es nach etwa ein bis zwei Wochen Heizbetrieb (Langzeitstatistik). An der Heizung wird nichts verändert.

### Was die Integration kann

- Sensoren: Gebäude-Wärmeverlust, Heizgrenze, Heizlast bei −10/−15/−20 °C, gemessene Kurvensteigung und Vorlauf bei 0 °C, Außentemperatur bei Erreichen des max. Vorlaufs, Engpassraum, Empfehlung (mit Parametern alt/neu, Begründung und Kostenwirkung), Datenstunden
- **Seite „Heizkurven-Assistent“ in der Seitenleiste**: Modus (nur Beratung / schreibt selbst), Empfehlung mit alt → neu und Begründung, interaktive Heizkurve mit „Was wäre wenn“-Reglern, Räume und Hauswerte
- **Reiter „Einstellungen“ auf der Seite** (Admins): jede Einstellung ausführlich erklärt, Entitätssuche, Prüfung vor dem Speichern; Status und Sicherungen der Automatik sichtbar
- **Geführtes Entfernen**: vor dem Löschen wählen – auf den Stand vor der Installation zurücksetzen (Vorschau + Bestätigung) oder beibehalten; das Löschen sichert die Ausgangswerte als Datei plus Benachrichtigung und schreibt nichts Neues – nur wenn die Automatik noch eingeschaltet ist, wird ihr Wert beim Stoppen einmalig geschrieben (wie bei jedem Stoppen), und die Benachrichtigung sagt das
- Kurvenänderungen werden automatisch erkannt; kurzzeitige Anhebungen durch Automationen (z. B. PV-Überschuss) werden erkannt und nicht ausgewertet. Optionales Startdatum für verwertbare Daten.
- Buttons: „Ich habe die Heizkurve geändert“ (startet Beobachtungsphase), „Jetzt neu berechnen“
- Optional virtueller Raumfühler; Schreiben in die Regelung nur nach ausdrücklichem Einschalten mit Risiko-Bestätigung, plus Schalter zum sofortigen Stoppen
- Ausgangswerte der Regelung werden einmal nach der Installation gesichert (nie automatisch überschrieben); Wiederherstellen im Optionsmenü nach Vorschau und ausdrücklicher Bestätigung
- **Strom & Kosten** auf der Seite: jetzt (kW, €/h mit Netzanteil), heute (kWh Heizen / Warmwasser, Kosten), Ø Preis der letzten 7 Tage. Die „Was wäre wenn“-Regler und die Empfehlung zeigen zusätzlich die geschätzten € pro Tag und Monat. Preisquelle frei wählbar: wie im Energie-Dashboard (Voreinstellung), eigene Entität oder fester Wert; feste Kosten pro Monat (Grundpreis, Zähler) in einem eigenen Feld, nie im kWh-Preis. Strom aus PV und Akku kann kostenlos zählen (Netzanteil aus dem Energie-Dashboard). Die Kosten werden **je abgeschlossener Stunde mit dem Preis dieser Stunde** festgeschrieben und als Langzeitstatistik gespeichert – ein späterer Preis- oder Anbieterwechsel ändert die Vergangenheit nie. Neue Sensoren: Heizkosten heute, Energie heute.
- **Verteilung prüfen:** Passt die Kurve im Mittel, sind aber einzelne Räume zu kühl und andere zu warm, nennt die Empfehlung diese Räume – das ist Sache von Ventilen und Thermostatköpfen, nicht der Kurve.
- Bei Nächten mit ähnlicher Außentemperatur ist schon eine **Parallelverschiebung** möglich; die Lernanzeige sagt, was noch fehlt, statt 100 % zu zeigen.
- **Wärmeerzeuger**: Luft-/Sole-Wärmepumpe, Gas-/Öl-Brennwert- oder Niedertemperaturkessel, Pellets/Holz, Fernwärme. Effizienz-Werte, Kosten je K Vorlauf (Faustwert je Wärmeerzeuger, bis eigene Daten da sind), übliche Spreizung (je Wärmeerzeuger und Heizfläche) und Hinweise richten sich danach. Kessel können einen Brennstoff-Zähler nutzen (m³, Liter, kg oder kWh) – die Wärme wird dann geschätzt und so gekennzeichnet. Norm-Außentemperatur einstellbar.
- Kessel: Nutzungsgrad (mit Wärmezähler), Brennwert-Prüfung (Anteil der Heizstunden mit Rücklauf unter 55 °C). Fernwärme: Rücklauf-Prüfung. Sole-Wärmepumpen: eigene Kosten je K aus Arbeitszahl gegen Vorlauf − Soletemperatur
- **Effizienz**: Arbeitszahl je Tag über Außentemperatur (mit Grafik), Arbeitszahl Heizen und Warmwasser im Zeitraum, Warmwasser-Anteil, Spreizung Vor-/Rücklauf, Verdichterstarts pro Tag und mittlere Laufzeit (optionale Ein/Aus-Entität)
- Die Kosten für 1 K mehr Vorlauf kommen aus deiner eigenen Arbeitszahl (Arbeitszahl gegen Temperaturhub), wenn die Daten gut genug sind, sonst aus einer Faustregel je Wärmeerzeuger (2,5 % je K bei Wärmepumpen)
- Optionaler Sonnensensor (gemessene PV-Leistung, PV-Ertrag oder Einstrahlung): Nächte nach sonnigen Tagen zählen in der Raumauswertung weniger
- **Hinweise unter Reparaturen** (abschaltbar, einzelne Hinweise ignorierbar): max. Vorlauf vor der Auslegungstemperatur erreicht, Raum bei Frost zu kalt, Spreizung dauerhaft niedrig/hoch, Kurve höher als nötig mit möglicher Einsparung
- Reparatur-Hinweise für Sensoren ohne Langzeitstatistik, anonymisierte Diagnose
- Kurvenmodelle: Bosch/Buderus, Viessmann, Vaillant (Näherung), Zwei-Punkt-Kurven, unbekannt

## Mitmachen

Hobby-Projekt – Antworten können dauern. Meldungen mit Daten anderer Hersteller sind sehr willkommen; bitte die Vorlagen nutzen. Siehe [CONTRIBUTING.md](CONTRIBUTING.md).

## Lizenz

[GPL-3.0](LICENSE). Kopien und Änderungen müssen unter derselben Lizenz offen bleiben.

## Haftungsausschluss

Bereitgestellt „wie besehen“, ohne jede Gewähr. Änderungen an der Heizung sind deine eigene Entscheidung und Verantwortung. Die Entwickler haften nicht für Schäden an Heizung, Gebäude oder sonstigen Komponenten oder für Mehrkosten.
