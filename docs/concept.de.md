# Heizkurven-Assistent (Heat Curve Advisor) – Konzept

Status: Historisches Planungsdokument. Maßgeblich ist die [Dokumentation](dokumentation.md).

Abgrenzung: Ähnliche Projekte gibt es (z. B. „Heating Curve Optimizer“, regelt kostenoptimiert; „WDA Sensor“, eigene Heizkurve als Sensor). Der Heizkurven-Assistent **misst und berät** zur vorhandenen Herstellerkurve, herstellerunabhängig – das bietet in dieser Form bisher keins.

## 1. Ziel und Grundsätze

Eine Home-Assistant-Integration, die aus vorhandenen Messdaten erklärt, **wie gut die Heizkurve einer Wärmepumpe zum Haus passt** – und konkret vorschlägt, was man ändern sollte. Was sonst mühsam von Hand ausgewertet wird, soll automatisch und für alle laufen.

- **Herstellerunabhängig:** Der Nutzer wählt nur Entitäten aus (EMS-ESP/Buderus, Vaillant, Daikin, Viessmann, Panasonic, Stiebel, generische Modbus-/MQTT-Sensoren …). Keine herstellerspezifische Logik im Kern.
- **Nur lokale Daten:** Rechnet ausschließlich mit der HA-Langzeitstatistik (recorder, stündliche Mittelwerte/Summen) plus optional einer `weather`-Entität. Keine Cloud, kein eigener Server, keine Telemetrie.
- **Beraten statt schalten:** Standardmäßig wird **nichts** an der Heizung verändert. Ausgabe = Sensoren, Attribute, Reparatur-Hinweise. Einzige Ausnahme: der virtuelle Raumfühler darf in die Heizung schreiben, aber nur nach aktivem Einschalten durch den Nutzer (siehe 3.7).
- **Ehrlich:** Jede Kennzahl mit Datenbasis (Tage, Temperaturbereich) und Güte (R², Streuung). Zu wenig Daten → `unknown` mit Begründung statt geratener Zahl.

## 2. Einrichtung (Config Flow)

Mehrstufiger Assistent in der HA-Oberfläche, später über *Optionen* änderbar.

| Schritt | Eingaben | Pflicht |
|---|---|---|
| 1 Außen | Außentemperatur; gedämpfte Außentemperatur (falls vorhanden, wird bevorzugt); optional `weather`-Entität für Prognose | Außen ja |
| 2 Heizkreis(e) | je Heizkreis: Art der Wärmeübergabe, gemischt ja/nein, Vorlauf-Soll, Vorlauf-Ist, Rücklauf (siehe 2.1); Anlage: optional Verdichter-Status/-Starts | Vorlauf-Soll ja |
| 3 Energie | Messkonzept wählen (siehe 2.2), dann Wärmemenge und Strom Heizen; optional Wärme/Strom Warmwasser, Heizstab (je `total_increasing`) | empfohlen |
| 4 Räume | Raumsensoren, je Raum: Gewicht (0–3), Soll-Temperatur, Flag „Fremdwärme“ (Kaminofen, Südfenster) → nie alleiniger Bezugsraum, nur Info | mind. 1 |
| 5 Heizkurve | aktuelle Parameter als Zahl oder `number`-Entität: Anhebung/Parallelverschiebung, Auslegungstemperatur, Fußpunkt, max. Vorlauf, Heizgrenze; Name der Hersteller-Begriffe frei wählbar | optional |
| 6 Tarif | Strompreis (fest oder Entität) für Kosten-Angaben | optional |

