"""Setup wizard: asks for everything EOS needs, then checks the connection.

Steps: server -> location -> PV planes (repeat) -> battery -> prices -> load -> summary.
The answers are stored in the config entry and pushed to EOS once after the wizard
(see __init__.py), so later changes made in the EOS dashboard are not overwritten.
"""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    BooleanSelector,
    DeviceSelector,
    DeviceSelectorConfig,
    EntitySelector,
    EntitySelectorConfig,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
)

from .api import EosApi, EosError
from .const import (
    CONF_CONTROL_FORCED_DEVICE,
    CONF_CONTROL_FORCED_ENABLED,
    CONF_WEAR_COST,
    DEFAULT_WEAR_COST,
    HUAWEI_DOMAIN,
    CONF_CONTROL_ENABLED,
    CONF_CONTROL_MODE_MAP,
    CONF_CONTROL_MODE_SELECT,
    CONF_CONTROL_STOP_AFTER_FORCED,
    CONF_CONTROL_STOP_BUTTON,
    CONF_NNE_HT,
    CONF_NNE_NT,
    CONF_NNE_ST,
    CONF_PRICE_BASE_ENTITY,
    CONF_PV_SOURCE,
    CONF_SOLCAST_TODAY,
    CONF_SOLCAST_TOMORROW,
    DEFAULT_NNE_HT,
    DEFAULT_NNE_NT,
    DEFAULT_NNE_ST,
    DEFAULT_PRICE_BASE_ENTITY,
    DEFAULT_SOLCAST_TODAY,
    DEFAULT_SOLCAST_TOMORROW,
    PRICE_HA_TARIFF,
    PV_AKKUDOKTOR,
    PV_SOLCAST,
    CONF_ANNUAL_CONSUMPTION_KWH,
    CONF_BATTERY,
    CONF_FEED_IN_EUR_KWH,
    CONF_FIXED_PRICE_EUR_KWH,
    CONF_HOST,
    CONF_INVERTER_AC_CHARGE_W,
    CONF_LATITUDE,
    CONF_LONGITUDE,
    CONF_PLANES,
    CONF_PORT,
    CONF_PRICE_SOURCE,
    CONF_PUSHED,
    DEFAULT_NAME,
    DEFAULT_PORT,
    DOMAIN,
    PRICE_AKKUDOKTOR,
    PRICE_ENERGYCHARTS,
    PRICE_FIXED,
)

PRICE_OPTIONS = [
    SelectOptionDict(value=PRICE_ENERGYCHARTS, label="Börsenpreis DE-LU (Energy-Charts)"),
    SelectOptionDict(value=PRICE_AKKUDOKTOR, label="Börsenpreis (Akkudoktor)"),
    SelectOptionDict(value=PRICE_FIXED, label="Fester Strompreis"),
    SelectOptionDict(value=PRICE_HA_TARIFF, label="§14a-Tarif aus Home Assistant (Solcast-Sync)"),
]


