"""Home Assistant tests for eos_ha, run against captured EOS 0.4.0rc5 responses."""

import json
import re
from pathlib import Path

import pytest
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.eos_ha.const import CONF_HOST as _CH  # noqa: F401
from custom_components.eos_ha.const import DOMAIN

FIXTURES = Path(__file__).parent / "fixtures"
PLAN = json.loads((FIXTURES / "eos_plan.json").read_text())
SOLUTION = json.loads((FIXTURES / "eos_solution.json").read_text())
BASE = "http://eos.test:8503"


@pytest.fixture(autouse=True)
def _enable_custom_integrations(enable_custom_integrations):
    """Let Home Assistant load custom_components/eos_ha in these tests."""
    yield


def _register_eos(mock, *, put_fail_path: str | None = None) -> None:
    """Fake an EOS server. put_fail_path makes that one config write return 400."""
    mock.get(f"{BASE}/v1/health", json={"status": "alive"})
    mock.get(f"{BASE}/v1/energy-management/plan", json=PLAN)
    mock.get(f"{BASE}/v1/energy-management/optimization/solution", json=SOLUTION)
    mock.post(f"{BASE}/v1/energy-management/run", json=PLAN)
    if put_fail_path:
        mock.put(f"{BASE}/v1/config/{put_fail_path}", status=400, json={"detail": "refused"})
    mock.put(re.compile(re.escape(f"{BASE}/v1/config/") + r".*"), json={})
    mock.put(re.compile(re.escape(f"{BASE}/v1/prediction/import/") + r".*"), text="")


@pytest.fixture
def eos_mock(aioclient_mock):
    """Pretend an EOS server is running with one plan and one solution."""
    _register_eos(aioclient_mock)
    return aioclient_mock


def _entry() -> MockConfigEntry:
    return MockConfigEntry(
        domain=DOMAIN,
        title="EOS",
        data={CONF_HOST: "eos.test", CONF_PORT: 8503},
        unique_id="eos.test:8503",
    )


async def _walk_wizard(
    hass, *, second_plane=False, capacity=10000, price="energycharts", solcast=False
):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: "eos.test", CONF_PORT: 8503}
    )
    assert result["step_id"] == "location"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"latitude": 52.52, "longitude": 13.405}
    )
    assert result["step_id"] == "pv"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"peakpower": 5.0, "tilt": 30, "azimuth": 180, "inverter_paco": 5000, "add_another": second_plane},
    )
    if second_plane:
        assert result["step_id"] == "pv"
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {"peakpower": 2.0, "tilt": 20, "azimuth": 90, "inverter_paco": 2000, "add_another": False},
        )
    assert result["step_id"] == "battery"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            "capacity_wh": capacity,
            "max_charge_w": 5000,
            "max_discharge_w": 5000,
            "min_soc": 10,
            "max_soc": 100,
            "inverter_ac_charge_w": 3000,
        },
    )
    assert result["step_id"] == "prices"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"price_source": price, "fixed_price_eur_kwh": 0.30, "feed_in_eur_kwh": 0.08},
    )
    if price == "ha_tariff":
        assert result["step_id"] == "ha_tariff"
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                "price_base_entity": "input_number.aktueller_strom_arbeitspreis_pro_kwh",
                "nne_ht": 0.0878,
                "nne_st": 0.0670,
                "nne_nt": 0.0182,
            },
        )
    assert result["step_id"] == "solcast"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            "use_solcast": solcast,
            "solcast_today": "sensor.solcast_pv_forecast_prognose_heute",
            "solcast_tomorrow": "sensor.solcast_pv_forecast_prognose_morgen",
        },
    )
    assert result["step_id"] == "load"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"annual_consumption_kwh": 3500}
    )
    assert result["step_id"] == "summary"
    return await hass.config_entries.flow.async_configure(result["flow_id"], {})


async def test_wizard_walks_all_steps_and_creates_entry(hass: HomeAssistant, eos_mock) -> None:
    result = await _walk_wizard(hass)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    data = result["data"]
    assert data[CONF_HOST] == "eos.test"
    assert data[CONF_PORT] == 8503
    assert data["latitude"] == 52.52
    assert data["battery"]["capacity_wh"] == 10000
    assert data["planes"] == [{"peakpower": 5.0, "tilt": 30, "azimuth": 180, "inverter_paco": 5000}]
    assert data["price_source"] == "energycharts"