### 2.1 Heizkreise und Wärmeübergabe
Anlagen unterscheiden sich stark – die Integration unterstützt beliebig viele Heizkreise.
- **Aufbau:** Die Integration hat eine **Anlage** (Außentemperatur, Wärme/Strom, WW, Tarif) und darunter **1…n Heizkreise** (in HA als Untereinträge/„Subentries“, einzeln hinzufügbar).
- **Je Heizkreis:** Art der Wärmeübergabe – Heizkörper, Fußbodenheizung, Wand-/Deckenheizung, Gebläsekonvektoren/Heizkörper mit Lüftern, gemischt; ungemischt/gemischt (Mischer); eigene Entitäten (VL-Soll/-Ist, RL, ggf. Mischerstellung, Pumpe); eigene Heizkurven-Parameter; zugeordnete Räume.
- **Was die Art beeinflusst:**
  - Plausible Bereiche und Vorgaben: z. B. Auslegung FBH ~30–40 °C, Heizkörper ~45–55 °C; max. VL-Vorschlag (FBH: Estrichschutz, typ. 40–45 °C).
  - Spreizung: FBH 3–5 K normal, Heizkörper 5–10 K – Hinweise entsprechend.
  - **Trägheit:** FBH reagiert über Stunden bis Tage → längere Auswertefenster, stärkere Dämpfung der Außentemperatur, Raumauswertung mit Zeitversatz; Empfehlungen in kleineren Schritten und mit längerer Wartezeit („erst nach 3–5 Tagen neu bewerten“).
  - Nachtfenster: bei FBH weniger aussagekräftig (Speichermasse) → ganze Tage gewichten.
- **Mehrere Heizkreise:** Wärme-/Stromzähler sind meist nur für die ganze Anlage vorhanden → Gebäudewerte (3.1) auf Anlagenebene, Kurve/Räume/Empfehlung (3.2–3.4) je Heizkreis. Die Wärmepumpe liefert die Temperatur für den **höchsten** Bedarf; Hinweis, wenn ein Heizkreis (z. B. Heizkörper) die Vorlauftemperatur und damit die Arbeitszahl für alle anderen hochtreibt.
- Optional: Pufferspeicher/hydraulische Weiche (Puffer-Temperatur), damit die Spreizung richtig gedeutet wird.

### 2.2 Messkonzept (Strom und Wärme)
Strom- und Wärmewerte kommen je nach Haus aus sehr unterschiedlichen Quellen – falsche Zuordnung macht Arbeitszahl und Kosten wertlos. Deshalb fragt die Einrichtung **woher** die Werte stammen:
- **Strom Wärmepumpe – Quellen:**
  - eigener WP-Zähler (WP-Tarif) mit Lesekopf/Datenlogger (z. B. Tibber Pulse, IR-Lesekopf am WP-Zähler);
  - Unterzähler/Messgerät nur für die WP (z. B. Shelly 3EM, Modbus-Zähler);
  - **Kaskade:** WP-Zähler hängt hinter dem Hauszähler → WP direkt nutzen, Haushalt = Haus − WP (nur für Kosten relevant);
  - interner Wert der Wärmepumpe (z. B. EMS-ESP) – oft berechnet/geschätzt;
  - nur Hauszähler oder Wechselrichter-/Speicher-Hausverbrauch → **für die WP nicht geeignet**; Hinweis, dass Arbeitszahl dann nicht ermittelt wird (Gebäude- und Kurvenanalyse funktionieren trotzdem).
- **Was hängt am WP-Zähler?** Checkliste: Außeneinheit, Inneneinheit/Regler, Heizstab/elektrische Zusatzheizung, Umwälzpumpen, Zirkulationspumpe. Fehlende Teile (z. B. Heizstab separat) als eigene Entität ergänzbar.
- **Kombinieren:** externer Zähler für die Gesamtmenge + interne Werte der WP nur für die Aufteilung Heizen/Warmwasser.
- **Wärme – Quellen:** Wärmemengenzähler (genau) oder interner WP-Wert (aus Durchfluss × Spreizung, bei kleiner Spreizung ungenau) → Güte wird mit angezeigt.
- **Abgleich und Plausibilität:** Weichen interner und externer Strom dauerhaft > 10 % ab, gibt es einen Hinweis (mit Korrekturfaktor als Vorschlag). Arbeitszahl < 1 oder > 7 über einen Tag → Hinweis „Messkonzept prüfen“. Zählertausch/Rücksprünge werden erkannt.
- **Strompreis je Zähler** – drei Wege, frei wählbar:
  1. **Aus dem Energie-Dashboard übernehmen** (Vorschlag in der Einrichtung): Ist der Zähler dort als Netzbezug mit Preis eingetragen (fester Preis, Preis-Entität oder Kosten-Statistik), wird das angeboten und nach Bestätigung genutzt. Änderungen im Energie-Dashboard wirken automatisch mit.
  2. **Eigener fester Preis** in ct/kWh, optional Grundpreis je Monat und **HT/NT-Zeiten** (WP-Tarife mit Sperr-/Niedertarifzeiten).
  3. **Preis-Entität** für dynamische Tarife (z. B. Tibber, aWATTar, EPEX-Integrationen) → Kosten stundengenau.
  Optional PV-Eigenverbrauch (Anteil aus Wechselrichter) für einen Mischpreis. Preise fließen nur in die Kostenangaben, nie in die Arbeitszahl.
  Technischer Hinweis: Das Energie-Dashboard hat keine offizielle Schnittstelle für Integrationen; das Auslesen wird gekapselt und fällt bei Änderungen in HA sauber auf Weg 2/3 zurück (mit Reparatur-Hinweis).
