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
