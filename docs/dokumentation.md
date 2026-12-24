# Heizkurven-Assistent – Dokumentation

🇬🇧 [English version](documentation.md)

Der Heizkurven-Assistent wertet aus, wie gut die Heizkurve deiner Heizung zu deinem Haus passt, und empfiehlt Änderungen in den Begriffen deines Herstellers. Er liest nur Daten, die Home Assistant ohnehin aufzeichnet; standardmäßig verändert er nichts an der Heizung.

## Wofür

- **Passt meine Heizkurve?** Ob deine Räume bei verschiedenen Außentemperaturen ihr Ziel erreichen – mit konkreter Empfehlung („Anhebung +1“, „Auslegung 55 → 57 °C“), Begründung und Kostenwirkung.
- **Welcher Raum ist der Engpass?** Welcher Raum bei Kälte zuerst zu kühl wird – und ob die Kurve oder ein einzelnes Ventil der bessere Hebel ist.
- **Was kostet es?** Kosten jetzt, heute und pro Tag, und was eine Kurvenänderung kosten oder sparen würde.
- **Wie effizient ist die Anlage?** Arbeitszahl (Wärmepumpe), Nutzungsgrad und Brennwert-Prüfung (Kessel), Spreizung, Takten.
- **Vorher/Nachher:** Der Assistent erkennt Kurvenänderungen, wartet, bis sich die Räume eingependelt haben, und bewertet dann die neue Einstellung.

## Unterstützte Anlagen

Jede witterungsgeführte Heizung, deren Werte in Home Assistant ankommen – herstellerunabhängig. Du wählst nur Entitäten aus; Vorschläge gibt es u. a. für EMS-ESP (Bosch/Buderus), HeishaMon (Panasonic) und übliche Namen.

| Wärmeerzeuger | Hinweise |
|---|---|
| Luft-Wärmepumpe | Voreinstellung |
| Sole/Wasser-Wärmepumpe | optional Soletemperatur für eigene Kosten je K |
| Gas-/Öl-Brennwertkessel | Brennstoff-Zähler (m³, l, kg oder kWh) optional; Brennwert-Prüfung |
| Gas-/Ölkessel ohne Brennwert | Brennstoff-Zähler optional |
| Pellet-/Holzkessel | Brennstoff-Zähler optional |
| Fernwärme | Rücklauf-Prüfung |

Heizkurven-Modelle: Bosch/Buderus (Auslegung, Fußpunkt, Anhebung), Viessmann (Neigung, Niveau), Vaillant (Näherung), Zwei-Punkt-Kurven oder keines. Hybrid-Anlagen: vorerst den Haupterzeuger wählen.

## Voraussetzungen

- Home Assistant 2026.11 oder neuer.
- Sensoren mit **Langzeitstatistik** (`state_class`): Außentemperatur, Vorlauf-Soll, Raumtemperaturen. Die Einrichtung lehnt Sensoren ohne Statistik ab.
- Empfohlen: Wärme- und Stromzähler (kWh) fürs Heizen, bei Wärmepumpen auch für Warmwasser.
- Einige Tage Daten. Gebäudemodell und Effizienz nutzen die bereits aufgezeichneten Tage; Kurve und Räume die Daten nach der letzten Kurvenänderung.

## Installation

1. Marketplace → ⋮ → *Benutzerdefinierte Repositories* → `https://github.com/Necrite82/heat-curve-advisor` hinzufügen, Typ *Integration*.
2. **Heat Curve Advisor** installieren und Home Assistant neu starten.
3. *Einstellungen → Geräte & Dienste → Integration hinzufügen → Heat Curve Advisor*.

### Felder bei der Einrichtung

