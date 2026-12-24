// Heat Curve Advisor – sidebar panel (no build step, no external libraries).
// Reads data via the websocket command "heat_curve_advisor/data". The only
// action is pressing the integration's own "I changed the curve" button.
// Admins also get a settings tab (hca-settings.js).

// Load the settings module with the same version query as this file, so a
// browser never combines a new panel with a cached old settings file.
const { HcaSettings, SETTINGS_CSS } = await import(`./hca-settings.js${new URL(import.meta.url).search}`);

const TXT = {
  de: {
    title: "Heizkurven-Assistent",
    advice: "Beratung – du stellst selbst ein",
    adviceSub: "Der Assistent schlägt vor, an der Heizung ändert er nichts.",
    auto: "Automatik – schreibt die Raumtemperatur selbst",
    autoSub: "Der virtuelle Raumfühler wird alle 5 Minuten an die Regelung gesendet. Abschalten jederzeit über den Schalter.",
    autoPause: "Automatik pausiert – zu wenige Raumwerte",
    autoPauseSub: "Weniger als zwei gewählte Räume melden gerade einen plausiblen Wert. Bis dahin wird keine Raumtemperatur geschrieben.",
    autoOff: "Automatik eingerichtet, aber ausgeschaltet",
    autoOffSub: "Es wird nichts geschrieben, bis du den Schalter wieder einschaltest.",
    learning: "Lernphase",
    learnTitle: "Ich sammle noch Daten",
    settleTitle: "Deine Räume pendeln sich auf deine Änderung ein",
    phaseSettle: "Räume pendeln sich ein bis {d}",
    phaseCollect: "Daten sammeln: {h} von {n} Stunden",
    eta: "Erste Empfehlung voraussichtlich ab {d}",
    settleHint: "Nach deiner Änderung an der Heizkurve brauchen Wände und Räume etwa {n} Tage, bis sie sich auf die neue Vorlauftemperatur eingependelt haben. Der Assistent ändert dabei nichts – er wartet nur ab und wertet diese Zeit nicht aus. Danach sammelt er {h} verwertbare Stunden; Warmwasser- und Abtau-Stunden zählen nicht.",
    learnSince: "seit {d}",
    hoursOf: "{h} von {n} Stunden",
    learnHint: "Nach einer Änderung wartet der Assistent, bis genug Stunden mit der neuen Einstellung vorliegen. Kalte Nächte helfen.",
    waitRooms: "Kein Raum lässt sich auswerten", waitCurve: "Heizkurve noch zu ungenau",
    waitTitle: "Stunden gesammelt – es fehlen noch passende Nächte",
    blocked: { rooms: "Für die Räume braucht es mindestens 24 Nachtstunden je Raum (die Nachtzeit steht in den Einstellungen).{r} Die erste Empfehlung kommt, sobald genug Nächte da sind.", range: " Die bisherigen Nächte lagen bei {a} bis {b} °C.", no_rooms: "Kein Raum lässt sich auswerten: Alle gewählten Fühler sind zu warm (Ofen, Sonne, Fühler am Gerät?), unbeheizt oder ohne Gewicht. Bitte die Räume in den Einstellungen prüfen.", curve: "Die gemessene Heizkurve ist noch zu ungenau (zu wenige oder zu ähnliche Heizstunden). Die erste Empfehlung kommt nach weiteren Heizstunden." },
    sure: "Schon sicher: Dein Haus verliert {h} kW je Grad Unterschied, bei −10 °C brauchst du etwa {l} kW.",
    rec: "Empfehlung",
    ok: "Kurve passt",
    okTextDist: "Im Mittel liegen deine Räume im Ziel – die Kurve passt. Einzelne Räume weichen aber ab:",
    distTitle: "Verteilung prüfen",
    distText: "Manche Räume sind zu kühl, andere zu warm. Das liegt nicht an der Kurve, sondern an der Verteilung: Ventil-Voreinstellung bzw. Thermostatkopf in den kühlen Räumen etwas öffnen, in den warmen etwas schließen. Danach ein paar Tage beobachten.",
    distCool: "zu kühl", distWarm: "zu warm",
    okText: "Deine Räume liegen bei den gemessenen Außentemperaturen im Ziel. Nichts zu tun.",
    observing: "Beobachtung nach Änderung",
    pendingText: "Die Kurve ist gerade anders eingestellt als in den ausgewerteten Daten (kürzlich geändert oder vorübergehend verstellt). Bleibt der Wert 12 Stunden, beginnt eine neue Beobachtung.",
    flowLimit: "Max. Vorlauf erreicht",
    flowLimitText: "Die Räume sind zu kühl, aber die Kurve ist schon am eingestellten max. Vorlauf. Erst Ventile, Heizkörper und hydraulischen Abgleich prüfen. Den max. Vorlauf nur erhöhen, wenn die Anlage dafür ausgelegt ist.",
    observingText: "Du hast die Kurve kürzlich geändert. Der Assistent beobachtet die Wirkung, bevor er wieder etwas empfiehlt.",
    insufficient: "Noch zu wenig Daten",
    roomLevel: "Einzelnen Raum prüfen",
    roomText: "Nur „{r}“ ist zu kühl. Erst dort das Ventil weiter öffnen oder den Heizkörper prüfen – die Kurve bleibt.",
    roomWarmTitle: "Einzelne Räume zu warm",
    roomWarmText: "Wärmer als gewünscht: {r}. Eine niedrigere Kurve würde andere Räume zu kühl machen. Besser dort das Ventil oder den Thermostatkopf weiter schließen – die Kurve bleibt.",
    coolTitle: "Zu kühle Räume",
    coolText: "Diese Räume liegen mehr als 0,5 K unter deinem Wunsch. Dort Ventil bzw. Thermostatkopf weiter öffnen oder den Heizkörper prüfen.",
    mismatch: "Achtung: Die eingestellten Kurvenwerte und der gemessene Vorlauf liegen weit auseinander. Bitte Heizkurven-Art und Werte in den Einstellungen prüfen.",
    starting: "Der Heizkurven-Assistent startet gerade oder konnte nicht geladen werden. Diese Seite versucht es gleich noch einmal; bleibt es dabei, siehe Einstellungen → Geräte & Dienste.",
    tooWarmData: "zu warm für die Auswertung (Ofen, Sonne, Fühler?)",
    parallel: "Kurve parallel verschieben",
    steeper: "Kurve steiler stellen",
    flatter: "Kurve flacher stellen",
    tooCold: "Die Räume sind im Mittel zu kühl.",
    slopeOff: "Die Abweichung der Räume ändert sich mit der Außentemperatur – hier passt die Neigung nicht.",
    mixed: "Bei einem Teil der Außentemperaturen sind die Räume zu kühl, bei einem anderen zu warm.",
    tooWarm: "Die Räume sind im Mittel wärmer als nötig – hier lässt sich sparen.",
    stays: "bleibt",
    atCold: "Vorlauf bei −10 °C", atWarm: "bei +5 °C", costs: "Heizkosten",
    why: "Warum?",
    reasons: {
      too_cold: "Die Räume liegen unter deinen Wunschtemperaturen.",
      too_warm: "Die Räume liegen über deinen Wunschtemperaturen.",
      slope: "Die Abweichung der Räume ist bei Kälte anders als bei mildem Wetter – das ändert die Neigung.",
      mixed: "Bei Kälte und bei mildem Wetter weichen die Räume in verschiedene Richtungen ab – das ändert die Neigung.",
      step_limited: "Die Änderung ist auf einen sicheren Schritt begrenzt.",
      max_flow: "Begrenzt: Mehr lässt der max. Vorlauf bei −10 °C nicht zu.",
      extrapolated: "Für sehr kalte Tage hochgerechnet – nach Frostnächten genauer.",
      outdoor_range_small: "Bisher nur Nächte mit ähnlicher Außentemperatur – deshalb nur parallel verschieben. Ob die Kurve steiler oder flacher muss, zeigt sich nach kälteren Nächten.",
      distribution: "Räume weichen in beide Richtungen ab – siehe „Verteilung prüfen“.",
      below_step: "Kein einzelner Einstellschritt bringt die Räume spürbar näher ans Ziel.",
    },
    done: "Erledigt – ich habe es eingestellt",
    show: "Im Diagramm zeigen",
    pressed: "Gemerkt. Die Beobachtung beginnt.",
    adminOnly: "Die Kurvenwerte sind von Hand eingetragen. Bestätigen kann das nur ein Administrator.",
    outdated: "Die Empfehlung hat sich inzwischen geändert. Bitte die neuen Werte ansehen.",
    typedHint: "Eingetippte Kurvenwerte übernimmt die Seite dabei in die Einstellungen. Hast du etwas anderes eingestellt, trage es dort selbst ein.",
    paramLimit: "Regler am Anschlag",
    paramLimitText: "Die Räume weichen vom Ziel ab, aber die Kurvenwerte sind am Ende des Bereichs, den die Regelung zulässt. Stimmen die Werte in den Einstellungen? Sonst Ventile, Heizkörper und Fußpunkt prüfen.",
    okStep: "Keine Änderung sinnvoll",
    okTextStep: "Die Räume liegen nicht genau am Ziel, aber kein einzelner Schritt an der Kurve bringt sie spürbar näher heran.",
    discardAsk: "Ungespeicherte Einstellungen verwerfen?",
    curve: "Deine Heizkurve",
    now: "Außen {t} °C · Vorlauf-Soll {v} °C",
    set: "eingestellt", measured: "gemessen", before: "vor der Änderung", whatIf: "Was wäre wenn", maxFlow: "max. Vorlauf",
    whatIfIdle: "Ziehe an den Reglern: Die gestrichelte Linie zeigt, was eine Änderung bewirken würde – an der Heizung ändert sich dadurch nichts.",
    whatIfText: "Was wäre wenn: Vorlauf bei −10 °C {c} K, bei +5 °C {w} K, Heizkosten ≈ {p} %{eur}. Nur eine Vorschau.",
    whatIfEur: " (≈ {d}/Tag, ≈ {m}/Monat bei Wetter wie in den letzten 7 Tagen)",
    perMonth: "≈ {m}/Monat",
    kosten: "Energie & Kosten", now2: "Jetzt", today: "Heute", costToday: "Kosten heute", avgPrice: "Ø Preis 7 Tage",
    nowSub: "{p}/h", gridShare: "Netzanteil zuletzt {g} %", gridRest: " · Rest PV/Akku", heatDhw: "Heizen {h} · Warmwasser {w}", until: "bis {t} Uhr",
    fixedPerDay: "+ {f} feste Kosten/Tag", perKwh: "je kWh nach PV/Akku-Anteil", noPrice: "Für Kosten in den Einstellungen einen Preis wählen.", noMeter: "Für Kosten in den Einstellungen auch den Energiezähler der Heizung auswählen.",
    curveUnread: "Eine Entität der Heizkurve liefert gerade keinen Wert. Deshalb hier nur die gewünschte Änderung, ohne konkrete Einstellwerte.",
    costsFrom: "Kosten werden seit {d} stündlich festgeschrieben – ein späterer Preiswechsel ändert sie nicht.",
    reset: "Zurücksetzen",
    noModel: "Für die Regler die Heizkurven-Art in den Einstellungen der Integration wählen.",
    cold: "kalt", mild: "mild",
    rooms: "Räume in kalten Nächten",
    legCool: "kühler als gewünscht", legComfort: "Wohlfühlbereich (±0,5 K um deinen Wunsch)", legWarm: "wärmer als gewünscht",
    wish: "Wunsch {s} °C", bottleneck: "Engpass", extraHeat: "Fremdwärme", noData: "noch keine Auswertung",
    house: "Dein Haus", houseRough: "Noch grob: Die Werte werden mit mehr kalten Tagen genauer.", houseEst: "Aus dem Energieverbrauch geschätzt, nicht mit einem Wärmemengenzähler gemessen.", entry: "Heizkreis", progress: "Fortschritt",
    heatLoss: "Wärmeverlust je Grad Unterschied", limit: "Heizgrenze – darüber braucht das Haus keine Heizung",
    load: "Heizlast bei {t} °C",
    params: { design: "Auslegung", footpoint: "Fußpunkt", offset: "Anhebung", slope: "Neigung", level: "Niveau", curve: "Heizkurve", room_set: "Raumsoll", vl_cold: "Vorlauf kalt", vl_warm: "Vorlauf warm" },
    none: "Noch kein Heizkurven-Assistent eingerichtet.",
    refresh: "Aktualisieren",
    tabOverview: "Übersicht",
    tabSettings: "Einstellungen",
    eff: "Effizienz",
    copAt0: "Arbeitszahl bei 0 °C", copPerK: "{p} % je Grad wärmer", copPeriod: "Arbeitszahl Heizen im Zeitraum", copDhw: "Arbeitszahl Warmwasser",
    dhwShare: "Anteil Warmwasser an der Wärme", spread: "Spreizung Vor-/Rücklauf beim Heizen",
    spreadLow: "niedrig (üblich {b} K)", spreadOk: "üblich ({b} K)", spreadHigh: "hoch (üblich {b} K)",
    starts: "Starts pro Tag (Verdichter/Brenner)", runtime: "Ø {m} min je Lauf",
    seasonal: "Nutzungsgrad (Wärme je Brennstoff)", returnMed: "Rücklauf beim Heizen (Mittel)", belowLimit: "{p} % der Heizstunden unter {l} °C",
    copChart: "Arbeitszahl je Tag über Außentemperatur", here: "heute",
    effNone: "Für die Effizienz braucht es Zähler bzw. Temperaturen (Einstellungen → Energie und Heizkreis).",
    costOwn: "aus deiner Arbeitszahl: {p} % je K Vorlauf", costRule: "Faustregel für deinen Wärmeerzeuger: {p} % je K Vorlauf",
    sunNote: "Sonne: {n} sonnige Tage erkannt – die Nächte danach zählen in der Raumauswertung weniger.",
  },
  en: {
    title: "Heat Curve Advisor",
    advice: "Advice – you adjust the settings yourself",
    adviceSub: "The advisor suggests; it never changes your heating.",
    auto: "Automatic – writes the room temperature itself",
    autoSub: "The virtual room temperature is sent to the controller every 5 minutes. Switch it off at any time.",
    autoPause: "Automatic paused – too few room values",
    autoPauseSub: "Fewer than two selected rooms report a plausible value right now. No room temperature is written until they do.",
    autoOff: "Automatic set up, but switched off",
    autoOffSub: "Nothing is written until you switch it on again.",
    learning: "Learning",
    learnTitle: "Still collecting data",
    settleTitle: "Your rooms are settling after your change",
    phaseSettle: "Rooms settling until {d}",
    phaseCollect: "Collecting data: {h} of {n} hours",
    eta: "First recommendation expected from {d}",
    settleHint: "After you changed the heating curve, walls and rooms need about {n} days to settle at the new flow temperature. The advisor changes nothing meanwhile – it only waits and does not analyse this time. Then it collects {h} usable hours; hot water and defrost hours do not count.",
    learnSince: "since {d}",
    hoursOf: "{h} of {n} hours",
    learnHint: "After a change the advisor waits until there are enough hours with the new setting. Cold nights help.",
    waitRooms: "No room can be analysed", waitCurve: "Heating curve not precise enough yet",
    waitTitle: "Hours collected – suitable nights still missing",
    blocked: { rooms: "The rooms need at least 24 night hours each (the night is defined in the settings).{r} The first recommendation follows once there are enough nights.", range: " So far the nights were at {a} to {b} °C.", no_rooms: "No room can be analysed: all selected sensors are too warm (stove, sun, sensor on a device?), unheated or without weight. Please check the rooms in the settings.", curve: "The measured heating curve is not precise enough yet (too few or too similar heating hours). The first recommendation follows after more heating hours." },
    sure: "Already clear: your house loses {h} kW per degree of difference; at −10 °C you need about {l} kW.",
    rec: "Recommendation",
    ok: "The curve fits",
    okTextDist: "On average your rooms meet their targets – the curve fits. Some rooms differ, though:",
    distTitle: "Check the distribution",
    distText: "Some rooms are too cool, others too warm. That is not the curve but the distribution: open the valve presetting or thermostatic head a little in the cool rooms and close it a little in the warm ones. Then watch for a few days.",
    distCool: "too cool", distWarm: "too warm",
    okText: "Your rooms meet their targets at the measured outdoor temperatures. Nothing to do.",
    observing: "Observing after a change",
    pendingText: "The curve is currently set differently from the analysed data (changed recently or overridden for a while). If the value stays for 12 hours, a new observation starts.",
    flowLimit: "Maximum flow reached",
    flowLimitText: "The rooms are too cool, but the curve already runs at the configured maximum flow temperature. Check valves, radiators and the hydraulic balance first. Raise the maximum only if your system is designed for it.",
    observingText: "You changed the curve recently. The advisor watches the effect before recommending anything new.",
    insufficient: "Not enough data yet",
    roomLevel: "Check one room",
    roomText: "Only “{r}” is too cool. Open its valve further or check its radiator first – the curve stays.",
    roomWarmTitle: "Some rooms too warm",
    roomWarmText: "Warmer than wanted: {r}. A lower curve would make other rooms too cool. Better close the valve or thermostatic head there a little – the curve stays.",
    coolTitle: "Rooms too cool",
    coolText: "These rooms are more than 0.5 K below your target. Open the valve or thermostatic head there further or check the radiator.",
    mismatch: "Attention: the configured curve values and the measured flow temperature are far apart. Please check the curve type and values in the settings.",
    starting: "The Heat Curve Advisor is starting or could not be loaded. This page tries again in a moment; if it stays like this, see Settings → Devices & services.",
    tooWarmData: "too warm to be analysed (stove, sun, sensor?)",
    parallel: "Shift the curve", steeper: "Make the curve steeper", flatter: "Make the curve flatter",
    tooCold: "On average the rooms are too cool.",
    slopeOff: "How far the rooms are off changes with the outdoor temperature – the slope does not fit here.",
    mixed: "The rooms are too cool at some outdoor temperatures and too warm at others.",
    tooWarm: "On average the rooms are warmer than needed – you can save here.",
    stays: "stays",
    atCold: "Flow at −10 °C", atWarm: "at +5 °C", costs: "Heating costs",
    why: "Why?",
    reasons: {
      too_cold: "The rooms are below your desired temperatures.",
      too_warm: "The rooms are above your desired temperatures.",
      slope: "The rooms are off by a different amount in cold and in mild weather – that calls for another slope.",
      mixed: "In cold and in mild weather the rooms are off in different directions – that calls for another slope.",
      step_limited: "The change is limited to one safe step.",
      max_flow: "Limited: the maximum flow temperature allows no more at −10 °C.",
      extrapolated: "Estimated for very cold days – more precise after frosty nights.",
      outdoor_range_small: "So far only nights at similar outdoor temperatures – therefore a parallel shift only. Whether the curve needs to be steeper or flatter shows after colder nights.",
      distribution: "Rooms differ in both directions – see “Check the distribution”.",
      below_step: "No single setting step brings the rooms noticeably closer to the target.",
    },
    done: "Done – I changed it",
    show: "Show in the chart",
    pressed: "Noted. Observation starts now.",
    adminOnly: "The curve values were typed in. Only an administrator can confirm the change.",
    outdated: "The recommendation has changed in the meantime. Please look at the new values.",
    typedHint: "Curve values you typed in are taken over into the settings. If you set something else, enter it there yourself.",
    paramLimit: "Controller at its limit",
    paramLimitText: "The rooms are off target, but the curve values are at the end of the range the controller allows. Are the values in the settings right? Otherwise check valves, radiators and the foot point.",
    okStep: "No useful change",
    okTextStep: "The rooms are not exactly on target, but no single step of the curve would bring them noticeably closer.",
    discardAsk: "Discard unsaved settings?",
    curve: "Your heating curve",
    now: "Outdoor {t} °C · flow target {v} °C",
    set: "set", measured: "measured", before: "before the change", whatIf: "What if", maxFlow: "max. flow",
    whatIfIdle: "Move the sliders: the dashed line shows what a change would do – your heating is not changed.",
    whatIfText: "What if: flow at −10 °C {c} K, at +5 °C {w} K, heating costs ≈ {p} %{eur}. Preview only.",
    whatIfEur: " (≈ {d}/day, ≈ {m}/month with weather like the last 7 days)",
    perMonth: "≈ {m}/month",
    kosten: "Energy & costs", now2: "Now", today: "Today", costToday: "Costs today", avgPrice: "Avg. price 7 days",
    nowSub: "{p}/h", gridShare: "Grid share lately {g} %", gridRest: " · rest PV/battery", heatDhw: "Heating {h} · hot water {w}", until: "until {t}",
    fixedPerDay: "+ {f} fixed costs/day", perKwh: "per kWh after PV/battery share", noPrice: "Choose a price in the settings to see costs.", noMeter: "To see costs, also choose the energy meter of your heating in the settings.",
    curveUnread: "An entity of the heating curve delivers no value at the moment. So this only shows the wanted change, without values to set.",
    costsFrom: "Costs are booked hourly since {d} – a later price change does not alter them.",
    reset: "Reset",
    noModel: "Choose the heating curve type in the integration's settings to use the sliders.",
    cold: "cold", mild: "mild",
    rooms: "Rooms on cold nights",
    legCool: "cooler than wanted", legComfort: "comfort range (±0.5 K around your target)", legWarm: "warmer than wanted",
    wish: "Target {s} °C", bottleneck: "Bottleneck", extraHeat: "Extra heat", noData: "not analysed yet",
    house: "Your house", houseRough: "Still rough: more cold days make these values more precise.", houseEst: "Estimated from the energy consumption, not measured with a heat meter.", entry: "Heating circuit", progress: "Progress",
    heatLoss: "Heat loss per degree of difference", limit: "Heating limit – above it the house needs no heating",
    load: "Heat load at {t} °C",
    params: { design: "Design temp.", footpoint: "Foot point", offset: "Offset", slope: "Slope", level: "Level", curve: "Curve", room_set: "Room set", vl_cold: "Flow cold", vl_warm: "Flow warm" },
    none: "No Heat Curve Advisor set up yet.",
    refresh: "Refresh",
    tabOverview: "Overview",
    tabSettings: "Settings",
    eff: "Efficiency",
    copAt0: "COP at 0 °C", copPerK: "{p} % per degree warmer", copPeriod: "Heating COP in the period", copDhw: "Hot water COP",
    dhwShare: "Hot water share of the heat", spread: "Flow/return spread while heating",
    spreadLow: "low (usual {b} K)", spreadOk: "usual ({b} K)", spreadHigh: "high (usual {b} K)",
    starts: "Starts per day (compressor/burner)", runtime: "avg. {m} min per run",
    seasonal: "Seasonal efficiency (heat per fuel)", returnMed: "Return while heating (mean)", belowLimit: "{p} % of heating hours below {l} °C",
    copChart: "Daily COP over outdoor temperature", here: "today",
    effNone: "Efficiency needs meters or temperatures (Settings → Energy and Heating circuit).",
    costOwn: "from your COP: {p} % per K flow", costRule: "rule of thumb for your heat source: {p} % per K flow",
    sunNote: "Sun: {n} sunny days found – the nights after them count less in the room analysis.",
  },
};