async def test_wizard_supports_several_pv_planes(hass: HomeAssistant, eos_mock) -> None:
    result = await _walk_wizard(hass, second_plane=True)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert len(result["data"]["planes"]) == 2
    assert result["data"]["planes"][1]["azimuth"] == 90


async def test_wizard_ha_tariff_and_solcast_are_stored(hass: HomeAssistant, eos_mock) -> None:
    result = await _walk_wizard(hass, price="ha_tariff", solcast=True)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    data = result["data"]
    assert data["price_source"] == "ha_tariff"
    assert data["nne_ht"] == 0.0878
    assert data["pv_source"] == "solcast"
    assert data["solcast_today"] == "sensor.solcast_pv_forecast_prognose_heute"


async def test_wizard_zero_capacity_means_no_battery(hass: HomeAssistant, eos_mock) -> None:
    result = await _walk_wizard(hass, capacity=0)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"]["battery"] is None


async def test_setup_pushes_wizard_values_to_eos_once(hass: HomeAssistant, eos_mock) -> None:
    result = await _walk_wizard(hass)
    entry = hass.config_entries.async_get_entry(result["result"].entry_id)
    await hass.async_block_till_done()

    puts = [str(c[1]) for c in eos_mock.mock_calls if c[0] == "PUT"]
    assert f"{BASE}/v1/config/pvforecast/planes" in puts
    assert f"{BASE}/v1/config/devices/batteries" in puts
    assert f"{BASE}/v1/config/load/loadakkudoktor/loadakkudoktor_year_energy_kwh" in puts
    assert entry.data["config_pushed"] is True


async def test_setup_retries_push_when_eos_refuses(hass: HomeAssistant, aioclient_mock) -> None:
    _register_eos(aioclient_mock, put_fail_path="pvforecast/planes")
    result = await _walk_wizard(hass)
    entry = hass.config_entries.async_get_entry(result["result"].entry_id)
    await hass.async_block_till_done()
    assert entry.data["config_pushed"] is False
    assert entry.state.name == "LOADED"
async def test_config_flow_reports_unreachable(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(f"{BASE}/v1/health", exc=OSError("no route"))
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: "eos.test", CONF_PORT: 8503}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "cannot_connect"}


async def test_setup_creates_summary_and_device_sensors(hass: HomeAssistant, eos_mock) -> None:
    entry = _entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    costs = hass.states.get("sensor.eos_plan_total_costs")
    assert costs is not None
    assert float(costs.state) == pytest.approx(0.78)

    losses = hass.states.get("sensor.eos_plan_losses")
    assert losses is not None
    assert losses.attributes["unit_of_measurement"] == "Wh"

    generated = hass.states.get("sensor.eos_plan_generated")
    assert generated is not None
    assert generated.attributes["device_class"] == "timestamp"

    mode = [s for s in hass.states.async_all("sensor") if s.entity_id.endswith("battery1_operation_mode")]
    assert len(mode) == 1


async def test_solution_view_returns_rows(hass: HomeAssistant, eos_mock, hass_client) -> None:
    entry = _entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    client = await hass_client()
    response = await client.get("/api/eos_ha/solution")
    assert response.status == 200
    body = await response.json()
    assert len(body["rows"]) == 24
    assert body["rows"][0]["pv_wh"] == 2121.3
    assert body["total_costs_amt"] == pytest.approx(0.782986724253792)


async def test_run_service_posts_and_refreshes(hass: HomeAssistant, eos_mock) -> None:
    entry = _entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    await hass.services.async_call(DOMAIN, "run_optimization", {}, blocking=True)
    await hass.async_block_till_done()

    posts = [call for call in eos_mock.mock_calls if call[0] == "POST"]
    assert len(posts) == 1
    assert str(posts[0][1]).endswith("/v1/energy-management/run")