| Schritt | Feld | Bedeutung |
|---|---|---|
| 1 | Name | Name des Eintrags (ein Eintrag je Heizkreis). |
| 1 | Außentemperatur (gedämpft optional) | Fühler, den deine Regelung nutzt; der gedämpfte Wert wird bevorzugt. |
| 1 | Daten verwenden ab (optional) | Ältere Daten zählen für Kurve und Räume nicht, z. B. vor dem Abschalten einer Nachtabsenkung. |
| 2 | Wärmeerzeuger, Heizflächen | Bestimmen Effizienz-Werte, Kosten-Faustwerte, übliche Spreizung und Hinweise. |
| 2 | Norm-Außentemperatur | Kälteste Außentemperatur, für die das Haus ausgelegt ist (Heizlast-Bericht). |
| 2 | Vorlauf-Soll / Vorlauf / Rücklauf | Vorlauf-Soll ist Pflicht; Vorlauf und Rücklauf ermöglichen Spreizungs- und Rücklauf-Prüfung. |
| 2 | Max. Vorlauf | Obergrenze deiner Anlage; Empfehlungen überschreiten sie auf der Kurve nie (geprüft bis −10 °C bzw. bis zur kältesten Temperatur, für die die Kurve eingestellt ist). Reicht sie nicht, heißt es „Max. Vorlauf erreicht“. |
| 2 | Heizkurven-Art | Modell, mit dem Empfehlungen in die Begriffe deiner Regelung übersetzt werden. |
| 3 | Kurven-Parameter | Aktuelle Werte; optional die Entitäten dazu (Änderungen werden dann automatisch erkannt). |
| 4 | Energie und Status | Wärme-/Stromzähler, störende Status-Entitäten (Warmwasser, Abtauen …), Verdichter/Brenner, Sonne, Brennstoff-Zähler, Preisquelle, feste Kosten, PV-Anteil. |
| 5 | Räume | Fühler beheizter Räume, je mit Wunschtemperatur, Gewicht und „Fremdwärme“ (z. B. Kaminofen). |

## Einstellungen (nach der Einrichtung)

Alles lässt sich auf der Seite **Heizkurven-Assistent → Einstellungen** (Admins) oder unter *Einstellungen → Geräte & Dienste → Heat Curve Advisor → Konfigurieren* ändern. **Neu konfigurieren** (⋮-Menü) ordnet die wichtigsten Sensoren neu zu, ohne den Rest anzufassen.

| Bereich | Optionen |
|---|---|
| Allgemein | Außenfühler, Daten verwenden ab |
| Heizkreis | Wärmeerzeuger, Heizflächen, Norm-Außentemperatur, Vorlauf/Rücklauf, max. Vorlauf |
| Heizkurve | Modell, Parameter, Parameter-Entitäten |
| Energie & Kosten | Zähler, Status-Entitäten, Verdichter/Brenner, Sonne, Brennstoff-Zähler und Faktor, Nutzungsgrad, Soletemperatur, aktuelle Leistung, **Preisquelle** (wie im Energie-Dashboard, eigene Entität, fester Wert, keine), **feste Kosten pro Monat**, **PV/Akku kostenlos** |
| Räume | Fühler, Wunsch, Gewicht, Fremdwärme |
| Auswertung | ausgewertete Tage, Nachtstunden, Raumwerte ignorieren über (Werte bis 3 K über dem Wunsch eines Raums zählen immer), Hinweise unter Reparaturen an/aus |
| Virtueller Raumfühler | Räume, Schreiben in die Regelung (nur mit Risiko-Bestätigung), Ziel-Entität, Wert beim Stoppen |
| Ausgangswerte | ansehen, neu speichern (mit Bestätigung), wiederherstellen und rückgängig machen (Vorschau + Bestätigung) |

## Aktualisierung der Daten

- Die Auswertung läuft einmal pro Stunde (kurz nach jeder vollen Stunde) auf der stündlichen Langzeitstatistik. Der Button **Jetzt neu berechnen** startet sie sofort.
- Kosten werden je **abgeschlossener Stunde** mit dem Preis dieser Stunde festgeschrieben; ein späterer Preis- oder Anbieterwechsel ändert die Vergangenheit nie.
- Räume, die fast immer wärmer sind als „ignorieren über“, zählen nicht mit und sind auf der Seite so gekennzeichnet.
- Die Seite lädt alle 5 Minuten neu; Live-Werte (jetzt, Raumtemperaturen) sofort.

