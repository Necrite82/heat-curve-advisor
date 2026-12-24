# Heat Curve Advisor – documentation

🇩🇪 [Deutsche Fassung](dokumentation.md)

The Heat Curve Advisor analyses how well the heating curve of your heating fits your house and recommends changes in your manufacturer's own terms. It only reads data that Home Assistant already records; by default it never changes anything on your heating.

## Use cases

- **Is my heating curve right?** Find out whether your rooms reach their targets at different outdoor temperatures and get a concrete recommendation ("offset +1", "design 55 → 57 °C") with reasons and the expected cost impact.
- **Which room is the bottleneck?** See which room gets too cool first when it gets cold – and whether the curve or a single valve is the better lever.
- **What does it cost?** Running costs now, today and per day, and what a change of the curve would cost or save.
- **How efficient is my system?** Seasonal performance (heat pumps), seasonal efficiency and condensing check (boilers), flow/return spread, cycling.
- **Before and after a change:** the advisor notices curve changes, waits until the rooms have settled and then evaluates the new setting.

## Supported devices

Any weather-compensated heating whose values reach Home Assistant – vendor-independent. You only pick entities; suggestions are made for common systems such as EMS-ESP (Bosch/Buderus), HeishaMon (Panasonic) and generic names.

| Heat source | Notes |
|---|---|
| Air source heat pump | default |
| Ground source heat pump | optional brine temperature for own cost per K |
| Gas/oil condensing boiler | fuel meter (m³, l, kg or kWh) optional; condensing check |
| Gas/oil boiler without condensing | fuel meter optional |
| Pellet/wood boiler | fuel meter optional |
| District heating | return temperature check |

Heating curve models: Bosch/Buderus (design, foot point, offset), Viessmann (slope, level), Vaillant (approximation), two-point curves, or none. Hybrid systems: choose the main heat source for now.

## Requirements

- Home Assistant 2026.11 or newer.
- Sensors with **long-term statistics** (`state_class`): outdoor temperature, flow target temperature, room temperatures. The setup refuses sensors without statistics.
- Recommended: heat and electricity meters (kWh) for heating; for heat pumps also for hot water.
- At least a few days of data. The building model and efficiency figures use the days already recorded; curve and rooms use data after the last curve change.

## Installation

1. Marketplace → ⋮ → *Custom repositories* → add `https://github.com/Necrite82/heat-curve-advisor`, type *Integration*.
2. Install **Heat Curve Advisor** and restart Home Assistant.
3. *Settings → Devices & services → Add integration → Heat Curve Advisor*.

### Setup parameters

| Step | Field | Meaning |
|---|---|---|
| 1 | Name | Name of the entry (one entry per heating circuit). |
| 1 | Outdoor temperature (damped optional) | Sensor used by your controller; the damped value is preferred if available. |
| 1 | Use data from (optional) | Older data is ignored for curve and rooms, e.g. before a night set-back was switched off. |
| 2 | Heat source, emitters | Decides efficiency figures, cost rules of thumb, usual spread and hints. |
| 2 | Design outdoor temperature | Coldest outdoor temperature the house is designed for (heat load report). |
| 2 | Flow target / flow / return | Flow target is required; flow and return enable spread and return checks. |
| 2 | Max. flow temperature | Upper limit of your system; recommendations never exceed it on the curve (checked down to −10 °C or the coldest temperature the curve is set for). If it is not enough, the result is "Maximum flow reached". |
| 2 | Heating curve type | Model used to translate recommendations into your controller's terms. |
| 3 | Curve parameters | Current values; optionally the entities that hold them (changes are then detected automatically). |
| 4 | Energy and status | Heat/electricity meters, status entities that disturb the analysis (hot water, defrost …), compressor/burner on/off, sun sensor, fuel meter, price source, fixed costs, PV share. |
| 5 | Rooms | Room temperature sensors of heated rooms, each with target, weight and "extra heat" (e.g. wood stove). |

## Configuration (after setup)

Everything can be changed on the sidebar page **Heat Curve Advisor → Settings** (admins) or under *Settings → Devices & services → Heat Curve Advisor → Configure*. **Reconfigure** (⋮ menu) reassigns the main sensors without touching anything else.

