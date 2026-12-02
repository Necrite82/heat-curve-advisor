# Heizkurven-Assistent (Heat Curve Advisor)

> ⚠️ **Beta – frühe Entwicklung. Nutzung auf eigene Gefahr.** Es gibt noch keine lauffähige Version.
> 🇬🇧 [English version](README.md)

Eine Home-Assistant-Integration, die auswertet, **wie gut die Heizkurve deiner Wärmepumpe zu deinem Haus passt** – und in den Begriffen deines Herstellers sagt, was du ändern solltest.

## Grundsätze

- **Herstellerunabhängig:** funktioniert mit jeder Wärmepumpe, deren Werte in Home Assistant ankommen (EMS-ESP/Buderus/Bosch, Vaillant, Daikin, Viessmann, Panasonic, Stiebel Eltron, generisch per Modbus/MQTT …). Du wählst nur Entitäten aus – mit automatischen Vorschlägen.
- **Nur lokal:** nutzt die Langzeitstatistik von Home Assistant. Keine Cloud, keine Telemetrie.
- **Berät, schaltet nicht:** Standardmäßig wird nichts an der Heizung verändert. Einzige Ausnahme (virtueller Raumfühler) musst du ausdrücklich selbst einschalten.
- **Ehrliche Zahlen:** Jeder Wert zeigt Datenbasis und Güte. Zu wenig Daten → kein Wert statt geraten.

## Geplante Funktionen

- Gebäude-Wärmeverlust (kW/K), Heizgrenze und Heizlast bei −10/−15/−20 °C
- Gemessene gegen eingestellte Heizkurve
- Raumauswertung nachts → Engpassraum; Räume mit Fremdwärme (z. B. Kaminofen) werden gesondert behandelt
- Empfehlung: Kurve parallel verschieben oder steiler – mit Begründung und Kostenwirkung
- Effizienz: Arbeitszahl über Außentemperatur, Takten, Spreizung, Warmwasser-Anteil
- Mehrere Heizkreise (Heizkörper, Fußbodenheizung, gemischt)
- Verschiedene Messkonzepte (eigene Zähler, Kaskade, interne Werte) und Tarife
- Frost-Vorschau aus der Wetterprognose
- Interaktive Seite in der Seitenleiste mit „Was wäre wenn“-Reglern

Vollständiges Konzept: [docs/concept.de.md](docs/concept.de.md)

## Installation

Noch nicht verfügbar. Sobald die erste Beta erscheint, kann sie in HACS als benutzerdefiniertes Repository hinzugefügt werden.

## Mitmachen

Hobby-Projekt – Antworten können dauern. Meldungen mit Daten anderer Hersteller sind sehr willkommen; bitte die Vorlagen nutzen. Siehe [CONTRIBUTING.md](CONTRIBUTING.md).

## Lizenz

[GPL-3.0](LICENSE). Kopien und Änderungen müssen unter derselben Lizenz offen bleiben.

## Haftungsausschluss

Bereitgestellt „wie besehen“, ohne jede Gewähr. Änderungen an der Heizung sind deine eigene Entscheidung und Verantwortung. Die Entwickler haften nicht für Schäden an Heizung, Gebäude oder sonstigen Komponenten oder für Mehrkosten.