## Empfehlung umsetzen

- Stelle die neuen Werte an der Heizung ein und drücke auf der Seite **Erledigt – ich habe es eingestellt**. Eingetippte Kurvenwerte (ohne Entität) übernimmt die Seite dabei in die Einstellungen. Hast du etwas anderes eingestellt, trage es dort selbst ein.
- Der Button **Ich habe die Heizkurve geändert** startet nur die Beobachtung und übernimmt keine Werte.
- Eine Empfehlung ändert die Werte höchstens um einen sicheren Schritt (z. B. Auslegung 2 K, Anhebung 1 K) und kommt nur, wenn sie die Räume spürbar näher ans Ziel bringt.
- „Zu kühle Räume“ / „Einzelne Räume zu warm“: Die Kurve bleibt, dort sind Ventil oder Thermostatkopf der richtige Hebel.
- „Regler am Anschlag“: Die Kurvenwerte sind am Ende des Bereichs, den die Regelung zulässt.

## Virtueller Raumfühler: was beim Schreiben passiert

- Geschrieben wird höchstens alle 5 Minuten und nur, wenn die Regelung den Wert noch nicht hat. Zeigt die Ziel-Entität etwas anderes (z. B. nach einem Neustart der Regelung), wird erneut geschrieben.
- Der **Wert beim Stoppen** wird geschrieben, wenn du ausschaltest, weniger als zwei Räume einen plausiblen und aktuellen Wert melden, die Integration neu lädt oder Home Assistant beendet wird. Klappt das nicht, wird es alle 5 Minuten wiederholt, auch nach einem Neustart. Solange steht eine Meldung unter Reparaturen.
- Eine nicht verfügbare Ziel-Entität zählt als Fehler, nicht als geschrieben.
- Antwortet die Regelung 8 Sekunden lang nicht, zählt das als Fehler.
- Nötig sind mindestens zwei Räume aus der Raumliste.
- Der Wert beim Stoppen gilt in der Einheit der Ziel-Entität (°C oder °F). Ohne diesen Wert wird beim Stoppen nichts geschrieben; in der Regelung bleibt dann der letzte Wert stehen, und du stellst ihn dort selbst zurück. Trägst du den Wert später ein, wird er einmal geschrieben, solange der letzte Wert noch dort steht.
- Zwei Einträge können nicht in dieselbe Ziel-Entität schreiben.
- Ist die Ziel-Entität länger als 7 Tage verschwunden, versucht die Integration nicht mehr, den Wert beim Stoppen zu schreiben.
- Kann die Ziel-Entität keine Raumtemperatur aufnehmen (Bereich passt nicht), wird nichts geschrieben und eine Meldung erscheint unter Reparaturen.
- Wählst du ein anderes Ziel, wird das frühere erst freigegeben (Wert beim Stoppen). Klappt das nicht, gibt es dafür eine eigene Meldung; das neue Ziel wird trotzdem beschrieben.
- Beim Zurücksetzen auf die Ausgangswerte bleibt die Ziel-Entität immer außen vor.

## Entitäten

| Entität | Beschreibung |
|---|---|
| Wärmeverlust (kW/K), Heizgrenze, Heizlast bei −10/−15/−20 °C | Gebäudemodell (−15/−20 standardmäßig aus) |
| Kurvensteigung, Vorlauf bei 0 °C, max. Vorlauf erreicht bei | Gemessene Heizkurve |
| Engpassraum | Raum mit der größten Unterschreitung bei Kälte |
| Empfehlung | `ok`, `change`, `room_level`, `flow_limit`, `param_limit`, `observing`, `insufficient_data`; Attribute mit Parametern alt/neu, Kostenwirkung, Gründen, zu kühlen/warmen Räumen |
| Arbeitszahl bei 0 °C, Nutzungsgrad, Spreizung, Warmwasser-Anteil, Starts pro Tag, Stunden mit niedrigem Rücklauf | Effizienz (nur die, die zum Wärmeerzeuger passen) |
| Heizkosten heute, Energie heute | Kosten und Energie der abgeschlossenen Stunden von heute |
| Ausgangswerte gespeichert, Datenstunden | Diagnose |
| Virtuelle Raumtemperatur | nur wenn eingerichtet |
| Buttons: Ich habe die Heizkurve geändert, jetzt neu berechnen | |
| Schalter: virtuelle Raumtemperatur schreiben | nur wenn Schreiben eingeschaltet ist |
| Langzeitstatistik `heat_curve_advisor:costs_<Eintrags-ID in Kleinbuchstaben>` | Kumulierte Kosten, nutzbar in Statistik-Diagrammen |

