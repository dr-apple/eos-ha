"""Turn the active EOS instruction into device actions (optional, opt-in).

Pure helpers first (no Home Assistant imports needed for the tests), then the
decision function that returns the service calls to make. The coordinator runs
them after each plan refresh.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from .const import EOS_MODE_FORCED_CHARGE


def parse_mode_map(text: str | None) -> dict[str, str]:
    """Parse lines like 'NON_EXPORT=maximise_self_consumption' into a dict.

    Empty lines and lines without '=' or with an empty side are ignored.
    """
    mapping: dict[str, str] = {}
    for line in (text or "").splitlines():
        if "=" not in line:
            continue
        mode, option = (part.strip() for part in line.split("=", 1))
        if mode and option:
            mapping[mode] = option
    return mapping


def active_mode(plan: dict[str, Any] | None, now: datetime) -> str | None:
    """Return the EOS operation mode that is active now (the latest one that started)."""
    from .parse import actuator_states  # local import keeps the module light

    best: dict[str, Any] | None = None
    for slot in actuator_states(plan, now).values():
        current = slot.get("current")
        if current is None:
            continue
        if best is None or (current.get("execution_time") or "") > (best.get("execution_time") or ""):
            best = current
    if best is None:
        return None
    return best.get("operation_mode_id")


def decide_actions(
    mode: str | None,
    last_mode: str | None,
    options: dict[str, Any],
    select_state: str | None,
) -> list[tuple[str, str, dict[str, Any]]]:
    """Return the (domain, service, data) calls needed now. Each feature is separate.

    - Mode select: if enabled, an entity is set and the EOS mode has a mapped option,
      select that option when the entity is not already on it.
    - Stop button: if enabled and the option is set, press the button once when the
      plan leaves a forced charge (last_mode was FORCED_CHARGE, now it is not).
    """
    actions: list[tuple[str, str, dict[str, Any]]] = []
    if mode is None or not options.get("control_enabled"):
        return actions

    select_entity = options.get("control_mode_select")
    mapping = parse_mode_map(options.get("control_mode_map"))
    target = mapping.get(mode)
    if select_entity and target and select_state != target:
        actions.append(("select", "select_option", {"entity_id": select_entity, "option": target}))

    button = options.get("control_stop_button")
    if (
        button
        and options.get("control_stop_after_forced")
        and last_mode == EOS_MODE_FORCED_CHARGE
        and mode != EOS_MODE_FORCED_CHARGE
    ):
        actions.append(("button", "press", {"entity_id": button}))
    return actions


def forced_request(
    plan: dict[str, Any] | None, now: datetime, max_charge_w: float | None
) -> dict[str, Any] | None:
    """Return the forced-charge slot active now: duration in minutes and power in W.

    The slot lasts until the next instruction of the same actuator. The power is the
    EOS factor times the battery's maximum charge power.
    """
    from .parse import actuator_states, parse_time  # local import keeps the module light

    if not plan or not max_charge_w:
        return None
    for slot in actuator_states(plan, now).values():
        current = slot.get("current")
        if current is None or current.get("operation_mode_id") != EOS_MODE_FORCED_CHARGE:
            continue
        start = parse_time(current.get("execution_time"))
        nxt = slot.get("next")
        end = parse_time(nxt.get("execution_time")) if nxt else None
        if start is None:
            return None
        factor = float(current.get("operation_mode_factor") or 0.0)
        if factor <= 0:
            return None
        minutes = 60
        if end is not None:
            minutes = max(1, min(1440, int(((end - now).total_seconds() + 59) // 60)))
        return {
            "key": f"{current.get('execution_time')}|{factor}",
            "minutes": minutes,
            "power_w": round(factor * max_charge_w),
        }
    return None


def decide_forced_actions(
    plan: dict[str, Any] | None,
    now: datetime,
    last_mode: str | None,
    last_key: str | None,
    options: dict[str, Any],
    max_charge_w: float | None,
) -> tuple[list[tuple[str, str, dict[str, Any]]], str | None]:
    """Return the Huawei forced-charge calls and the new slot key to remember.

    Start the forced charge once per slot. Stop it when the plan leaves a forced
    charge. Nothing happens unless the switch is on and a battery device is set.
    """
    device = options.get("control_forced_device")
    if not options.get("control_forced_enabled") or not device:
        return [], None

    mode = active_mode(plan, now)
    actions: list[tuple[str, str, dict[str, Any]]] = []
    new_key = last_key
    if mode == EOS_MODE_FORCED_CHARGE:
        request = forced_request(plan, now, max_charge_w)
        if request and request["key"] != last_key:
            actions.append(
                (
                    "huawei_solar",
                    "forcible_charge",
                    {"device_id": device, "duration": request["minutes"], "power": str(request["power_w"])},
                )
            )
            new_key = request["key"]
    else:
        new_key = None
        if last_mode == EOS_MODE_FORCED_CHARGE:
            actions.append(("huawei_solar", "stop_forcible_charge", {"device_id": device}))
    return actions, new_key