async def test_unreachable_eos_retries_setup(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(f"{BASE}/v1/energy-management/plan", exc=OSError("down"))
    aioclient_mock.get(f"{BASE}/v1/energy-management/optimization/solution", exc=OSError("down"))
    entry = _entry()
    entry.add_to_hass(hass)
    assert not await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state.name == "SETUP_RETRY"


async def test_sync_pushes_solcast_pv_and_tariff_prices(hass: HomeAssistant, eos_mock) -> None:
    from datetime import timedelta

    from homeassistant.helpers.aiohttp_client import async_get_clientsession
    from homeassistant.util import dt as dt_util

    from custom_components.eos_ha.api import EosApi
    from custom_components.eos_ha.forecast import floor_to_hour
    from custom_components.eos_ha.sync import async_sync_forecasts

    start = floor_to_hour(dt_util.now())
    hourly = [
        {"period_start": (start + timedelta(hours=i)).isoformat(), "pv_estimate": 0.5}
        for i in range(30)
    ]
    hass.states.async_set("sensor.solcast_pv_forecast_prognose_heute", "1", {"detailedHourly": hourly})
    hass.states.async_set("sensor.solcast_pv_forecast_prognose_morgen", "0", {"detailedHourly": []})
    hass.states.async_set("input_number.aktueller_strom_arbeitspreis_pro_kwh", "0.247")

    entry = MockConfigEntry(
        domain=DOMAIN,
        title="EOS",
        data={
            CONF_HOST: "eos.test",
            CONF_PORT: 8503,
            "pv_source": "solcast",
            "solcast_today": "sensor.solcast_pv_forecast_prognose_heute",
            "solcast_tomorrow": "sensor.solcast_pv_forecast_prognose_morgen",
            "price_source": "ha_tariff",
            "price_base_entity": "input_number.aktueller_strom_arbeitspreis_pro_kwh",
            "nne_ht": 0.0878,
            "nne_st": 0.0670,
            "nne_nt": 0.0182,
        },
        unique_id="eos.test:8503",
    )
    entry.add_to_hass(hass)
    api = EosApi(async_get_clientsession(hass), BASE)

    assert await async_sync_forecasts(hass, entry, api) is True

    imports = [c for c in eos_mock.mock_calls if c[0] == "PUT" and "/prediction/import/" in str(c[1])]
    urls = [str(c[1]) for c in imports]
    assert f"{BASE}/v1/prediction/import/PVForecastImport" in urls
    assert f"{BASE}/v1/prediction/import/ElecPriceImport" in urls


async def test_panel_overview_and_settings_views(hass: HomeAssistant, eos_mock, hass_client) -> None:
    entry = _entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    client = await hass_client()

    overview = await client.get("/api/eos_ha/overview")
    assert overview.status == 200
    body = await overview.json()
    assert "rows" in body and "instructions" in body

    settings = await client.get("/api/eos_ha/settings")
    assert settings.status == 200
    assert "planes" in await settings.json()


async def test_settings_post_rejects_bad_input_and_saves_good(hass: HomeAssistant, eos_mock, hass_client) -> None:
    entry = _entry()
    entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(
        entry, data={**entry.data, "latitude": 50.1, "longitude": 8.7}
    )
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    client = await hass_client()

    bad = await client.post("/api/eos_ha/settings", json={"planes": []})
    assert bad.status == 400

    good = {
        "planes": [{"peakpower": 5, "tilt": 30, "azimuth": 180, "inverter_paco": 5000}],
        "battery": {"capacity_wh": 10000, "max_charge_w": 5000, "max_discharge_w": 5000,
                    "min_soc": 10, "max_soc": 100, "wear_cost_eur_kwh": 0.1},
        "inverter_ac_charge_w": 3000,
        "price_source": "energycharts",
        "fixed_price_eur_kwh": 0.3,
        "feed_in_eur_kwh": 0.08,
        "annual_consumption_kwh": 5000,
    }
    ok = await client.post("/api/eos_ha/settings", json=good)
    assert ok.status == 200
    await hass.async_block_till_done()
    assert entry.data["battery"]["wear_cost_eur_kwh"] == 0.1
