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
