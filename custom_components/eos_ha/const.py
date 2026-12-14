"""Constants for the EOS integration."""

from datetime import timedelta

from homeassistant.const import Platform

DOMAIN = "eos_ha"
DEFAULT_PORT = 8503
DEFAULT_NAME = "EOS"
SCAN_INTERVAL = timedelta(minutes=5)
RUN_TIMEOUT = 240  # seconds; an optimization run can take a while
PLATFORMS = [Platform.SENSOR]

CONF_HOST = "host"
CONF_PORT = "port"

SERVICE_RUN_OPTIMIZATION = "run_optimization"

# Setup wizard answers (stored in the config entry)
CONF_LATITUDE = "latitude"
CONF_LONGITUDE = "longitude"
CONF_PLANES = "planes"
CONF_BATTERY = "battery"
CONF_INVERTER_AC_CHARGE_W = "inverter_ac_charge_w"
CONF_PRICE_SOURCE = "price_source"
CONF_FIXED_PRICE_EUR_KWH = "fixed_price_eur_kwh"
CONF_FEED_IN_EUR_KWH = "feed_in_eur_kwh"
CONF_ANNUAL_CONSUMPTION_KWH = "annual_consumption_kwh"
CONF_PUSHED = "config_pushed"

PRICE_ENERGYCHARTS = "energycharts"
PRICE_AKKUDOKTOR = "akkudoktor"
PRICE_FIXED = "fixed"

# Forecast sync (version 0.2.0)
CONF_PV_SOURCE = "pv_source"
PV_SOLCAST = "solcast"
PV_AKKUDOKTOR = "akkudoktor"
CONF_SOLCAST_TODAY = "solcast_today"
CONF_SOLCAST_TOMORROW = "solcast_tomorrow"
DEFAULT_SOLCAST_TODAY = "sensor.solcast_pv_forecast_prognose_heute"
DEFAULT_SOLCAST_TOMORROW = "sensor.solcast_pv_forecast_prognose_morgen"

PRICE_HA_TARIFF = "ha_tariff"
CONF_PRICE_BASE_ENTITY = "price_base_entity"
CONF_NNE_HT = "nne_ht"
CONF_NNE_ST = "nne_st"
CONF_NNE_NT = "nne_nt"
DEFAULT_PRICE_BASE_ENTITY = "input_number.aktueller_strom_arbeitspreis_pro_kwh"
DEFAULT_NNE_HT = 0.0878
DEFAULT_NNE_ST = 0.0670
DEFAULT_NNE_NT = 0.0182

SYNC_HOURS = 48

# Device control (version 0.3.0). Everything is off until the user enables it
# in the integration options and picks the entities.
CONF_CONTROL_ENABLED = "control_enabled"
CONF_CONTROL_MODE_SELECT = "control_mode_select"
CONF_CONTROL_MODE_MAP = "control_mode_map"
CONF_CONTROL_STOP_BUTTON = "control_stop_button"
CONF_CONTROL_STOP_AFTER_FORCED = "control_stop_after_forced"
EOS_MODE_FORCED_CHARGE = "FORCED_CHARGE"

# Battery wear cost (version 0.4.0): EUR per kWh throughput, written to EOS so it
# only charges from the grid when the price gain beats the wear.
CONF_WEAR_COST = "wear_cost_eur_kwh"
DEFAULT_WEAR_COST = 0.10

# Huawei forced charge via huawei_solar services (version 0.4.0), opt-in.
CONF_CONTROL_FORCED_ENABLED = "control_forced_enabled"
CONF_CONTROL_FORCED_DEVICE = "control_forced_device"
HUAWEI_DOMAIN = "huawei_solar"

# Home battery state of charge (version 0.7.2): sent to EOS with every sync so it
# does not plan the battery as empty. Override with the "battery_soc_entity" option.
CONF_BATTERY_SOC_ENTITY = "battery_soc_entity"
DEFAULT_BATTERY_SOC_ENTITY = "sensor.batteries_batterieladung"
BATTERY_SOC_KEY = "battery1-soc-factor"