- Jede Kennzahl nennt ihre **Datengüte** (gemessen / intern / geschätzt).

### 2.3 Automatische Vorschläge (Entitäten-Suche)
Ziel: Ein normaler Nutzer soll nicht 15 Entitäten einzeln suchen müssen. Ohne KI, nur mit festen Regeln, lokal:
- **Hersteller-Profile** (JSON-Dateien im Repo, von der Community erweiterbar): bekannte Entitäts-Muster je Integration, z. B. EMS-ESP `boiler_curflowtemp`/`thermostat_hc1_targetflowtemp`, Panasonic HeishaMon, Vaillant myPyllant/eBUS, Daikin Onecta, Viessmann ViCare. Die Integration erkennt, welche davon installiert sind.
- **Allgemeine Regeln** für alles andere: Geräteklasse (Temperatur, Energie), Einheit, `state_class`, Schlüsselwörter im Namen (de/en: „Vorlauf/flow“, „Rücklauf/return“, „außen/outdoor“, „gedämpft/damped“ …), zugehöriges Gerät, Bereich (Raum).
- **Plausibilitätsprüfung** mit der Statistik: z. B. Vorlauf > Rücklauf im Betrieb, Außentemperatur passt zur Wetter-Entität, Wärmemenge steigt nur bei laufender Wärmepumpe.
- **Ergebnis je Feld:**
  - ein klarer Treffer → **vorausgefüllt**, Nutzer bestätigt;
  - unklar → **2–4 Kandidaten** mit Name, aktuellem Wert und Gerät zur Auswahl;
  - nichts gefunden → normale Entitäts-Auswahl.
  Nichts wird ohne Bestätigung übernommen.
- **Räume:** alle Temperatursensoren mit Bereichszuordnung (ohne Außen-/Heizungsfühler) werden vorgeschlagen und sind vorausgewählt; Nutzer wählt ab und setzt „Fremdwärme“ (Kaminofen). Bei mehreren Sensoren pro Raum wird ein kalibrierter bevorzugt.
- **Heizkurven-Parameter:** aus dem Profil vorgeschlagen (z. B. EMS-ESP `number.thermostat_hc1_offsettemp`), sonst Zahleneingabe.
- Die Suche ist auch später im Options Flow aufrufbar („Erneut suchen“), z. B. nach neuen Sensoren.

Validierung im Flow: Einheiten (°C, kWh), `state_class` vorhanden, Statistik existiert mit ≥ 7 Tagen Daten (sonst Warnung, nicht Abbruch).

## 3. Funktionen und Sensoren

### 3.1 Gebäude
- **Wärmeverlust (kW/K)** und **Heizgrenze (°C)**: Regression Tageswärme (Heizen) gegen Tagesmittel Außentemperatur, nur Heiztage. Ohne Wärmezähler: Ersatz über Strom × geschätzte Arbeitszahl (als „ungenau“ markiert).
- **Heizlast bei −10 / −15 / −20 °C** (kW), dazu Vergleich mit Geräteleistung, falls angegeben.
- Referenzanlage (anonym, Testfall): ~0,25 kW/K, Heizgrenze ~18 °C, −10 °C ≈ 7,1 kW.