// Same formulas as analysis/curves.py
const MODELS = {
  buderus: (t, p) => { const sl = (p.design - p.footpoint) / (20 - p.t_design); return p.footpoint + sl * (20 - t) + p.offset * (1 + sl); },
  viessmann: (t, p) => { const d = t - p.room_set; return p.room_set + p.level - p.slope * d * (1.4347 + 0.021 * d + 247.9e-6 * d * d); },
  vaillant: (t, p) => p.room_set + p.curve * 1.5 * (p.room_set - t),
  points: (t, p) => { const x = Math.min(Math.max(t, p.t_cold), p.t_warm); return p.vl_cold + (x - p.t_cold) / (p.t_warm - p.t_cold) * (p.vl_warm - p.vl_cold); },
};

// Average the flow target per half degree outdoor temperature. Controllers
// often report whole degrees, which would otherwise draw step-like rows.
const binned = (pts) => {
  const m = new Map();
  for (const [t, v] of pts || []) {
    const k = Math.round(t * 2) / 2, b = m.get(k) || { s: 0, n: 0 };
    b.s += v; b.n += 1; m.set(k, b);
  }
  return [...m.entries()].map(([t, b]) => ({ t, v: b.s / b.n, n: b.n })).sort((a, b) => a.t - b.t);
};