## Beispiele

Benachrichtigung bei einer neuen Empfehlung (die Entitäts-ID hängt vom Namen des Eintrags ab – bitte deine einsetzen):

```yaml
automation:
  - alias: "Heizkurve: neue Empfehlung"
    triggers:
      - trigger: state
        entity_id: sensor.heat_curve_advisor_empfehlung
        to: "change"
        not_from: ["unavailable", "unknown"]
    actions:
      - action: notify.notify
        data:
          message: >
            Heizkurven-Assistent: {{ state_attr('sensor.heat_curve_advisor_empfehlung', 'parameters_old') }}
            → {{ state_attr('sensor.heat_curve_advisor_empfehlung', 'parameters_new') }}
```

Heizkosten pro Tag in einer Statistik-Diagramm-Karte:

```yaml
type: statistics-graph
entities:
  - heat_curve_advisor:costs_<Eintrags-ID in Kleinbuchstaben>
stat_types: [change]
period: day
```

## Preise und Einheiten

- Preis-Entitäten dürfen je Energie (kWh, Wh, MWh, MJ, GJ …), Volumen (m³, Liter …) oder Gewicht (kg, Tonne) angegeben sein, in der Währung oder in Cent. Andere Einheiten (z. B. €/Monat) werden abgelehnt; ändert sich die Einheit später, steht eine Meldung unter Reparaturen.
- Die Einheit des Preises muss zum Zähler passen: Bei einem Zähler in m³ wird ein Preis je kWh mit dem Heizwert umgerechnet.
- Fällt der Preissensor aus, gilt bis zu 24 Stunden der letzte bekannte Preis. Danach wird nichts gebucht und eine Meldung erscheint; ist der Preis zurück, werden die fehlenden Stunden (bis zu 7 Tage) nachgetragen.
- „Wie im Energie-Dashboard“ übernimmt den Preis, der dort zur Energie deiner Heizung hinterlegt ist: Stromnetz, Gas oder Fernwärme. Für Öl, Pellets und Holz eine eigene Entität oder einen festen Preis wählen.
- Hat die Wärmepumpe im Energie-Dashboard einen eigenen Netzzähler, gilt nur dessen Tarif, und ihr Strom zählt ganz als gekauft.
- Bei mehreren Tarifen im Energie-Dashboard wird jede Stunde nach dem Bezug der Zähler gewichtet.

## Bekannte Grenzen

- Seite und Parameter rechnen in °C, auch wenn Home Assistant auf °F steht; Sensoren und Entitäten in °F werden umgerechnet.
- Home Assistant hebt Zustände standardmäßig nur 10 Tage auf. Vorübergehend verstellte Kurven und Warmwasser-/Abtauzeiten von **vor** der Installation sind deshalb nur so weit zurück erkennbar; ab der Installation merkt sich die Integration diese Stunden. Im Zweifel „Daten verwenden ab“ setzen.
- Empfehlungen sind nur so gut wie die Raumfühler: Fühler an Wärmequellen, in der Sonne oder neben dem Kaminofen verfälschen das Ergebnis (solche Räume als „Fremdwärme“ markieren).
- Thermostatköpfe können eine zu hohe Kurve verdecken: Sie drosseln, und die Räume wirken passend. Zum Einstellen der Kurve die Köpfe in den wichtigsten Räumen ganz öffnen.
- Ein Gas- oder Ölzähler enthält auch das Warmwasser. Ohne eigenen Wärmezähler dafür ist der geschätzte Wärmeverlust zu hoch. Mit einem Wärmezähler nur fürs Heizen ist der Nutzungsgrad zu niedrig, weil der Zähler auch den Brennstoff fürs Warmwasser zählt.
- Bei Nächten mit ähnlicher Außentemperatur ist nur eine Parallelverschiebung bewertbar; steiler/flacher braucht kältere Nächte.
- Hybrid-Anlagen (Wärmepumpe + Kessel) werden noch nicht getrennt ausgewertet.
- Kosten beginnen, sobald ein Preis gewählt ist; frühere Tage werden nicht rückwirkend gerechnet. Feste Kosten stehen getrennt und gehen nicht in „Was wäre wenn“ ein.
- Das Schreiben des virtuellen Raumfühlers verändert die Heizung; nur nach ausdrücklichem Einschalten und auf eigenes Risiko.
- Ein Eintrag je Heizkreis; mehrere Heizkreise brauchen mehrere Einträge.