### 3.2 Gemessene Heizkurve
- Vorlauf-Soll gegen (gedämpfte) Außentemperatur → Gerade/Kurve mit Steigung, Achsenabschnitt, R².
- Vergleich mit eingestellten Parametern; Punkt, an dem max. Vorlauf erreicht wird.
- Referenzanlage: VL ≈ 48,5 − 0,9·T.

### 3.3 Räume
- Nur Nachtstunden (Standard 23–06 Uhr, einstellbar), damit Sonne, Kochen, Personen herausfallen.
- Je Raum: Steigung Raumtemp. gegen Außentemp. (K/K) und Abstand zur Soll-Temperatur bei Kälte.
- **Engpassraum** = Raum mit größter erwarteter Unterschreitung bei −10 °C; Räume mit „Fremdwärme“ werden ausgewiesen, aber nicht als alleiniger Engpass gewertet.
- Referenzanlage: typische Räume fallen nachts ~0,2 K je K kälter draußen.

### 3.4 Empfehlung
- **Parallel (Anhebung)** wenn alle Räume bei jeder Außentemperatur gleich viel fehlt/zu viel ist; **steiler (Auslegung)** wenn Räume erst bei Kälte zurückfallen (Steigung > Schwelle).
- Konkreter Vorschlag in Herstellerbegriffen („Anhebung +1 K“ / „Auslegung 55 → 57 °C“), mit Begründung und **Mehr-/Minderkosten in %** (Faustregel ~2,5 % je K Vorlauf, besser: aus eigener Arbeitszahl-Kurve).
- Wird nie automatisch umgesetzt.

### 3.5 Effizienz
- **Arbeitszahl gegen Außentemperatur** (Tageswerte, Heizen getrennt von WW); Referenz ≈ 2,4 bei 0 °C, +4 % je K.
- **Takten:** Starts je Tag/Stunde, mittlere Laufzeit (falls Status-Entität).
- **Spreizung** VL−RL im Betrieb; Hinweis bei dauerhaft < 4 K oder > 8 K. Referenz: ~3 K.
- **WW-Anteil** an Wärme und Strom.

### 3.6 Frost-Vorschau
- Aus `weather`-Prognose (tägl./stündl.): erwarteter Vorlauf, Heizlast, Strombedarf, Kosten für die nächsten Tage; Warnung, wenn max. Vorlauf oder Geräteleistung erreicht wird oder der Engpassraum unter Soll fällt.

### 3.7 Virtueller Raumfühler (optional)
- Sensor = Median der ausgewählten Räume, Ausreißer verwerfen (z. B. > 24 °C oder > X K über Median → Kaminofen, Sonne), Mindestanzahl gültiger Räume, sonst `unavailable`.
- Standard: nur Sensor; Nutzer kann ihn selbst für Raumeinfluss verwenden.
- **Optional „In Heizung schreiben“** (z. B. EMS-ESP `number.thermostat_hc1_remotetemp`): ab Werk aus. Einschalten nur im Options Flow mit Pflicht-Häkchen und Warntext, Entwurf:
  > „Mit dieser Funktion schreibt der Heizkurven-Assistent Werte in deine Heizungsregelung. Falsche oder fehlende Werte können dazu führen, dass Räume auskühlen oder überheizen, die Anlage häufiger taktet oder Bauteile (z. B. Verdichter, Pumpe, Heizstab) stärker belastet werden. Du aktivierst die Funktion freiwillig, auf eigenes Risiko und ohne Gewähr. Die Entwickler haften nicht für Schäden an Heizung, Gebäude oder sonstigen Komponenten oder für Mehrkosten. Prüfe die Funktion anfangs regelmäßig und schalte sie bei Auffälligkeiten ab.“
- Sicherungen: Grenzwerte (z. B. 15–26 °C), Wert nur bei mind. N gültigen Räumen, sonst letzter Wert für max. X min, danach Schreiben stoppen + Reparatur-Hinweis; Schreib-Takt höchstens alle 5 min; Schalter zum sofortigen Abschalten.

