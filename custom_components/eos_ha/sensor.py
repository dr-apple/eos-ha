"""Sensors for the EOS integration.

Summary sensors show plan metadata and totals. One mode sensor per controlled
device (actuator) shows the operation mode that is active now.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfEnergy
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .coordinator import EosCoordinator
from .parse import actuator_states, parse_time


@dataclass(frozen=True, kw_only=True)
class EosSummaryDescription(SensorEntityDescription):
    """Describes a summary sensor and how to read its value."""

    value_fn: Callable[[dict[str, Any] | None, dict[str, Any] | None], Any]


def _eur(sol: dict[str, Any] | None, key: str) -> float | None:
    """Return a EUR amount rounded to cents, or None if EOS has no value."""
    value = (sol or {}).get(key)
    return round(value, 2) if isinstance(value, (int, float)) else None


SUMMARY_SENSORS: tuple[EosSummaryDescription, ...] = (
    EosSummaryDescription(
        key="plan_generated",
        translation_key="plan_generated",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda plan, sol: parse_time((plan or {}).get("generated_at")),
    ),
    EosSummaryDescription(
        key="plan_valid_until",
        translation_key="plan_valid_until",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda plan, sol: parse_time((plan or {}).get("valid_until")),
    ),
    EosSummaryDescription(
        key="total_costs",
        translation_key="total_costs",
        native_unit_of_measurement="EUR",
        state_class=SensorStateClass.TOTAL,
        suggested_display_precision=2,
        value_fn=lambda plan, sol: _eur(sol, "total_costs_amt"),
    ),
    EosSummaryDescription(
        key="total_revenues",
        translation_key="total_revenues",
        native_unit_of_measurement="EUR",
        state_class=SensorStateClass.TOTAL,
        suggested_display_precision=2,
        value_fn=lambda plan, sol: _eur(sol, "total_revenues_amt"),
    ),
    EosSummaryDescription(
        key="total_losses",
        translation_key="total_losses",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.WATT_HOUR,
        state_class=SensorStateClass.TOTAL,
        value_fn=lambda plan, sol: (sol or {}).get("total_losses_energy_wh"),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Create summary sensors and track devices that appear in plans."""
    coordinator: EosCoordinator = entry.runtime_data

    async_add_entities(EosSummarySensor(coordinator, entry, d) for d in SUMMARY_SENSORS)

    known: set[str] = set()

    @callback
    def _add_new_actuators() -> None:
        plan = coordinator.data.plan if coordinator.data else None
        new = [a for a in _actuator_ids(plan) if a not in known]
        if not new:
            return
        known.update(new)
        async_add_entities(EosModeSensor(coordinator, entry, actuator) for actuator in new)

    _add_new_actuators()
    entry.async_on_unload(coordinator.async_add_listener(_add_new_actuators))


def _actuator_ids(plan: dict[str, Any] | None) -> list[str]:
    ids: list[str] = []
    for instruction in (plan or {}).get("instructions") or []:
        actuator = instruction.get("actuator_id") or instruction.get("resource_id")
        if actuator and actuator not in ids:
            ids.append(actuator)
    return ids


class _EosBase(CoordinatorEntity[EosCoordinator], SensorEntity):
    _attr_has_entity_name = True

    def __init__(self, coordinator: EosCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name="EOS",
            manufacturer="Akkudoktor",
            model="EOS",
        )


class EosSummarySensor(_EosBase):
    """Plan metadata and totals."""

    entity_description: EosSummaryDescription

    def __init__(
        self,
        coordinator: EosCoordinator,
        entry: ConfigEntry,
        description: EosSummaryDescription,
    ) -> None:
        super().__init__(coordinator, entry)
        self.entity_description = description
        self._attr_unique_id = f"{entry.entry_id}_{description.key}"

    @property
    def native_value(self) -> Any:
        data = self.coordinator.data
        plan = data.plan if data else None
        solution = data.solution if data else None
        return self.entity_description.value_fn(plan, solution)


class EosModeSensor(_EosBase):
    """Operation mode that is active now for one controlled device."""

    _attr_translation_key = "device_mode"

    def __init__(self, coordinator: EosCoordinator, entry: ConfigEntry, actuator: str) -> None:
        super().__init__(coordinator, entry)
        self._actuator = actuator
        self._attr_unique_id = f"{entry.entry_id}_mode_{actuator}"
        self._attr_translation_placeholders = {"device": actuator}

    def _state_pair(self) -> dict[str, Any]:
        data = self.coordinator.data
        plan = data.plan if data else None
        return actuator_states(plan, dt_util.now()).get(self._actuator, {})

    @property
    def native_value(self) -> str | None:
        current = self._state_pair().get("current")
        return current.get("operation_mode_id") if current else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        pair = self._state_pair()
        current = pair.get("current") or {}
        nxt = pair.get("next") or {}
        return {
            "operation_mode_factor": current.get("operation_mode_factor"),
            "since": current.get("execution_time"),
            "next_mode": nxt.get("operation_mode_id"),
            "next_change": nxt.get("execution_time"),
            "next_mode_factor": nxt.get("operation_mode_factor"),
            "abnormal_condition": current.get("abnormal_condition"),
        }