| Area | Options |
|---|---|
| General | outdoor sensors, use data from |
| Heating circuit | heat source, emitters, design outdoor temperature, flow/return sensors, max. flow |
| Heating curve | model, parameters, parameter entities |
| Energy & costs | meters, status entities, compressor/burner, sun, fuel meter and factor, seasonal efficiency, brine temperature, current power, **price source** (as in the Energy dashboard, own entity, fixed value, none), **fixed costs per month**, **PV/battery free** |
| Rooms | sensors, target, weight, extra heat |
| Analysis | analysed days, night hours, ignore room values above (values up to 3 K above the target of a room always count), advice under Repairs on/off |
| Virtual room sensor | rooms, writing to the controller (opt-in with risk acceptance), target entity, stop value |
| Original settings | view, renew (with confirmation), restore and undo restore (preview + confirmation) |

## Data updates

- The analysis runs once per hour (shortly after each full hour) on Home Assistant's hourly long-term statistics. The button **Recalculate now** runs it immediately.
- Costs are booked per **finished hour** with the price valid in that hour and stored; a later price or supplier change never changes the past.
- Rooms that are almost always warmer than "ignore above" are left out and marked on the page.
- The sidebar page refreshes every 5 minutes; live values (now, room temperatures) update immediately.

## Applying a recommendation

- Set the new values on your heating and press **Done – I changed it** on the page. Curve values you typed in (without an entity) are taken over into the settings. If you set something else, enter it there yourself.
- The button **I changed the heating curve** only starts the observation and takes over no values.
- A recommendation changes the values by one safe step at most (e.g. design 2 K, offset 1 K) and only appears if it brings the rooms noticeably closer to their targets.
- "Rooms too cool" / "Some rooms too warm": the curve stays; the valve or thermostatic head in that room is the right lever.
- "Controller at its limit": the curve values are at the end of the range the controller allows.

## Virtual room sensor: what happens when writing

- A value is written at most every 5 minutes and only if the controller does not have it yet. If the target entity shows something else (e.g. after the controller restarted), it is written again.
- The **stop value** is written when you switch writing off, when fewer than two rooms report a plausible and current value, when the integration reloads or Home Assistant stops. If that fails, it is repeated every 5 minutes, also after a restart. Until then there is a message under Repairs.
- An unavailable target entity counts as a failure, not as written.
- If the controller does not answer within 8 seconds, that counts as a failure.
- At least two rooms from the room list are required.
- The stop value is in the unit of the target entity (°C or °F). Without a stop value nothing is written when writing stops; the controller then keeps the last value, and you reset it there yourself. If you enter a stop value later, it is written once as long as the last value is still there.
- Two entries cannot write to the same target entity.
- If the target entity has disappeared for more than 7 days, the integration stops trying to write its stop value.
- If the target entity cannot take a room temperature (its range does not fit), nothing is written and a message appears under Repairs.
- If you choose another target, the earlier one is released first (stop value). If that fails, there is a separate message; the new target is written anyway.
- Restoring the original settings always leaves the target entity out.

## Entities

| Entity | Description |
|---|---|
| Heat loss (kW/K), heating limit, heat load at −10/−15/−20 °C | Building model (−15/−20 disabled by default) |
| Curve slope, flow at 0 °C, max. flow reached at | Measured heating curve |
| Bottleneck room | Room with the largest shortfall when it gets cold |
| Recommendation | `ok`, `change`, `room_level`, `flow_limit`, `param_limit`, `observing`, `insufficient_data`; attributes with old/new parameters, cost impact, reasons, rooms too cool/warm |
| COP at 0 °C, seasonal efficiency, spread, hot water share, starts per day, hours with low return | Efficiency (only those that fit the heat source are created) |
| Heating costs today, energy today | Costs and energy of the finished hours today |
| Original settings saved, data hours | Diagnostics |
| Virtual room temperature | Only if configured |
| Buttons: I changed the heating curve, recalculate now | |
| Switch: write virtual room temperature | Only if writing was enabled |
| Long-term statistic `heat_curve_advisor:costs_<entry id in lower case>` | Cumulative costs, usable in statistics graphs |

## Examples

Notify when a new recommendation is available (the entity ID depends on the name of the entry – use yours):

```yaml
automation:
  - alias: "Heating curve: new recommendation"
    triggers:
      - trigger: state
        entity_id: sensor.heat_curve_advisor_recommendation
        to: "change"
        not_from: ["unavailable", "unknown"]
    actions:
      - action: notify.notify
        data:
          message: >
            Heat Curve Advisor: {{ state_attr('sensor.heat_curve_advisor_recommendation', 'parameters_old') }}
            → {{ state_attr('sensor.heat_curve_advisor_recommendation', 'parameters_new') }}
```