### 3.8 Kalibrier-Helfer (optional)
- Ablauf: Referenzthermometer neben Sensor legen, über Zeitraum Werte eingeben (Service/Button + Zahl) → Offset mit Streuung und Empfehlung (z. B. für HA-Kalibrier-Funktionen/Hue-Offset).

### 3.9 Hinweise als Reparaturen (Repairs)
Beispiele: „Zu wenig Daten“, „Spreizung dauerhaft < 4 K“, „Max. Vorlauf wird bei −8 °C erreicht“, „Raum X wird bei Frost zu kalt“, „Heizkurve höher als nötig – mögliche Einsparung ~Y %“. Abschaltbar je Hinweis.

### 3.10 Datenspende (optional, Phase 4)
Ziel: über die Zeit eine offene Datenbank vieler Anlagen, um Empfehlungen je Anlagentyp feiner abzustimmen.
- **Nur auf Wunsch:** Button „Datenspende erstellen“ erzeugt eine Datei, die der Nutzer **vor dem Hochladen vollständig ansieht**.
- **Inhalt:** nur Tageswerte (Außentemp., Wärme, Strom, VL-Soll/Ist, RL, Räume als „Raum 1…n“), Ergebnisse (kW/K, Heizgrenze, Kurve), freiwillige Angaben (Hersteller/Modell, Kältemittel, Baujahr-Klasse, Heizkörper/FBH, Klimazone grob). **Keine** Entitäts-IDs, Namen, Pfade, IP, URL, Standort genauer als Klimazone, Datum nur relativ (Tag 1…n) plus Monat.
- **Hochladen ohne eigenen Server (keine Cloud):** über ein GitHub-Formular (Issue-Vorlage) in ein separates Daten-Repo; ein GitHub-Action prüft das Format und legt die Datei ab. Hinweis: wer per GitHub hochlädt, ist über sein GitHub-Konto erkennbar – alternativ Upload durch einen Betreuer.
- Daten-Lizenz offen (z. B. CC BY 4.0 oder CC0); Löschung auf Wunsch zusagen. Vor Start rechtlich (DSGVO) kurz prüfen.
- Ein automatischer Upload aus HA heraus ist zunächst **nicht** vorgesehen (widerspricht „keine Cloud“, bräuchte Server und Betrieb).
- **Optional Phase 5 – automatische Datenspende:** 3–6 Monate nach Start der manuellen Spende neu abwägen, ob es sich lohnt (Anzahl Spender). Skizze: einmalige Zustimmung mit Vorschau, monatlicher Versand, zufällige Installations-ID für Widerruf/Löschung; kleine Annahmestelle (z. B. Cloudflare Worker, Spam-/Formatprüfung). Aufwand ca. 1–2 Tage Integration + 2–3 Tage Annahmestelle + laufender Betrieb. Knackpunkt DSGVO: IP-Adressen → Datenschutzerklärung mit namentlich Verantwortlichem (Konflikt mit Anonymität des Betreibers; Lösung z. B. Verein/Mitbetreiber).

### 3.11 Gelieferte Entitäten (Entwurf)
`sensor.*_waermeverlust` (kW/K), `*_heizgrenze` (°C), `*_heizlast_m10/m15/m20` (kW), `*_kurve_steigung`, `*_kurve_vl_bei_0`, `*_engpassraum` (Text), `*_empfehlung` (Text + Attribute), `*_arbeitszahl_bei_0`, `*_spreizung`, `*_ww_anteil`, `*_frost_vorschau` (Attribute je Tag), `*_virtueller_raumfuehler` (°C); Diagnose-Sensoren für Datenbasis/R². Rechenintervall standardmäßig 1× pro Stunde (Statistik), Button „Jetzt neu berechnen“.

