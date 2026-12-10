"""Home Assistant tests for eos_ha, run against captured EOS 0.4.0rc5 responses."""

import json
from pathlib import Path

import pytest
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.eos_ha.const import DOMAIN

FIXTURES = Path(__file__).parent / "fixtures"
PLAN = json.loads((FIXTURES / "eos_plan.json").read_text())
SOLUTION = json.loads((FIXTURES / "eos_solution.json").read_text())
BASE = "http://eos.test:8503"


@pytest.fixture(autouse=True)
def _enable_custom_integrations(enable_custom_integrations):
    """Let Home Assistant load custom_components/eos_ha in these tests."""
    yield


@pytest.fixture
def eos_mock(aioclient_mock):
    """Pretend an EOS server is running with one plan and one solution."""
    aioclient_mock.get(f"{BASE}/v1/health", json={"status": "alive"})
    aioclient_mock.get(f"{BASE}/v1/energy-management/plan", json=PLAN)
    aioclient_mock.get(f"{BASE}/v1/energy-management/optimization/solution", json=SOLUTION)
    aioclient_mock.post(f"{BASE}/v1/energy-management/run", json=PLAN)
    return aioclient_mock


def _entry() -> MockConfigEntry:
    return MockConfigEntry(
        domain=DOMAIN,
        title="EOS",
        data={CONF_HOST: "eos.test", CONF_PORT: 8503},
        unique_id="eos.test:8503",
    )


async def test_config_flow_creates_entry(hass: HomeAssistant, eos_mock) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    assert result["type"] is FlowResultType.FORM

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: "eos.test", CONF_PORT: 8503}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {CONF_HOST: "eos.test", CONF_PORT: 8503}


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
    assert float(costs.state) == pytest.approx(0.782986724253792)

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