Daily heating costs in a statistics graph card:

```yaml
type: statistics-graph
entities:
  - heat_curve_advisor:costs_<entry id in lower case>
stat_types: [change]
period: day
```

## Prices and units

- Price entities may be per energy (kWh, Wh, MWh, MJ, GJ …), volume (m³, litre …) or weight (kg, tonne), in the currency or in cents. Other units (e.g. €/month) are refused; if the unit changes later, there is a message under Repairs.
- The unit of the price must fit the meter: with a meter in m³, a price per kWh is converted with the calorific value.
- If the price sensor fails, the last known price is used for up to 24 hours. After that nothing is booked and a message appears; once the price is back, the missing hours (up to 7 days) are added.
- "As in the Energy dashboard" uses the price set there for the energy of your heating: electricity grid, gas or district heating. For oil, pellets and wood choose your own entity or a fixed price.
- If the heat pump has its own supply meter in the Energy dashboard, only the tariff of that meter counts and all of its electricity counts as bought.
- With several tariffs in the Energy dashboard each hour is weighted by the import of the meters.

## Known limitations

- The page and the parameters work in °C, even if Home Assistant is set to °F; sensors and entities in °F are converted.
- Home Assistant keeps states for 10 days by default. Curve overrides and hot water/defrost times from **before** the installation are therefore only known that far back; from the installation on, the integration remembers these hours. If in doubt, set "Use data from".
- Recommendations are only as good as the room sensors: sensors near heat sources, in the sun or next to a wood stove distort the result (mark such rooms as "extra heat").
- Thermostatic heads can hide a curve that is too high: they throttle and the rooms seem right. Open the heads in the main rooms fully while adjusting the curve.
- A gas or oil meter also includes hot water. Without a separate heat meter for it, the estimated heat loss is too high. With a heat meter for heating only, the seasonal efficiency is too low, because the meter also counts the fuel for hot water.
- With nights at similar outdoor temperatures only a parallel shift can be judged; steeper/flatter needs colder nights.
- Hybrid systems (heat pump + boiler) are not evaluated separately yet.
- Costs start when a price is set; earlier days are not calculated backwards. Fixed costs are shown separately and are not part of what-if estimates.
- Writing the virtual room temperature changes your heating; it is opt-in and at your own risk.
- One entry per heating circuit; several circuits need several entries.

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| "Not enough data" for days | Check the learning view: it names what is missing (hours after a change, night hours per room, curve data). Sensors need long-term statistics. |
| Repair "no statistics" | The sensor has no `state_class`. Choose another sensor or add the state class. |
| Room shows "not analysed yet" | Fewer than 12 night hours for this room so far (the night is defined in the settings; a recommendation needs 24), or values above the "ignore above" limit. |
| Hint "curve values and measured flow far apart" | Compare the curve type and values in the settings with your controller. |
| No costs | Look for a message about the price under Repairs. Otherwise choose a price source in the settings; with "as in the Energy dashboard" a price must be set there for the grid (boilers: gas; district heating: heat). |
| Hint "spread low" although everything is fine | The usual band depends on heat source and emitters – check both settings. Single hints can be ignored under Repairs. |
| Sidebar page empty after an update | Reload the page or close and reopen the app. |
| Repair "write failed" (virtual sensor) | The controller entity was not reachable; automatic mode keeps trying, the switch stops it. |
| "Observing" although you confirmed nothing | The curve is currently set differently from the analysed data. After 12 hours the new value counts as a change. |

Diagnostics: *Settings → Devices & services → Heat Curve Advisor → ⋮ → Download diagnostics* (anonymised).

## Removal

1. Sidebar page → **Settings → 9 · Remove the integration** (or ⋮ *Configure → Remove the integration …*): choose to restore the settings from before installation (preview + confirmation) or keep the current ones. Automatic mode is switched off first.
2. *Settings → Devices & services → Heat Curve Advisor → ⋮ → Delete*.
3. On deletion the original settings are saved as `heat_curve_advisor_backup_<date>_<time>_<entry id>.json` in the configuration folder and listed in a notification. Deleting itself writes nothing new to the heating (only if automatic mode is still on, its stop value is written once).
4. Optional: remove the repository in the Marketplace. The cost statistic can be deleted under *Developer tools → Statistics*.