### 3.12 Grundlagen für richtige Ergebnisse (Pflicht, MVP)
1. **Heizkurven-Modelle je Hersteller:** intern ein einheitliches Modell (VL als Funktion der Außentemperatur), Übersetzung in die Begriffe des Herstellers: Buderus/Bosch (Auslegung, Fußpunkt, Anhebung), Viessmann (Neigung, Niveau), Vaillant (Kurvenzahl), Daikin/Panasonic (Stützpunkte), generisch (2–4 Punkte). Teil der Hersteller-Profile; Empfehlungen immer in diesen Begriffen.
2. **Störzeiten herausfiltern:** Warmwasser-Ladung, Abtauen, EVU-Sperre, Heizstab-Betrieb, Ausfälle/Datenlücken, Abwesenheit/Urlaub (optional Entität), Kaminofen an (optional Entität oder Erkennung am Raumanstieg), Fenster offen (optional Fensterkontakte). Jeweils über optionale Status-Entitäten, sonst Erkennung aus Daten (z. B. VL-Sprung + WW-Energie).
3. **Vorher/Nachher bei Änderungen** (umgesetzt in 0.1: Änderung zählt erst, wenn der Wert 12 h bleibt; kürzere Anhebungen durch Automationen werden aus der Auswertung genommen; nach einer Änderung keine Empfehlung, bis 72 verwertbare Stunden vorliegen; optionales Startdatum „Daten verwenden ab“): Änderungen der Kurven-Parameter werden erkannt (Entität) oder per Button gemeldet → Änderungsprotokoll, Auswertung in Abschnitten; nach einer Änderung Wartezeit (Heizkörper ~2 Tage, FBH ~5 Tage) bis zur nächsten Empfehlung.
4. **Sicherheitsgrenzen:** nie über max. VL des Geräts bzw. FBH-Grenze, Schrittweite begrenzt (z. B. ±1 K Anhebung / ±2 K Auslegung), keine Empfehlung bei schlechter Datengüte.
5. **Sonne:** sonnige Stunden/Tage über PV-Ertrag, Strahlungssensor oder Sonnenstand+Wetter erkennen und für Raumauswertung abwerten.
6. **„Erst Ventile, dann Kurve“:** ist nur ein Raum zu kalt, Empfehlung zuerst raumbezogen (Ventil öffnen, Heizkörper-Lüfter, Heizkörper größer), Kurve nur wenn mehrere Räume betroffen.
7. **Voraussetzungen prüfen:** Sensoren brauchen `state_class` (sonst keine Langzeitstatistik) → Hinweis mit Anleitung; neue Sensoren ohne Verlauf → Lernphase anzeigen.

### 3.14 Ausgangswerte und Notfall-Rückfall (MVP)
- **Einmal automatisch nach der Installation** speichert die Integration die Einstellungen der Regelung: alle Heizkurven-Parameter sowie alle Einstellungs-Entitäten (number/select) der Geräte, zu denen die gewählten Heizungs-Entitäten gehören (z. B. komplettes EMS-ESP-Thermostat und -Kessel).
- **Nie automatisch überschrieben.** Waren Werte beim ersten Mal nicht verfügbar (z. B. MQTT noch nicht verbunden), werden nur diese später ergänzt. Gespeichert in `.storage` → auch in jeder HA-Sicherung enthalten.
- **Ansehen:** Diagnose-Sensor „Ausgangswerte gespeichert“ (Zeitpunkt, Werte als Attribute) und Menüpunkt „Ausgangswerte“.
- **Neu speichern** nur bewusst im Menü mit Bestätigung.
- **Wiederherstellen** im Menü: zeigt vorher genau, welche Werte sich ändern (alt → Ausgangswert) und was nicht geht (nicht verfügbar, außerhalb des Bereichs, Option fehlt); schreibt erst nach Bestätigung mit Warnhinweis. Die Werte unmittelbar davor werden gesichert, eine Beobachtungsphase startet.
- Grenze: Gesichert werden kann nur, was in HA als Entität vorhanden ist – Hinweis, Einstellungen nur am Regler zusätzlich zu notieren.

### 3.13 Später / nice to have (Phase 4+)
- Bericht für den Heizungsbauer (PDF/CSV): Heizlast, Kurve, Engpassräume, Arbeitszahl.
- Heizgrenze/Sommerbetrieb-Empfehlung.
- Bewertung Nachtabsenkung (lohnt sich ja/nein).
- Heizstab/Bivalenzpunkt: ab wann, was kostet es.
- Push-Benachrichtigungen (notify) zusätzlich zu Repairs.
- Kühlbetrieb: bewusst nicht enthalten.