## Fehlersuche

| Symptom | Ursache und Abhilfe |
|---|---|
| Tagelang „zu wenig Daten“ | Die Lernanzeige nennt, was fehlt (Stunden nach einer Änderung, Nachtstunden je Raum, Kurvendaten). Sensoren brauchen Langzeitstatistik. |
| Reparatur „keine Statistik“ | Dem Sensor fehlt die `state_class`. Anderen Sensor wählen oder die state_class ergänzen. |
| Raum „noch keine Auswertung“ | Bisher weniger als 12 Nachtstunden für diesen Raum (die Nachtzeit steht in den Einstellungen; für eine Empfehlung braucht es 24), oder Werte über der Grenze „ignorieren über“. |
| Hinweis „Kurvenwerte und gemessener Vorlauf weit auseinander“ | Heizkurven-Art und Kurvenwerte in den Einstellungen mit der Regelung vergleichen. |
| Keine Kosten | Unter Reparaturen nach einer Meldung zum Preis sehen. Sonst Preisquelle in den Einstellungen wählen; bei „wie im Energie-Dashboard“ muss dort ein Preis hinterlegt sein: beim Stromnetz (Kessel: Gas, Fernwärme: Wärme). |
| Hinweis „Spreizung niedrig“, obwohl alles passt | Die übliche Spanne hängt von Wärmeerzeuger und Heizflächen ab – beides prüfen. Einzelne Hinweise lassen sich unter Reparaturen ignorieren. |
| Seite nach einem Update leer | Seite neu laden bzw. App schließen und neu öffnen. |
| Reparatur „Schreiben fehlgeschlagen“ | Die Ziel-Entität der Regelung war nicht erreichbar. Es wird alle 5 Minuten erneut versucht; der Schalter stoppt die Automatik. |
| „Beobachtung“, obwohl du nichts bestätigt hast | Die Kurve steht gerade anders als in den ausgewerteten Daten. Nach 12 Stunden zählt der neue Wert als Änderung. |

Diagnose: *Einstellungen → Geräte & Dienste → Heat Curve Advisor → ⋮ → Diagnose herunterladen* (anonymisiert).

## Entfernen

1. Seite → **Einstellungen → 9 · Integration entfernen** (oder ⋮ *Konfigurieren → Integration entfernen …*): auf den Stand vor der Installation zurücksetzen (Vorschau + Bestätigung) oder alles so lassen. Eine eingeschaltete Automatik wird zuerst ausgeschaltet.
2. *Einstellungen → Geräte & Dienste → Heat Curve Advisor → ⋮ → Löschen*.
3. Beim Löschen werden die Ausgangswerte als `heat_curve_advisor_backup_<datum>_<uhrzeit>_<eintrags-id>.json` im Konfigurationsordner gespeichert und in einer Benachrichtigung angezeigt. Das Löschen selbst schreibt nichts Neues in die Heizung (nur wenn die Automatik noch an ist, einmalig ihren Wert beim Stoppen).
4. Optional: das Repository im Marketplace entfernen. Die Kostenstatistik lässt sich unter *Entwicklerwerkzeuge → Statistik* löschen.