// Rooms within ±COMFORT K of their target count as comfortable (yellow).
const COMFORT = 0.5;

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const errText = (e) => String(e?.message || e?.error?.message || e?.code || e);
const fill = (s, o) => s.replace(/\{(\w+)\}/g, (_, k) => o[k] ?? "");

const CSS = `
:host{display:block;--comfort:#f5c94a;--hot:#ef6c00;--warm:#f4511e;--amber:#ffb74d;--cool:#1e88e5;--ok:#2e9d5b;--bg:var(--primary-background-color);--card:var(--card-background-color,#fff);--ink:var(--primary-text-color);--mute:var(--secondary-text-color);--line:var(--divider-color,#ddd);color:var(--ink);min-height:100vh;font-family:var(--ha-font-family-body,Roboto,sans-serif)}
*{box-sizing:border-box;min-width:0}
.bar{display:flex;align-items:center;gap:8px;height:var(--header-height,56px);padding:0 8px;border-bottom:1px solid var(--line);background:var(--app-header-background-color,var(--card));color:var(--app-header-text-color,var(--ink))}
.bar .t{font-size:20px;font-weight:500;flex:1;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.bar #refresh .ic{font-size:18px;line-height:1}
@media(max-width:700px){.bar{flex-wrap:wrap;height:auto;min-height:var(--header-height,56px);padding:4px 8px 8px}.bar .t{font-size:18px}
.bar .tabs{order:5;flex:1 1 100%}.bar .tabs button{flex:1}.bar #refresh .lb{display:none}}
.tabs{display:flex;gap:4px}.tabs button[aria-selected=true]{background:var(--primary-color,#03a9f4);color:#fff;border-color:transparent}
.bar select,.bar button{font:inherit;font-size:14px;background:transparent;color:inherit;border:1px solid var(--line);border-radius:8px;padding:6px 10px;min-height:36px;cursor:pointer}
.wrap{max-width:1240px;margin:0 auto;padding:16px max(2vw,12px) 40px}
.mode{display:flex;align-items:center;gap:12px;border-radius:14px;padding:12px 16px;background:var(--card);border:1px solid var(--line);margin-bottom:16px}
.mode b{display:block;font-size:15px}.mode span{font-size:13px;color:var(--mute)}
.dot{width:12px;height:12px;border-radius:50%;flex:none;background:var(--ok);box-shadow:0 0 0 4px color-mix(in srgb,var(--ok) 20%,transparent)}
.mode.auto .dot{background:var(--warm);box-shadow:0 0 0 4px color-mix(in srgb,var(--warm) 22%,transparent)}
.mode.off .dot{background:var(--mute);box-shadow:none}
.grid{display:grid;grid-template-columns:minmax(0,5fr) minmax(0,7fr);gap:16px}
.card{background:var(--card);border-radius:18px;padding:18px;border:1px solid var(--line)}
h2{font-size:clamp(20px,2.4vw,28px);line-height:1.15;margin:8px 0 10px;font-weight:700}
h3{font-size:19px;margin:26px 0 12px;font-weight:700}
.tag{display:inline-flex;font-size:13px;font-weight:600;border-radius:999px;padding:3px 10px;background:color-mix(in srgb,var(--warm) 15%,transparent);color:var(--warm)}
.tag.wait{background:color-mix(in srgb,var(--cool) 15%,transparent);color:var(--cool)}
.tag.ok{background:color-mix(in srgb,var(--ok) 15%,transparent);color:var(--ok)}
.set{display:grid;grid-template-columns:auto 1fr;gap:6px 14px;margin:14px 0}
.set .k{color:var(--mute)}.set .v{font-weight:700;font-size:20px;white-space:nowrap}
.set s{color:var(--mute);font-weight:400;margin-right:6px}
.effects{display:flex;flex-wrap:wrap;gap:8px;margin:8px 0}
.pill{border-radius:12px;padding:8px 12px;background:var(--bg);border:1px solid var(--line);font-size:13px}
.dist{margin-top:12px;padding:12px 14px;border-radius:14px;border:1px solid var(--line);background:color-mix(in srgb,var(--comfort) 12%,transparent)}.dist p{margin:4px 0 8px;font-size:14px}.distcols{display:grid;grid-template-columns:1fr 1fr;gap:12px}.distcols ul{margin:4px 0 0;padding-left:18px;font-size:14px}.distcols .k{font-size:13px;color:var(--mute);font-weight:600}
.pill b{display:block;font-size:18px}.pill span{display:block;font-size:12px;color:var(--mute)}
details{border-top:1px solid var(--line);padding-top:8px;margin-top:10px}summary{cursor:pointer;font-weight:600;min-height:32px}
ul{margin:6px 0;padding-left:20px}
.btn{display:inline-flex;align-items:center;min-height:44px;padding:0 16px;border-radius:12px;border:0;background:var(--warm);color:#fff;font-family:inherit;font-weight:600;font-size:14px;cursor:pointer;margin:12px 8px 0 0}
.btn.ghost{background:transparent;color:var(--ink);border:1px solid var(--line)}
.btn:disabled,.bar button:disabled{opacity:.4;cursor:default;filter:grayscale(.6)}
.btn:focus-visible,.bar button:focus-visible{outline:2px solid var(--primary-color,#03a9f4);outline-offset:2px}
.prog{margin:14px 0 6px}.pct{font-size:clamp(34px,4vw,44px);font-weight:700;line-height:1}
.track{display:flex;gap:4px;height:14px;margin:10px 0 12px}
.seg{position:relative;border-radius:7px;background:var(--line);overflow:hidden}
.seg i{position:absolute;inset:0 auto 0 0;border-radius:7px;transition:width .6s ease}
.seg.a i{background:var(--amber)}.seg.b i{background:var(--cool)}
.phase{display:flex;justify-content:space-between;gap:12px;font-size:14px;padding:3px 0}
.phase b{white-space:nowrap}.phase .k{display:flex;align-items:center;gap:8px}
.phase .sw{width:10px;height:10px;border-radius:3px;flex:none}
@media(prefers-reduced-motion:reduce){.seg i{transition:none}}
.mute{color:var(--mute);font-size:14px}
.fig{position:relative;height:clamp(280px,36vw,420px)}.fig.small{height:clamp(200px,24vw,280px)}.figs+.card{margin-top:12px}.fig svg{position:absolute;inset:0;width:100%;height:100%}
svg text{font:13px sans-serif;fill:var(--mute);paint-order:stroke;stroke:var(--card);stroke-width:4px}
.head{display:flex;justify-content:space-between;flex-wrap:wrap;gap:6px}
.legend{display:flex;flex-wrap:wrap;gap:6px 16px;font-size:13px;color:var(--mute);margin-top:4px}
.legend i{display:inline-block;width:18px;height:3px;border-radius:2px;vertical-align:middle;margin-right:6px}
.ctl{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:10px 20px;margin-top:10px}
.ctl label{display:flex;justify-content:space-between;font-size:14px;font-weight:600}
input[type=range]{width:100%;height:40px;accent-color:var(--warm);margin:0}
.rooms{display:grid;grid-template-columns:repeat(auto-fill,minmax(160px,1fr));gap:12px}
.room{border-radius:16px;padding:14px;color:#fff;position:relative;min-height:108px}
.room .rh{display:flex;justify-content:space-between;align-items:flex-start;gap:6px;flex-wrap:wrap}
.room small{display:block;font-size:13px;opacity:.95;flex:1 1 auto;overflow-wrap:anywhere}
.room b{font-size:26px;font-weight:700;line-height:1.15}
.room em{font-style:normal;font-size:13px;display:block;margin-top:4px}
.badge{flex:0 0 auto;font-size:11px;font-weight:600;background:rgba(0,0,0,.18);border-radius:999px;padding:2px 8px;white-space:nowrap}
.room.low{outline:3px solid var(--ink);outline-offset:2px}
.legend-r{font-size:13px;margin-top:8px}.legend-r i{display:inline-block;width:12px;height:12px;border-radius:4px;vertical-align:-1px;margin:0 4px 0 10px}.legend-r i:first-child{margin-left:0}
.figs{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px}
.fg{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:14px}
.fg b{display:block;font-size:clamp(22px,2.6vw,30px);font-weight:700;white-space:nowrap}.fg span{font-size:13px;color:var(--mute)}.fg span{display:block}
.toast{color:var(--ok);font-weight:600;margin-top:8px}
@media(max-width:860px){.grid{grid-template-columns:minmax(0,1fr)}}
`;

class HeatCurveAdvisorPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._data = null;
    this._id = null;
    this._what = null;
    this._msg = "";
    this._tab = "overview";
    // Home Assistant may set properties before this element is defined (the
    // module loads asynchronously); such values would hide the setters below.
    for (const key of ["narrow", "hass"]) {
      if (Object.prototype.hasOwnProperty.call(this, key)) { const v = this[key]; delete this[key]; this[key] = v; }
    }
  }
  set hass(h) {
    const first = !this._hass;
    this._hass = h;
    if (this._view) this._view.hass = h;
    if (first) this._load();
    else if (this._tab === "overview") this._renderLive();
  }
  set narrow(n) { this._narrow = n; }
  connectedCallback() {
    clearInterval(this._timer);
    this._timer = setInterval(() => { if (this._hass) this._load(true); }, 300000);
    if (this._hass && this._data) this._load(true); // shown again after a while
  }
  disconnectedCallback() { clearInterval(this._timer); clearTimeout(this._retry); this._ro?.disconnect(); }
  get t() { return TXT[(this._hass?.language || "en").startsWith("de") ? "de" : "en"]; }
  num(v, d = 1) { return v == null ? "–" : Number(v).toLocaleString(this._hass?.language || "en", { minimumFractionDigits: d, maximumFractionDigits: d }); }
  // `background`: not asked for by the user, so never redraw a form being edited.
  async _load(background = false) {
    let data;
    try { data = await this._hass.callWS({ type: "heat_curve_advisor/data" }); }
    catch (e) { data = { entries: [], error: errText(e) }; }
    const shown = this.e;
    const now = data.entries.find((y) => y.entry_id === shown?.entry_id);
    // Connection lost or entry reloading: keep what is shown and try again soon.
    clearTimeout(this._retry);
    if (now || !shown) this._seenAt = Date.now();
    const away = !!(data.error || data.not_loaded);
    if (this.isConnected && away && (!shown || !now)) this._retry = setTimeout(() => this._load(true), 4000);
    if (shown && !now && away && (background || Date.now() - (this._seenAt || 0) < 60000)) return;
    const root = this.shadowRoot, focus = background ? root.activeElement?.id : "";
    const open = background && !!root.querySelector("#rec details")?.open;
    this._data = data;
    if (!this.e) this._view = null;
    if (background && this._tab === "settings" && this._view) { this._view.setStatus(this.e.mode); return; }
    // Values being tried out stay, unless the curve itself has changed.
    if (!background || JSON.stringify(now?.curve?.params) !== JSON.stringify(shown?.curve?.params)) this._what = null;
    if (!background) this._id = this.e?.entry_id ?? null;
    if (this.e?.recommendation?.status === "observing" || Date.now() - (this._msgAt || 0) > 60000) this._msg = "";
    this._sig = null;
    this._render();
    const det = root.querySelector("#rec details");
    if (det && open) det.open = true;
    if (focus) root.getElementById(focus)?.focus({ preventScroll: true });
  }
  // Leaving the settings form: ask before edits are lost.
  _leave() { return !(this._tab === "settings" && this._view?.dirty) || window.confirm(this.t.discardAsk); }
  get e() { const x = this._data?.entries || []; return x.find((y) => y.entry_id === this._id) || x[0]; }
  state(id) {
    const s = id && this._hass.states[id];
    const v = s ? parseFloat(s.state) : NaN;
    if (!Number.isFinite(v)) return null;
    return s.attributes?.unit_of_measurement === "°F" ? (v - 32) * 5 / 9 : v; // the page works in °C
  }
  money(v, d = 2) {
    const currency = this.e?.costs?.currency || "EUR";
    try { return Number(v).toLocaleString(this._hass?.language || "en", { style: "currency", currency, minimumFractionDigits: d, maximumFractionDigits: d }); }
    catch (_) { return `${this.num(v, d)} ${currency}`; }
  }

  _render() {
    const t = this.t, e = this.e;
    const entries = this._data?.entries || [];
    const sel = entries.length > 1 ? `<select id="pick" aria-label="${esc(t.entry)}">${entries.map((x) => `<option value="${esc(x.entry_id)}" ${x === e ? "selected" : ""}>${esc(x.title)}</option>`).join("")}</select>` : "";
    const admin = !!this._hass.user?.is_admin;
    if (!admin) this._tab = "overview";
    const tabs = admin && e ? `<div class="tabs" role="tablist"><button role="tab" id="tabO" aria-selected="${this._tab === "overview"}">${esc(t.tabOverview)}</button><button role="tab" id="tabS" aria-selected="${this._tab === "settings"}">${esc(t.tabSettings)}</button></div>` : "";
    const content = !e ? `<p>${esc(this._data?.error || (this._data?.not_loaded ? t.starting : t.none))}</p>` : this._tab === "settings" ? `<div id="sx"></div>` : this._body(e);
    this.shadowRoot.innerHTML = `<style>${CSS}${SETTINGS_CSS}</style>
      <div class="bar"><ha-menu-button></ha-menu-button><span class="t">${esc(t.title)}</span>${tabs}${sel}<button id="refresh" title="${esc(t.refresh)}" aria-label="${esc(t.refresh)}"><span class="ic">↻</span> <span class="lb">${esc(t.refresh)}</span></button></div>
      <div class="wrap">${content}</div>`;
    const mb = this.shadowRoot.querySelector("ha-menu-button");
    if (mb) { mb.hass = this._hass; mb.narrow = this._narrow; }
    this.shadowRoot.getElementById("refresh").onclick = () => { if (this._leave()) { this._msg = ""; this._load(); } };
    const pick = this.shadowRoot.getElementById("pick");
    if (pick) pick.onchange = (ev) => {
      if (!this._leave()) { ev.target.value = this.e?.entry_id; return; }
      this._id = ev.target.value; this._what = null; this._msg = ""; this._render();
    };
    const tO = this.shadowRoot.getElementById("tabO"), tS = this.shadowRoot.getElementById("tabS");
    if (tO) tO.onclick = () => { if (!this._leave()) return; this._tab = "overview"; this._sig = null; this._render(); };
    if (tS) tS.onclick = () => { if (this._tab === "settings") return; this._tab = "settings"; this._render(); };
    if (!e) return;
    if (this._tab === "settings") {
      this._ro?.disconnect();
      const view = new HcaSettings(this.shadowRoot.getElementById("sx"), this._hass, e.entry_id, () => this._load(true));
      this._view = view;
      view.status = e.mode;
      view.load().catch((err) => { this.shadowRoot.getElementById("sx").textContent = errText(err); });
      return;
    }
    this._view = null;
    this._bind(e);
  }

  // Decimals of a curve parameter: 0.65 must not be shown as 0.7.
  _digits(e, key) { return (e.curve.free || []).find((f) => f.key === key)?.step < 0.1 ? 2 : 1; }

  // Rooms too cool and too warm at the same time: valves, not the curve.
  _dist(r) {
    const t = this.t, li = (xs) => xs.map((x) => `<li>${esc(x)}</li>`).join("");
    if (r?.reasons?.includes("cool_rooms")) return `<div class="dist"><b>${esc(t.coolTitle)}</b><p>${esc(t.coolText)}</p><ul>${li(r.cool_rooms || [])}</ul></div>`;
    if (!r?.cool_rooms?.length || !r?.warm_rooms?.length) return "";
    return `<div class="dist"><b>${esc(t.distTitle)}</b><p>${esc(t.distText)}</p>
      <div class="distcols"><div><span class="k">${esc(t.distCool)}</span><ul>${li(r.cool_rooms)}</ul></div><div><span class="k">${esc(t.distWarm)}</span><ul>${li(r.warm_rooms)}</ul></div></div></div>`;
  }

  _mode(e) {
    const t = this.t, m = e.mode;
    const [cls, a, b] = !m.write_configured ? ["", t.advice, t.adviceSub] : m.writing && m.virtual_value == null ? ["off", t.autoPause, t.autoPauseSub] : m.writing ? ["auto", t.auto, t.autoSub] : ["off", t.autoOff, t.autoOffSub];
    return `<div class="mode ${cls}"><i class="dot"></i><div><b>${esc(a)}</b><span>${esc(b)}</span></div></div>`;
  }

  _rec(e) {
    const t = this.t, r = e.recommendation || { status: "insufficient_data" }, b = e.building, p = e.progress;
    const pname = (k) => t.params[k] || k;
    if (r.status === "insufficient_data" || (r.status === "observing" && p.hours < p.needed)) {
      const lang = this._hass.language;
      const fmt = (d) => new Date(d).toLocaleString(lang, { weekday: "short", day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
      const now = Date.now(), H = 3.6e6;
      const s0 = p.settle_start ? Date.parse(p.settle_start) : null, s1 = p.settle_until ? Date.parse(p.settle_until) : null;
      const settleH = s0 && s1 ? (s1 - s0) / H : 0;
      const doneSettleH = settleH ? Math.max(0, Math.min(settleH, (now - s0) / H)) : 0;
      const inSettle = settleH && now < s1;
      const collected = Math.min(p.hours, p.needed);
      const total = settleH + p.needed, done = doneSettleH + collected;
      // Hours complete, but something else is still missing: say what.
      const waiting = !inSettle && collected >= p.needed && p.blocker;
      const pct = Math.min(waiting ? 99 : 100, Math.round((done / total) * 100));
      const pSettle = settleH ? Math.round((doneSettleH / settleH) * 100) : 100;
      const pCollect = Math.round((collected / p.needed) * 100);
      const etaMs = inSettle ? s1 + p.needed * H : now + (p.needed - collected) * H;
      const days = Math.round(settleH / 24) || 2;
      const seg = (cls, share, part) => `<div class="seg ${cls}" style="flex:${share}"><i style="width:${part}%"></i></div>`;
      const since = p.last_change || p.data_from;
      const title = inSettle ? t.settleTitle : waiting ? ({ no_rooms: t.waitRooms, curve: t.waitCurve }[p.blocker] || t.waitTitle) : `${t.learnTitle} ${since ? fill(t.learnSince, { d: fmt(since) }) : ""}`;
      const nr = p.night_range || [];
      const waitText = waiting ? fill(t.blocked[p.blocker] || "", { r: nr.length ? fill(t.blocked.range, { a: this.num(nr[0]), b: this.num(nr[1]) }) : "" }) : "";
      return `<span class="tag wait">${esc(t.learning)}</span><h2>${esc(title)}</h2>
        <div class="prog" role="progressbar" aria-label="${esc(t.progress)}" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${pct}"><span class="pct">${pct} %</span>
          <div class="track">${settleH ? seg("a", settleH, pSettle) : ""}${seg("b", p.needed, pCollect)}</div>
          ${settleH ? `<div class="phase"><span class="k"><i class="sw" style="background:var(--amber)"></i>${esc(fill(t.phaseSettle, { d: fmt(s1) }))}</span><b>${pSettle} %</b></div>` : ""}
          <div class="phase"><span class="k"><i class="sw" style="background:var(--cool)"></i>${esc(fill(t.phaseCollect, { h: collected, n: p.needed }))}</span><b>${pCollect} %</b></div>
        </div>
        <p class="mute">${esc(waiting ? waitText : fill(t.eta, { d: fmt(etaMs) }))}</p>
        <details><summary>${esc(t.why)}</summary><p>${esc(settleH ? fill(t.settleHint, { n: days, h: p.needed }) : t.learnHint)}</p></details>
        ${["good", "fair"].includes(b?.quality) && !b.estimated ? `<p>${esc(fill(t.sure, { h: this.num(b.heat_loss, 2), l: this.num(b.load_m10) }))}</p>` : ""}`;
    }
    const dist = this._dist(r) + (r.reasons?.includes("curve_mismatch") ? `<p class="mute">${esc(t.mismatch)}</p>` : "");
    const uneven = !!(r.cool_rooms?.length || r.warm_rooms?.length);
    if (r.status === "observing") return `<span class="tag wait">${esc(t.observing)}</span><h2>${esc(t.observing)}</h2><p>${esc(r.reasons?.includes("pending_change") ? t.pendingText : t.observingText)}</p>`;
    if (r.status === "flow_limit") return `<span class="tag">${esc(t.rec)}</span><h2>${esc(t.flowLimit)}</h2><p>${esc(t.flowLimitText)}</p>${dist}`;
    if (r.status === "param_limit") return `<span class="tag">${esc(t.rec)}</span><h2>${esc(t.paramLimit)}</h2><p>${esc(t.paramLimitText)}</p>${dist}`;
    const noStep = r.reasons?.includes("below_step"); // the average is off, but no step helps
    if (r.status === "ok") return `<span class="tag ok">${esc(t.rec)}</span><h2>${esc(noStep ? t.okStep : t.ok)}</h2><p>${esc(noStep ? t.okTextStep : uneven ? t.okTextDist : t.okText)}</p>${dist}`;
    if (r.status === "room_level" && r.reasons?.includes("warm_rooms")) return `<span class="tag">${esc(t.rec)}</span><h2>${esc(t.roomWarmTitle)}</h2><p>${esc(fill(t.roomWarmText, { r: (r.warm_rooms?.length ? r.warm_rooms : [r.room]).join(", ") }))}</p>${dist}`;
    if (r.status === "room_level") return `<span class="tag">${esc(t.rec)}</span><h2>${esc(t.roomLevel)}</h2><p>${esc(fill(t.roomText, { r: r.room }))}</p>${dist}`;
    const keys = Object.keys(e.curve.params || {}).filter((k) => (e.curve.free || []).some((f) => f.key === k));
    // No values to set: a curve entity delivers none, only the wanted change is known.
    const unread = e.curve.model && !Object.keys(r.params_new || {}).length;
    const rows = unread ? "" : keys.map((k) => {
      const o = r.params_old?.[k], n = r.params_new?.[k];
      const d = this._digits(e, k);
      return `<span class="k">${esc(pname(k))}</span><span class="v">${n != null ? `<s>${this.num(o, d)}</s>${this.num(n, d)}` : `${this.num(e.curve.params[k], d)} <span class="mute">(${esc(t.stays)})</span>`}</span>`;
    }).join("");
    const sign = (v) => (v > 0 ? "+" : "") + this.num(v, 1);
    const typed = (e.curve.typed || []).some((k) => k in (r.params_new || {}));
    return `<span class="tag">${esc(t.rec)}</span><h2>${esc(t[r.kind] || t.rec)}</h2>
      <p>${esc({ too_warm: t.tooWarm, too_cold: t.tooCold, mixed: t.mixed, slope: t.slopeOff }[r.reasons?.[0]] || "")}</p>
      ${rows ? `<div class="set">${rows}</div>` : ""}${unread ? `<p class="mute">${esc(t.curveUnread)}</p>` : ""}
      <div class="effects"><div class="pill">${esc(t.atCold)}<b>${sign(r.d_cold)} K</b></div><div class="pill">${esc(t.atWarm)}<b>${sign(r.d_warm)} K</b></div><div class="pill">${esc(t.costs)}<b>≈ ${sign(r.cost_pct)} %</b>${this._eurPerDay(e, r.cost_pct) != null ? `<span>${esc(fill(t.perMonth, { m: this._eur(this._eurPerDay(e, r.cost_pct) * 30) }))}</span>` : ""}</div></div>
      <p class="mute">${esc(this._costNote(e))}</p>
      ${dist}
      <details><summary>${esc(t.why)}</summary><ul>${(r.reasons || []).map((x) => t.reasons[x]).filter(Boolean).map((x) => `<li>${esc(x)}</li>`).join("")}</ul></details>
      ${typed && !this._hass.user?.is_admin ? `<p class="mute">${esc(t.adminOnly)}</p>` : `<button class="btn" id="done">${esc(t.done)}</button>`}${rows ? `<button class="btn ghost" id="show">${esc(t.show)}</button>` : ""}
      ${typed && this._hass.user?.is_admin ? `<p class="mute">${esc(t.typedHint)}</p>` : ""}
      <div class="toast" id="toast" ${this._msg ? "" : "hidden"}>${esc(this._msg)}</div>`;
  }

  // Costs per day for a change of `pct` percent of the heating energy (null without data)
  _eurPerDay(e, pct) {
    const c = e.costs || {};
    const price = c.eur_per_kwh_7d ?? (c.price_now != null ? c.price_now * (c.share_last_hour ?? 1) : null);
    if (!c.configured || price == null || !c.heating_per_day) return null;
    return c.heating_per_day * (c.energy_per_unit ?? 1) * price * pct / 100;
  }
  _eur(v) { return (v > 0 ? "+" : "") + this.money(v, 2); }
  _costK(e) { const f = e.efficiency; return f?.cost_per_k ? f.cost_per_k * 100 : (f?.rule_cost_per_k ?? 0.025) * 100; }
  _costNote(e) { return fill(e.efficiency?.cost_per_k ? this.t.costOwn : this.t.costRule, { p: this.num(this._costK(e), 1) }); }

  _eff(e) {
    const t = this.t, f = e.efficiency;
    const sun = e.sun?.configured && e.sun.days ? `<p class="mute">${esc(fill(t.sunNote, { n: e.sun.days }))}</p>` : "";
    if (!f || (f.cop_at_0 == null && f.cop_period == null && f.spread == null && f.starts_per_day == null && f.seasonal_efficiency == null && f.return_median == null && f.dhw_share == null)) return `<h3>${esc(t.eff)}</h3><p class="mute">${esc(t.effNone)}</p>${sun}`;
    const band = f.spread_low == null ? "" : f.spread_high == null ? `≥ ${this.num(f.spread_low, 0)}` : `${this.num(f.spread_low, 0)}–${this.num(f.spread_high, 0)}`;
    const sp = f.spread == null || f.spread_low == null ? null : fill(f.spread < f.spread_low ? t.spreadLow : f.spread_high != null && f.spread > f.spread_high ? t.spreadHigh : t.spreadOk, { b: band });
    const figs = [
      f.cop_at_0 != null && [this.num(f.cop_at_0, 2), t.copAt0, f.cop_pct_per_k != null ? fill(t.copPerK, { p: (f.cop_pct_per_k > 0 ? "+" : "") + this.num(f.cop_pct_per_k, 1) }) : ""],
      f.cop_period != null && [this.num(f.cop_period, 2), t.copPeriod, f.cop_dhw != null ? `${t.copDhw}: ${this.num(f.cop_dhw, 2)}` : ""],
      f.seasonal_efficiency != null && [`${this.num(f.seasonal_efficiency * 100, 0)} %`, t.seasonal, ""],
      f.return_median != null && [`${this.num(f.return_median)} °C`, t.returnMed, f.below_limit_share != null ? fill(t.belowLimit, { p: this.num(f.below_limit_share * 100, 0), l: this.num(f.return_limit, 0) }) : ""],
      f.dhw_share != null && [`${this.num(f.dhw_share * 100, 0)} %`, t.dhwShare, ""],
      f.spread != null && [`${this.num(f.spread)} K`, t.spread, sp],
      f.starts_per_day != null && [this.num(f.starts_per_day), t.starts, f.runtime_minutes != null ? fill(t.runtime, { m: f.runtime_minutes }) : ""],
    ].filter(Boolean);
    return `<h3>${esc(t.eff)}</h3><div class="figs">${figs.map(([v, l, h]) => `<div class="fg"><b>${esc(v)}</b><span>${esc(l)}</span>${h ? `<span class="mute">${esc(h)}</span>` : ""}</div>`).join("")}</div>
      ${f.cop_points?.length ? `<section class="card"><div class="head"><strong>${esc(t.copChart)}</strong></div><div class="fig small"><svg id="copchart" role="img" aria-label="${esc(t.copChart)}"></svg></div></section>` : ""}${sun}`;
  }

  _drawCop(e) {
    const s = this.shadowRoot.getElementById("copchart"), f = e.efficiency;
    if (!s || !f) return;
    const W = s.clientWidth, H = s.clientHeight;
    if (!W || !H) return;
    const pts = f.cop_points || [];
    const xs = pts.map((p) => p[0]), ys = pts.map((p) => p[1]);
    const x0 = Math.floor(Math.min(-5, ...xs)), x1 = Math.ceil(Math.max(15, ...xs));
    const y0 = Math.max(0, Math.floor(Math.min(...ys) - 0.5)), y1 = Math.ceil(Math.max(...ys) + 0.5);
    const m = { l: 36, r: 12, t: 10, b: 28 };
    const X = (v) => m.l + (v - x0) / (x1 - x0) * (W - m.l - m.r), Y = (v) => H - m.b - (v - y0) / (y1 - y0) * (H - m.t - m.b);
    let g = "";
    for (let v = Math.ceil(x0 / 5) * 5; v <= x1; v += 5) g += `<line x1="${X(v)}" x2="${X(v)}" y1="${m.t}" y2="${H - m.b}" stroke="var(--line)"/><text x="${X(v)}" y="${H - 8}" text-anchor="middle">${v} °C</text>`;
    for (let v = y0; v <= y1; v += 1) g += `<line x1="${m.l}" x2="${W - m.r}" y1="${Y(v)}" y2="${Y(v)}" stroke="var(--line)"/><text x="${m.l - 6}" y="${Y(v) + 4}" text-anchor="end">${v}</text>`;
    g += pts.map((p) => `<circle cx="${X(p[0]).toFixed(1)}" cy="${Y(p[1]).toFixed(1)}" r="3.5" fill="var(--ok)" opacity="0.7"/>`).join("");
    if (f.cop_line && f.cop_range) {
      const [a, b] = f.cop_line, [r0, r1] = f.cop_range;
      g += `<path d="M${X(r0)},${Y(a + b * r0)}L${X(r1)},${Y(a + b * r1)}" stroke="var(--ok)" stroke-width="3" stroke-linecap="round"/>`;
      const out = this.state(e.entities.outdoor);
      if (out != null && out >= x0 && out <= x1) {
        const c = Math.max(y0, Math.min(y1, a + b * out));
        g += `<circle cx="${X(out)}" cy="${Y(c)}" r="7" fill="var(--warm)" stroke="var(--card)" stroke-width="3"/><text x="${X(out) + 10}" y="${Y(c) - 8}">${esc(this.t.here)} ≈ ${this.num(a + b * out, 1)}</text>`;
      }
    }
    s.innerHTML = g;
  }

  _body(e) {
    const t = this.t, free = e.curve.free || [];
    if (!this._what) this._what = { ...e.curve.params };
    const sliders = e.curve.model ? free.map((f) => `<div><label for="s_${f.key}">${esc(t.params[f.key] || f.key)} <output id="o_${f.key}"></output></label><input id="s_${f.key}" type="range" min="${f.min}" max="${f.max}" step="${f.step}" value="${this._what[f.key]}"></div>`).join("") : "";
    const b = e.building;
    const figs = b ? [[`${this.num(b.heat_loss, 2)} kW/K`, t.heatLoss], [`${this.num(b.heating_limit)} °C`, t.limit], [`${this.num(b.load_m10)} kW`, fill(t.load, { t: "−10" })], [`${this.num(b.load_m15)} kW`, fill(t.load, { t: "−15" })], [`${this.num(b.load_m20)} kW`, fill(t.load, { t: "−20" })]] : [];
    return `${this._mode(e)}
      <div class="grid"><section class="card" id="rec">${this._rec(e)}</section>
      <section class="card"><div class="head"><strong>${esc(t.curve)}</strong><span class="mute" id="nowT"></span></div>
        <div class="fig"><svg id="chart" role="img" aria-label="${esc(t.curve)}"></svg></div>
        <div class="legend"><span><i style="background:var(--warm)"></i>${esc(t.set)}</span><span><i style="background:var(--cool)"></i>${esc(t.measured)}</span>${(e.curve.points_before || []).length ? `<span><i style="background:var(--mute)"></i>${esc(t.before)}</span>` : ""}${e.curve.model ? `<span><i style="background:var(--ink)"></i>${esc(t.whatIf)}</span>` : ""}<span><i style="background:var(--mute)"></i>${esc(t.maxFlow)}</span></div>
        ${e.curve.model ? `<div class="ctl">${sliders}</div><div class="mute" id="whatT"></div><button class="btn ghost" id="reset">${esc(t.reset)}</button>` : `<p class="mute">${esc(t.noModel)}</p>`}
      </section></div>
      <h3>${esc(t.rooms)}</h3><div class="rooms" id="rooms"></div><p class="mute legend-r"><i style="background:linear-gradient(90deg,#cfe6fb,var(--cool))"></i>${esc(t.legCool)} <i style="background:var(--comfort)"></i>${esc(t.legComfort)} <i style="background:linear-gradient(90deg,#fde3b4,var(--hot))"></i>${esc(t.legWarm)}</p>
      <h3>${esc(t.kosten)}</h3><div class="figs" id="costs"></div><p class="mute" id="costsNote"></p>
      ${figs.length ? `<h3>${esc(t.house)}</h3><div class="figs">${figs.map(([v, l]) => `<div class="fg"><b>${esc(v)}</b><span>${esc(l)}</span></div>`).join("")}</div>${b.estimated || !["good", "fair"].includes(b.quality) ? `<p class="mute">${esc([b.quality === "poor" ? t.houseRough : "", b.estimated ? t.houseEst : ""].filter(Boolean).join(" "))}</p>` : ""}` : ""}
      ${this._eff(e)}`;
  }

  _bind(e) {
    const r = this.shadowRoot;
    const done = r.getElementById("done");
    if (done) done.onclick = async () => {
      done.disabled = true;
      try {
        const res = await this._hass.callWS({ type: "heat_curve_advisor/applied", entry_id: e.entry_id, params: e.recommendation.params_new || {} });
        this._msg = res.applied ? this.t.pressed : this.t.outdated;
      } catch (err) { this._msg = errText(err); }
      this._msgAt = Date.now();
      const toast = r.getElementById("toast");
      if (toast) { toast.textContent = this._msg; toast.hidden = false; }
      done.disabled = false;
      setTimeout(() => this._load(true), 2500);
    };
    const show = r.getElementById("show");
    if (show) show.onclick = () => { this._what = { ...e.curve.params, ...e.recommendation.params_new }; this._syncSliders(e); };
    const reset = r.getElementById("reset");
    if (reset) reset.onclick = () => { this._what = { ...e.curve.params }; this._syncSliders(e); };
    for (const f of e.curve.free || []) {
      const el = r.getElementById(`s_${f.key}`);
      if (el) el.oninput = (ev) => { this._what[f.key] = +ev.target.value; this._syncSliders(e, false); };
    }
    const svg = r.getElementById("chart");
    this._ro?.disconnect();
    this._ro = new ResizeObserver(() => { this._draw(e); this._drawCop(e); });
    this._ro.observe(svg);
    const cop = r.getElementById("copchart");
    if (cop) this._ro.observe(cop);
    this._syncSliders(e);
    this._renderLive();
  }

  _syncSliders(e, setValues = true) {
    const r = this.shadowRoot, t = this.t;
    for (const f of e.curve.free || []) {
      const el = r.getElementById(`s_${f.key}`), o = r.getElementById(`o_${f.key}`);
      if (setValues && el) el.value = this._what[f.key];
      if (o) o.textContent = this.num(this._what[f.key], f.step < 1 ? 2 : 0);
    }
    const raw = MODELS[e.curve.model], top = e.curve.max_flow || Infinity;
    const fn = raw && ((x, p) => Math.min(top, raw(x, p))), w = r.getElementById("whatT");
    if (fn && w) {
      const p0 = e.curve.params, p1 = this._what;
      const dc = fn(-10, p1) - fn(-10, p0), dw = fn(5, p1) - fn(5, p0), avg = (dc + dw) / 2;
      const s = (v) => (v > 0 ? "+" : "") + this.num(v, 1);
      w.textContent = Math.abs(dc) < 0.05 && Math.abs(dw) < 0.05 ? t.whatIfIdle : fill(t.whatIfText, { c: s(dc), w: s(dw), p: s(avg * this._costK(e)), eur: (() => { const d = this._eurPerDay(e, avg * this._costK(e)); return d == null ? "" : fill(t.whatIfEur, { d: this._eur(d), m: this._eur(d * 30) }); })() });
    }
    this._draw(e);
  }

  _renderCosts(e) {
    const r = this.shadowRoot, box = r.getElementById("costs"), note = r.getElementById("costsNote");
    if (!box) return;
    const t = this.t, c = e.costs || {};
    const st = c.power_entity && this._hass.states[c.power_entity];
    let kw = st ? parseFloat(st.state) : NaN;
    if (Number.isFinite(kw) && (st.attributes.unit_of_measurement || "W") === "W") kw /= 1000;
    const live = c.price_entity ? this.state(c.price_entity) : null;
    const price = live != null ? live * (c.price_factor ?? 1) : c.price_now;
    const share = c.share_last_hour ?? 1;
    const unit = c.unit || "";
    const tiles = [];
    if (Number.isFinite(kw)) tiles.push([`${this.num(kw, 2)} kW`, t.now2, price != null && c.power_costs !== false ? fill(t.nowSub, { p: this.money(kw * price * share, 2) }) + (c.share_last_hour != null ? " · " + fill(t.gridShare, { g: this.num(share * 100, 0) }) + (share < 0.995 ? t.gridRest : "") : "") : ""]);
    const h = c.today_heating, w = c.today_dhw;
    if (h != null || w != null) tiles.push([`${this.num((h || 0) + (w || 0), 1)} ${unit}`, t.today, h == null || w == null ? "" : fill(t.heatDhw, { h: this.num(h, 1), w: this.num(w, 1) })]);
    if (c.configured) {
      const until = c.today_until ? new Date(c.today_until).toLocaleTimeString(this._hass.language, { hour: "2-digit", minute: "2-digit" }) : null;
      const fixed = c.fixed_month ? fill(t.fixedPerDay, { f: this.money(c.fixed_month / 30.4, 2) }) : "";
      tiles.push([this.money(c.today_cost ?? 0, 2), t.costToday, [until ? fill(t.until, { t: until }) : "", fixed].filter(Boolean).join(" · ")]);
      if (c.eur_per_kwh_7d != null) tiles.push([c.currency === "EUR" ? `${this.num(c.eur_per_kwh_7d * 100, 1)} ct` : this.money(c.eur_per_kwh_7d, 3), t.avgPrice, c.share_last_hour != null ? t.perKwh : ""]);
    }
    box.innerHTML = tiles.map(([v, l, sub]) => `<div class="fg"><b>${esc(v)}</b><span>${esc(l)}</span>${sub ? `<span class="mute">${esc(sub)}</span>` : ""}</div>`).join("");
    if (note) note.textContent = !c.configured ? (c.no_meter ? t.noMeter : t.noPrice) : c.costs_from ? fill(t.costsFrom, { d: new Date(c.costs_from).toLocaleDateString(this._hass.language) }) : "";
  }

  _renderLive() {
    const e = this.e, r = this.shadowRoot;
    if (!e || !r.getElementById("rooms")) return;
    // hass changes many times a second: redraw only if one of our values moved
    const ids = [e.entities.outdoor, e.entities.flow_target, e.costs?.power_entity, e.costs?.price_entity, ...e.rooms.map((x) => x.entity_id)];
    const sig = ids.map((id) => this._hass.states[id]?.state).join("|");
    if (sig === this._sig && r.getElementById("rooms").childElementCount) return;
    this._sig = sig;
    const t = this.t;
    const out = this.state(e.entities.outdoor), flow = this.state(e.entities.flow_target);
    this._renderCosts(e);
    const nowT = r.getElementById("nowT");
    if (nowT) nowT.textContent = out != null ? fill(t.now, { t: this.num(out), v: this.num(flow, 0) }) : "";
    // Yellow comfort band of ±0.5 K around the target; only clear deviations
    // turn blue (cooler) or orange (warmer), gradually. Returns [background, text].
    const col = (d) => {
      if (d == null) return ["var(--mute)", "#fff"];
      if (Math.abs(d) <= COMFORT) return ["var(--comfort)", "#3b2f00"];
      // light blue -> blue (≥ 2 K too cool); light orange -> orange (≥ 2.5 K too warm)
      if (d < 0) { const p = Math.min(1, (-d - COMFORT) / 1.5); return [`color-mix(in srgb,var(--cool) ${Math.round(25 + 75 * p)}%,#cfe6fb)`, p < 0.45 ? "#10233a" : "#fff"]; }
      const p = Math.min(1, (d - COMFORT) / 2); return [`color-mix(in srgb,var(--hot) ${Math.round(25 + 75 * p)}%,#fde3b4)`, p < 0.45 ? "#3b2200" : "#fff"];
    };
    r.getElementById("rooms").innerHTML = e.rooms.map((x) => {
      const v = this.state(x.entity_id), d = v == null ? null : v - x.target;
      const badge = x.extra_heat ? t.extraHeat : x.bottleneck ? t.bottleneck : "";
      const cold = x.deviation_cold != null ? ` · ${x.deviation_cold > 0 ? "+" : ""}${this.num(x.deviation_cold)} K @ ${this.num(x.judged_at, 0)} °C` : ` · ${x.ignored ? t.tooWarmData : t.noData}`;
      const [bg, fg] = col(d);
      return `<div class="room${x.bottleneck ? " low" : ""}" style="background:${bg};color:${fg}"><div class="rh"><small>${esc(x.name)}</small>${badge ? `<span class="badge">${esc(badge)}</span>` : ""}</div><b>${v == null ? "–" : this.num(v)} °C</b><em>${esc(fill(t.wish, { s: this.num(x.target) }))}${esc(cold)}</em></div>`;
    }).join("");
    this._draw(e);
    this._drawCop(e);
  }

  _draw(e) {
    const s = this.shadowRoot.getElementById("chart");
    if (!s) return;
    const t = this.t, W = s.clientWidth, H = s.clientHeight;
    if (!W || !H) return;
    const m = { l: 44, r: 14, t: 14, b: 34 }, x1 = 20, y0 = 20, y1 = 75;
    const temps = [...(e.curve.points || []), ...(e.curve.points_before || [])].map((p) => p[0]);
    const x0 = Math.max(-40, Math.floor(Math.min(-20, e.curve.design_outdoor ?? -20, ...temps) / 5) * 5);
    const X = (v) => m.l + (v - x0) / (x1 - x0) * (W - m.l - m.r), Y = (v) => H - m.b - (Math.max(y0, Math.min(y1, v)) - y0) / (y1 - y0) * (H - m.t - m.b);
    const fn = MODELS[e.curve.model], max = e.curve.max_flow || 75;
    const path = (p, c, w, dash) => { let q = ""; for (let v = x0; v <= x1; v += 1) q += (q ? "L" : "M") + X(v).toFixed(1) + "," + Y(Math.min(max, fn(v, p))).toFixed(1); return `<path d="${q}" fill="none" stroke="${c}" stroke-width="${w}" ${dash ? 'stroke-dasharray="7 6"' : ""} stroke-linecap="round"/>`; };
    let g = "";
    const step = W < 520 ? 10 : 5;
    for (let v = x0; v <= x1; v += step) g += `<line x1="${X(v)}" x2="${X(v)}" y1="${m.t}" y2="${H - m.b}" stroke="var(--line)"/><text x="${X(v)}" y="${H - 12}" text-anchor="middle">${v} °C</text>`;
    for (let v = 30; v <= 70; v += 10) g += `<line x1="${m.l}" x2="${W - m.r}" y1="${Y(v)}" y2="${Y(v)}" stroke="var(--line)"/><text x="${m.l - 6}" y="${Y(v) + 4}" text-anchor="end">${v}°</text>`;
    if (e.curve.max_flow) g += `<line x1="${m.l}" x2="${W - m.r}" y1="${Y(max)}" y2="${Y(max)}" stroke="var(--mute)" stroke-dasharray="3 4"/><text x="${W - m.r - 4}" y="${Y(max) - 6}" text-anchor="end">${esc(t.maxFlow)} ${this.num(max, 0)} °C</text>`;
    const dots = (pts, color, op) => binned(pts).map((p) => `<circle cx="${X(p.t).toFixed(1)}" cy="${Y(p.v).toFixed(1)}" r="${(2.5 + Math.min(4, Math.sqrt(p.n) / 2)).toFixed(1)}" fill="${color}" opacity="${op}"/>`).join("");
    g += dots(e.curve.points_before, "var(--mute)", 0.35);
    g += dots(e.curve.points, "var(--cool)", 0.75);
    const ms = e.curve.measured;
    if (ms) g += `<path d="M${X(ms.x_min)},${Y(ms.intercept + ms.slope * ms.x_min)}L${X(ms.x_max)},${Y(ms.intercept + ms.slope * ms.x_max)}" stroke="var(--cool)" stroke-width="3" stroke-linecap="round"/>`;
    if (fn) {
      g += path(e.curve.params, "var(--warm)", 3.5, false);
      const changed = Object.keys(this._what || {}).some((k) => this._what[k] !== e.curve.params[k]);
      if (changed) g += path(this._what, "var(--ink)", 2.5, true);
    }
    const out = this.state(e.entities.outdoor), flow = this.state(e.entities.flow_target);
    if (out != null && flow != null) g += `<circle cx="${X(out)}" cy="${Y(flow)}" r="8" fill="var(--warm)" stroke="var(--card)" stroke-width="3"/>`;
    g += `<text x="${X(x0 + 1)}" y="${Y(73)}">${esc(t.cold)}</text><text x="${X(19)}" y="${Y(73)}" text-anchor="end">${esc(t.mild)}</text>`;
    s.innerHTML = g;
  }
}

// After an update an open browser tab may load the new file next to the old one.
if (!customElements.get("heat-curve-advisor-panel")) customElements.define("heat-curve-advisor-panel", HeatCurveAdvisorPanel);