## 3a. Oberfläche – einladend statt Zahlenwüste

Die Sensoren sind die Basis; erlebbar wird es über eine **eigene Seite in der HA-Seitenleiste** („Heizkurven-Assistent“, offizielle Panel-Schnittstelle, wird mit der Integration installiert) plus eine kompakte **Dashboard-Karte**.

- **Startseite „Dein Haus“:** schematisches Haus (keine Fotos) mit Räumen als Farbflächen (kalt blau → warm orange), Engpassraum pulsiert leicht, Kaminofen-Raum mit Symbol. Darunter 3 große Kacheln: Wärmeverlust, Heizlast bei −10 °C, Arbeitszahl – jeweils mit Ampel und Einordnung („besser als ein typischer Altbau“).
- **Interaktive Heizkurve:** Messpunkte als animierte Punktwolke (Farbe = Tageszeit/Raumtemperatur), eingestellte und gemessene Kurve darüber, max. Vorlauf als Linie. **Schieberegler „Was wäre wenn“** für Anhebung/Auslegung: Kurve, erwartete Raumtemperaturen und Kosten-% ändern sich live – reine Vorschau, schreibt nichts.
- **Empfehlungskarte:** eine klare Aussage („Kurve um 1 K anheben“), Symbol, Kosten-/Komfort-Wirkung, ausklappbar „Warum?“ mit Grafik; Button „Erledigt – ich habe es eingestellt“ startet eine Beobachtungsphase mit Fortschrittsring.
- **Frost-Vorschau:** Wetterband der nächsten Tage mit erwarteter Vorlauftemperatur, Heizlast und Kosten pro Tag; Warnsymbol, wenn eine Grenze erreicht wird.
- **Effizienz:** Arbeitszahl über Außentemperatur als Kurve mit „Du bist hier“-Marker; Takten und Spreizung als kleine Messuhren.
- **Einstieg/Lernphase:** freundlicher Fortschritt („Noch 4 Tage Daten, dann erste Empfehlung“), Erfolge („Erste Frostnacht ausgewertet“).
- **Gestaltung:** passt sich HA-Theme hell/dunkel an, Handy und Desktop, sanfte Animationen (abschaltbar, respektiert „Bewegung reduzieren“), Farben nie die einzige Information (Barrierefreiheit), Texte de/en.
- Vor dem Bau: **klickbarer Design-Entwurf** zur Abstimmung.

### 3a.1 Sprache, Einheiten und Formate
- **Sprache folgt automatisch Home Assistant** (Sprache im Benutzerprofil, je Nutzer verschieden möglich) – für Einrichtung, Entitätsnamen, Reparatur-Hinweise (offizielles Übersetzungssystem `translations/<sprache>.json`) und die eigene Seitenleisten-Seite (liest die HA-Sprache, eigene Sprachdateien).
- **Start:** Deutsch und Englisch; Englisch als Rückfall für fehlende Texte. Weitere Sprachen (z. B. Niederländisch, Französisch, Polnisch, Skandinavisch – starke Wärmepumpen-Märkte) per Beitrag aus der Community: eine Datei je Sprache, Anleitung in CONTRIBUTING.
- **Einheiten folgen dem HA-Einheitensystem:** °C oder °F, kWh; intern wird immer in °C gerechnet. Heizkurven-Werte (K/K) und Empfehlungen werden passend umgerechnet.
- **Zahlen- und Datumsformat** nach HA-Einstellung (Komma/Punkt, 24h/12h).
- Hersteller-Begriffe der Heizkurve (z. B. „Auslegung/Anhebung“, „Neigung/Niveau“) stehen in den Hersteller-Profilen je Sprache.
- Texte in Code und Oberfläche nie fest verdrahtet, damit jede Sprache vollständig möglich ist.

## 4. Architektur