class EosConfigFlow(ConfigFlow, domain=DOMAIN):
    """Guided setup of one EOS server."""

    VERSION = 1

    def __init__(self) -> None:
        self._data: dict[str, Any] = {}
        self._planes: list[dict[str, Any]] = []
        self._control: dict[str, Any] = {}

    # 1. Server ---------------------------------------------------------------

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            port = user_input[CONF_PORT]
            api = EosApi(async_get_clientsession(self.hass), f"http://{host}:{port}")
            try:
                await api.health()
            except EosError:
                errors["base"] = "cannot_connect"
            else:
                await self.async_set_unique_id(f"{host}:{port}")
                self._abort_if_unique_id_configured()
                self._data[CONF_HOST] = host
                self._data[CONF_PORT] = port
                return await self.async_step_location()

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_HOST): str,
                    vol.Required(CONF_PORT, default=DEFAULT_PORT): vol.All(
                        int, vol.Range(1, 65535)
                    ),
                }
            ),
            errors=errors,
        )

    # 2. Location -------------------------------------------------------------

    async def async_step_location(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            self._data[CONF_LATITUDE] = user_input[CONF_LATITUDE]
            self._data[CONF_LONGITUDE] = user_input[CONF_LONGITUDE]
            return await self.async_step_pv()

        return self.async_show_form(
            step_id="location",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_LATITUDE, default=self.hass.config.latitude): vol.All(
                        vol.Coerce(float), vol.Range(-90, 90)
                    ),
                    vol.Required(CONF_LONGITUDE, default=self.hass.config.longitude): vol.All(
                        vol.Coerce(float), vol.Range(-180, 180)
                    ),
                }
            ),
        )

    # 3. PV planes, repeated until the user has entered all of them -----------

    async def async_step_pv(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            self._planes.append(
                {
                    "peakpower": user_input["peakpower"],
                    "tilt": user_input["tilt"],
                    "azimuth": user_input["azimuth"],
                    "inverter_paco": user_input["inverter_paco"],
                }
            )
            if user_input["add_another"]:
                return await self.async_step_pv()
            self._data[CONF_PLANES] = self._planes
            return await self.async_step_battery()

        number = len(self._planes) + 1
        return self.async_show_form(
            step_id="pv",
            data_schema=vol.Schema(
                {
                    vol.Required("peakpower", default=5.0): vol.All(
                        vol.Coerce(float), vol.Range(0.1, 500)
                    ),
                    vol.Required("tilt", default=30): vol.All(
                        vol.Coerce(float), vol.Range(0, 90)
                    ),
                    vol.Required("azimuth", default=180): vol.All(
                        vol.Coerce(float), vol.Range(1, 359)
                    ),
                    vol.Required("inverter_paco", default=5000): vol.All(
                        vol.Coerce(int), vol.Range(100, 1000000)
                    ),
                    vol.Required("add_another", default=False): bool,
                }
            ),
            description_placeholders={"number": str(number)},
        )

    # 4. Battery (0 Wh = no battery) ------------------------------------------

    async def async_step_battery(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            self._data[CONF_INVERTER_AC_CHARGE_W] = user_input[CONF_INVERTER_AC_CHARGE_W]
            if user_input["capacity_wh"] > 0:
                self._data[CONF_BATTERY] = {
                    "capacity_wh": user_input["capacity_wh"],
                    "max_charge_w": user_input["max_charge_w"],
                    "max_discharge_w": user_input["max_discharge_w"],
                    "min_soc": user_input["min_soc"],
                    "max_soc": user_input["max_soc"],
                    CONF_WEAR_COST: user_input[CONF_WEAR_COST],
                }
                forced = bool(user_input[CONF_CONTROL_FORCED_ENABLED])
                self._control = {
                    CONF_CONTROL_ENABLED: forced,
                    CONF_CONTROL_FORCED_ENABLED: forced,
                }
                if user_input.get(CONF_CONTROL_FORCED_DEVICE):
                    self._control[CONF_CONTROL_FORCED_DEVICE] = user_input[CONF_CONTROL_FORCED_DEVICE]
            else:
                self._data[CONF_BATTERY] = None
            return await self.async_step_prices()

        return self.async_show_form(
            step_id="battery",
            data_schema=vol.Schema(
                {
                    vol.Required("capacity_wh", default=10000): vol.All(
                        vol.Coerce(int), vol.Range(0, 1000000)
                    ),
                    vol.Required("max_charge_w", default=5000): vol.All(
                        vol.Coerce(int), vol.Range(0, 100000)
                    ),
                    vol.Required("max_discharge_w", default=5000): vol.All(
                        vol.Coerce(int), vol.Range(0, 100000)
                    ),
                    vol.Required("min_soc", default=10): vol.All(
                        vol.Coerce(int), vol.Range(0, 100)
                    ),
                    vol.Required("max_soc", default=100): vol.All(
                        vol.Coerce(int), vol.Range(0, 100)
                    ),
                    vol.Required(CONF_INVERTER_AC_CHARGE_W, default=3000): vol.All(
                        vol.Coerce(int), vol.Range(0, 100000)
                    ),
                    vol.Required(CONF_WEAR_COST, default=DEFAULT_WEAR_COST): vol.All(
                        vol.Coerce(float), vol.Range(0, 1)
                    ),
                    vol.Required(CONF_CONTROL_FORCED_ENABLED, default=False): BooleanSelector(),
                    vol.Optional(CONF_CONTROL_FORCED_DEVICE): DeviceSelector(
                        DeviceSelectorConfig(integration=HUAWEI_DOMAIN)
                    ),
                }
            ),
            description_placeholders={"no_battery": "0 Wh = kein Akku"},
        )

    # 5. Electricity prices and feed-in -----------------------------------------

    async def async_step_prices(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            self._data[CONF_PRICE_SOURCE] = user_input[CONF_PRICE_SOURCE]
            self._data[CONF_FIXED_PRICE_EUR_KWH] = user_input[CONF_FIXED_PRICE_EUR_KWH]
            self._data[CONF_FEED_IN_EUR_KWH] = user_input[CONF_FEED_IN_EUR_KWH]
            if user_input[CONF_PRICE_SOURCE] == PRICE_HA_TARIFF:
                return await self.async_step_ha_tariff()
            return await self.async_step_solcast()

        return self.async_show_form(
            step_id="prices",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_PRICE_SOURCE, default=PRICE_ENERGYCHARTS): SelectSelector(
                        SelectSelectorConfig(
                            options=PRICE_OPTIONS,
                            mode=SelectSelectorMode.DROPDOWN,
                        )
                    ),
                    vol.Required(CONF_FIXED_PRICE_EUR_KWH, default=0.30): vol.All(
                        vol.Coerce(float), vol.Range(-1, 10)
                    ),
                    vol.Required(CONF_FEED_IN_EUR_KWH, default=0.08): vol.All(
                        vol.Coerce(float), vol.Range(0, 10)
                    ),
                }
            ),
            description_placeholders={
                "fixed_hint": "Wird nur bei „Fester Strompreis“ verwendet.",
            },
        )

    # 5a. §14a tariff from Home Assistant (only when chosen above) ----------

    async def async_step_ha_tariff(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            self._data[CONF_PRICE_BASE_ENTITY] = user_input[CONF_PRICE_BASE_ENTITY]
            self._data[CONF_NNE_HT] = user_input[CONF_NNE_HT]
            self._data[CONF_NNE_ST] = user_input[CONF_NNE_ST]
            self._data[CONF_NNE_NT] = user_input[CONF_NNE_NT]
            return await self.async_step_solcast()

        return self.async_show_form(
            step_id="ha_tariff",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_PRICE_BASE_ENTITY, default=DEFAULT_PRICE_BASE_ENTITY
                    ): EntitySelector(EntitySelectorConfig(domain=["input_number", "sensor"])),
                    vol.Required(CONF_NNE_HT, default=DEFAULT_NNE_HT): vol.All(
                        vol.Coerce(float), vol.Range(0, 1)
                    ),
                    vol.Required(CONF_NNE_ST, default=DEFAULT_NNE_ST): vol.All(
                        vol.Coerce(float), vol.Range(0, 1)
                    ),
                    vol.Required(CONF_NNE_NT, default=DEFAULT_NNE_NT): vol.All(
                        vol.Coerce(float), vol.Range(0, 1)
                    ),
                }
            ),
        )

    # 5b. PV forecast: Solcast from Home Assistant or the Akkudoktor service ----

    async def async_step_solcast(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            if user_input["use_solcast"]:
                self._data[CONF_PV_SOURCE] = PV_SOLCAST
                self._data[CONF_SOLCAST_TODAY] = user_input[CONF_SOLCAST_TODAY]
                self._data[CONF_SOLCAST_TOMORROW] = user_input[CONF_SOLCAST_TOMORROW]
            else:
                self._data[CONF_PV_SOURCE] = PV_AKKUDOKTOR
            return await self.async_step_load()

        return self.async_show_form(
            step_id="solcast",
            data_schema=vol.Schema(
                {
                    vol.Required("use_solcast", default=True): bool,
                    vol.Required(CONF_SOLCAST_TODAY, default=DEFAULT_SOLCAST_TODAY): EntitySelector(
                        EntitySelectorConfig(domain="sensor")
                    ),
                    vol.Required(CONF_SOLCAST_TOMORROW, default=DEFAULT_SOLCAST_TOMORROW): EntitySelector(
                        EntitySelectorConfig(domain="sensor")
                    ),
                }
            ),
        )

    # 6. Household load -------------------------------------------------------

    async def async_step_load(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            self._data[CONF_ANNUAL_CONSUMPTION_KWH] = user_input[CONF_ANNUAL_CONSUMPTION_KWH]
            return await self.async_step_summary()

        return self.async_show_form(
            step_id="load",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_ANNUAL_CONSUMPTION_KWH, default=3500): vol.All(
                        vol.Coerce(float), vol.Range(100, 100000)
                    ),
                }
            ),
        )

    # 7. Summary and create ---------------------------------------------------

    async def async_step_summary(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            self._data[CONF_PUSHED] = False
            return self.async_create_entry(
                title=DEFAULT_NAME, data=self._data, options=self._control
            )

        battery = self._data.get(CONF_BATTERY)
        pv_total_kwp = sum(float(p["peakpower"]) for p in self._planes)
        return self.async_show_form(
            step_id="summary",
            data_schema=vol.Schema({}),
            description_placeholders={
                "server": f"{self._data[CONF_HOST]}:{self._data[CONF_PORT]}",
                "location": f"{self._data[CONF_LATITUDE]:.4f}, {self._data[CONF_LONGITUDE]:.4f}",
                "pv": (
                    f"{len(self._planes)} Fläche(n), {pv_total_kwp:g} kWp, "
                    + ("Solcast aus Home Assistant" if self._data.get(CONF_PV_SOURCE) == PV_SOLCAST else "Akkudoktor-Prognose")
                ),
                "battery": (
                    f"{battery['capacity_wh']} Wh, Laden {battery['max_charge_w']} W, "
                    f"Entladen {battery['max_discharge_w']} W, "
                    f"{battery['min_soc']}–{battery['max_soc']} %"
                    if battery
                    else "kein Akku"
                ),
                "prices": self._data[CONF_PRICE_SOURCE],
                "feed_in": f"{self._data[CONF_FEED_IN_EUR_KWH]:g} €/kWh",
                "load": f"{self._data[CONF_ANNUAL_CONSUMPTION_KWH]:g} kWh/Jahr",
            },
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> EosOptionsFlow:
        """Return the options flow that turns device control on and off."""
        return EosOptionsFlow()


class EosOptionsFlow(OptionsFlow):
    """Device control: every part is optional and off by default."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        schema = vol.Schema(
            {
                vol.Optional(CONF_CONTROL_ENABLED, default=False): BooleanSelector(),
                vol.Optional(CONF_CONTROL_MODE_SELECT): EntitySelector(
                    EntitySelectorConfig(domain="select")
                ),
                vol.Optional(CONF_CONTROL_MODE_MAP): TextSelector(
                    TextSelectorConfig(multiline=True)
                ),
                vol.Optional(CONF_CONTROL_STOP_BUTTON): EntitySelector(
                    EntitySelectorConfig(domain="button")
                ),
                vol.Optional(CONF_CONTROL_STOP_AFTER_FORCED, default=False): BooleanSelector(),
                vol.Optional(CONF_CONTROL_FORCED_ENABLED, default=False): BooleanSelector(),
                vol.Optional(CONF_CONTROL_FORCED_DEVICE): DeviceSelector(
                    DeviceSelectorConfig(integration=HUAWEI_DOMAIN)
                ),
            }
        )
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(schema, dict(self.config_entry.options)),
        )

