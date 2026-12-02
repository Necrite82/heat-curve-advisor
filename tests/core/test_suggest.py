"""Tests for the entity suggestions."""

from analysis.suggest import EntityInfo, is_clear, suggest, suggest_rooms


def _t(eid, name="", area=None, sc="measurement"):
    return EntityInfo(eid, name, "temperature", "°C", sc, area)


def _e(eid, name=""):
    return EntityInfo(eid, name, "energy", "kWh", "total_increasing")


ENTITIES = [
    _t("sensor.boiler_outdoortemp", "Outdoor temperature"),
    _t("sensor.thermostat_dampedoutdoortemp", "Damped outdoor temperature"),
    _t("sensor.thermostat_hc1_targetflowtemp", "HC1 target flow"),
    _t("sensor.boiler_curflowtemp", "Current flow"),
    _t("sensor.boiler_rettemp", "Return temperature"),
    _e("sensor.boiler_nrgsuppheating", "Energy supplied heating"),
    _e("sensor.boiler_nrgconscompheating", "Energy consumption heating"),
    _e("sensor.boiler_dhw_nrgsupp"),
    _e("sensor.boiler_dhw_nrgconscomp"),
    _t("sensor.room_1_temperature", "Room 1", area="room_1"),
    _t("sensor.room_1_temperature_calibrated", "Room 1 calibrated", area="room_1"),
    _t("sensor.room_2_temperature", "Room 2", area="room_2"),
    _t("sensor.garden_outdoor_temperature", "Garden", area="garden"),
    _t("sensor.no_area_temperature", "Somewhere"),
]


def test_ems_esp_profile_is_clear():
    s = suggest(ENTITIES)
    assert s["outdoor"][0][0] == "sensor.boiler_outdoortemp"
    assert s["outdoor_damped"][0][0] == "sensor.thermostat_dampedoutdoortemp"
    assert s["flow_target"][0][0] == "sensor.thermostat_hc1_targetflowtemp"
    assert s["flow_actual"][0][0] == "sensor.boiler_curflowtemp"
    assert s["return_temp"][0][0] == "sensor.boiler_rettemp"
    assert s["heat_heating"][0][0] == "sensor.boiler_nrgsuppheating"
    assert s["elec_heating"][0][0] == "sensor.boiler_nrgconscompheating"
    assert s["heat_dhw"][0][0] == "sensor.boiler_dhw_nrgsupp"
    assert s["elec_dhw"][0][0] == "sensor.boiler_dhw_nrgconscomp"
    for field in ("flow_target", "heat_heating", "outdoor_damped"):
        assert is_clear(s[field])


def test_ambiguous_outdoor_lists_candidates():
    s = suggest([_t("sensor.outdoor_north", "Outdoor north"), _t("sensor.outdoor_south")])
    assert len(s["outdoor"]) == 2
    assert not is_clear(s["outdoor"])


def test_rooms_prefer_calibrated_and_skip_outdoor():
    rooms = suggest_rooms(ENTITIES)
    assert rooms == [
        "sensor.room_1_temperature_calibrated",
        "sensor.room_2_temperature",
    ]