- **Custom Integration** `custom_components/heat_curve_advisor/`, Python, async.
- `DataUpdateCoordinator` holt Statistik per recorder-API (`statistics_during_period`, stündlich, im Executor), Rechnen in reinem Python-Modul **ohne HA-Abhängigkeit** (`analysis/`) → gut testbar, ohne numpy (einfache lineare Regression reicht; sonst Abhängigkeit prüfen).
- Config Flow + Options Flow, Entity-Selektoren, `translations/de.json` + `en.json`, Diagnose-Download (`diagnostics.py`, ohne Entitätsnamen-Werte, die privat sein könnten → anonymisiert).
- Tests mit `pytest-homeassistant-custom-component`; Analyse-Tests mit anonymisierten Referenzdaten einer Referenzanlage (Ergebnisse oben als Soll-Werte). Im Repo **kein** Bezug zur Herkunft: keine Namen, Pfade, Links, IPs, URLs, Entitäts-IDs der Referenzanlage.
- HACS-tauglich: `hacs.json`, `manifest.json` (Version, `iot_class: calculated`, Codeowner), GitHub Actions: hassfest, HACS-Validierung, pytest, ruff.
- Mehrsprachigkeit (3a.1): HA-Übersetzungssystem für Backend, eigene Sprachdateien fürs Frontend nach `hass.language`, Einheiten über `hass.config.units`.
- Oberfläche (3a): Frontend in TypeScript/Lit (wie HA selbst), gebündelt in der Integration; Seitenleisten-Panel über `panel_custom`, Karte wird mit ausgeliefert. Daten per WebSocket-Befehlen der Integration (keine Extra-Abfragen der Datenbank im Browser).

## 5. Fahrplan

| Phase | Inhalt | Ziel |
|---|---|---|
| 0 Konzept | dieses Dokument | freigegeben |
| 1 MVP (öffentlich, Beta) | Config Flow, Gebäude (3.1), Kurve (3.2), Räume (3.3), **Empfehlung (3.4)**, Grundlagen 3.12 Nr. 1–4 + 7, Ausgangswerte/Notfall-Rückfall (3.14), virtueller Raumfühler (3.7, Schreiben nur mit Freischaltung), Tests mit Referenzdaten | läuft auf der Referenzanlage über HACS (benutzerdefiniertes Repo) |
| 2 Beratung + Oberfläche | Effizienz (3.5), Repairs (3.9), Sonne + Ventil-vor-Kurve (3.12 Nr. 5–6), Seitenleisten-Panel mit Haus, interaktiver Heizkurve inkl. „Was wäre wenn“, Empfehlungskarte (3a; Design-Entwurf vorab) | Ergebnis deckt sich mit der Handanalyse der Referenzanlage |
| 3 Bekannt machen | Doku de/en, Beispiele je Hersteller, Vorlagen für Fehlermeldungen/Hersteller-Profile, Hinweis „Hobby-Projekt, Antworten können dauern“, Antrag HACS-Standardkatalog, Forum-Beitrag | erste Fremdnutzer |
| 4 Ausbau | Frost-Vorschau (3.6), Kalibrier-Helfer (3.8), manuelle Datenspende (3.10), restliche Oberfläche (Frost-Band, Effizienz-Ansicht, Lernphase), Feedback anderer Hersteller | — |
| 5 optional | automatische Datenspende (3.10) – Entscheidung 3–6 Monate nach Start Phase 4 | nur wenn genug Spender |

## 6. Entscheidungen

1. **Name:** „Heizkurven-Assistent“ / „Heat Curve Advisor“, Domain `heat_curve_advisor`.
2. **Repo:** direkt öffentlich, klar als **Beta – Nutzung auf eigene Gefahr** gekennzeichnet (README, Release-Kennzeichnung „pre-release“, Hinweis im Config Flow). **Lizenz: GPL-3.0** (Kopien müssen offen bleiben, gleiche Lizenz, Urheber nennen).
3. **Empfehlung** gehört ins MVP.
4. **Schreiben des virtuellen Raumfühlers** erlaubt, nur nach aktivem Einschalten mit Haftungs-/Risikohinweis (3.7).
5. **Testdaten** aus der Referenzanlage erlaubt, vollständig anonymisiert (4.).
6. **Datenspende** gewünscht → als Phase 4 aufgenommen (3.10).
