"""Sensors: readsb's statistics, and the feeder computer's health from the status agent."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    SIGNAL_STRENGTH_DECIBELS,
    SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
    EntityCategory,
    UnitOfLength,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .coordinator import FeederConfigEntry, FeederCoordinator
from .entity import FeederEntity

DBFS = "dBFS"
MESSAGES_PER_SECOND = "msg/s"
# Uptime moves a little between polls; only move the boot time when it jumps.
BOOT_TIME_TOLERANCE = timedelta(seconds=120)


def _num(value: Any) -> float | None:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def _int(value: Any) -> int | None:
    return int(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def _last_min(stats: dict[str, Any]) -> dict[str, Any]:
    m = stats.get("last1min")
    return m if isinstance(m, dict) else {}


def _local(stats: dict[str, Any]) -> dict[str, Any]:
    local = _last_min(stats).get("local")
    return local if isinstance(local, dict) else {}


def messages_per_second(stats: dict[str, Any]) -> float | None:
    """Valid messages per second over readsb's last minute."""
    m = _last_min(stats)
    count = _num(m.get("messages_valid", m.get("messages")))
    start, end = _num(m.get("start")), _num(m.get("end"))
    if count is None or start is None or end is None or end <= start:
        return None
    return round(count / (end - start), 1)


def aircraft_total(stats: dict[str, Any]) -> int | None:
    """Aircraft readsb knows right now."""
    with_pos, without = (
        _int(stats.get("aircraft_with_pos")),
        _int(stats.get("aircraft_without_pos")),
    )
    if with_pos is None and without is None:
        return None
    return (with_pos or 0) + (without or 0)


def aircraft_mlat(stats: dict[str, Any]) -> int | None:
    """Aircraft placed by multilateration."""
    by_type = stats.get("aircraft_count_by_type")
    return _int(by_type.get("mlat")) if isinstance(by_type, dict) else None


def strong_signals(stats: dict[str, Any]) -> float | None:
    """Share of messages above -3 dBFS: a high share means the gain is too high."""
    local = _local(stats)
    strong = _num(local.get("strong_signals"))
    accepted = local.get("accepted")
    total = sum(accepted) if isinstance(accepted, list) and accepted else None
    if strong is None or not total:
        return None
    return round(100 * strong / total, 1)


@dataclass(frozen=True, kw_only=True)
class FeederSensorDescription(SensorEntityDescription):
    """How to read one sensor."""

    value_fn: Callable[[FeederCoordinator], Any]


STATS_SENSORS: tuple[FeederSensorDescription, ...] = (
    FeederSensorDescription(
        key="messages",
        native_unit_of_measurement=MESSAGES_PER_SECOND,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda c: messages_per_second(c.data.stats),
    ),
    FeederSensorDescription(
        key="aircraft",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda c: aircraft_total(c.data.stats),
    ),
    FeederSensorDescription(
        key="aircraft_with_position",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda c: _int(c.data.stats.get("aircraft_with_pos")),
    ),
    FeederSensorDescription(
        key="aircraft_mlat",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda c: aircraft_mlat(c.data.stats),
    ),
    FeederSensorDescription(
        key="max_range",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.METERS,
        suggested_unit_of_measurement=UnitOfLength.KILOMETERS,
        suggested_display_precision=0,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda c: _num(_last_min(c.data.stats).get("max_distance")),
    ),
    FeederSensorDescription(
        key="signal",
        native_unit_of_measurement=DBFS,
        suggested_display_precision=1,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda c: _num(_local(c.data.stats).get("signal")),
    ),
    FeederSensorDescription(
        key="peak_signal",
        native_unit_of_measurement=DBFS,
        suggested_display_precision=1,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda c: _num(_local(c.data.stats).get("peak_signal")),
    ),
    FeederSensorDescription(
        key="noise",
        native_unit_of_measurement=DBFS,
        suggested_display_precision=1,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda c: _num(_local(c.data.stats).get("noise")),
    ),
    FeederSensorDescription(
        key="strong_signals",
        native_unit_of_measurement=PERCENTAGE,
        suggested_display_precision=1,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda c: strong_signals(c.data.stats),
    ),
    FeederSensorDescription(
        key="gain",
        native_unit_of_measurement=SIGNAL_STRENGTH_DECIBELS,
        suggested_display_precision=1,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda c: _num(c.data.stats.get("gain_db")),
    ),
)


def host_value(coordinator: FeederCoordinator, key: str) -> Any:
    """A value from the agent's "host" section (the feeder computer)."""
    agent = coordinator.agent or {}
    host = agent.get("host")
    return host.get(key) if isinstance(host, dict) else None


HOST_SENSORS: tuple[FeederSensorDescription, ...] = (
    FeederSensorDescription(
        key="cpu_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        suggested_display_precision=1,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda c: _num(host_value(c, "cpu_temp_c")),
    ),
    FeederSensorDescription(
        key="cpu_usage",
        native_unit_of_measurement=PERCENTAGE,
        suggested_display_precision=0,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda c: _num(host_value(c, "cpu_pct")),
    ),
    FeederSensorDescription(
        key="memory_usage",
        native_unit_of_measurement=PERCENTAGE,
        suggested_display_precision=0,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda c: _num(host_value(c, "mem_used_pct")),
    ),
    FeederSensorDescription(
        key="disk_usage",
        native_unit_of_measurement=PERCENTAGE,
        suggested_display_precision=0,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda c: _num(host_value(c, "disk_used_pct")),
    ),
    FeederSensorDescription(
        key="wifi_signal",
        device_class=SensorDeviceClass.SIGNAL_STRENGTH,
        native_unit_of_measurement=SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda c: _num(host_value(c, "wifi_dbm")),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FeederConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the sensors; the computer's health once the agent reports it."""
    coordinator = entry.runtime_data
    async_add_entities(FeederStatsSensor(coordinator, d) for d in STATS_SENSORS)

    added = False

    @callback
    def _add_host_sensors() -> None:
        nonlocal added
        agent = coordinator.data.agent
        if added or not agent or not isinstance(agent.get("host"), dict):
            return
        added = True
        entities: list[SensorEntity] = [FeederHostSensor(coordinator, d) for d in HOST_SENSORS]
        entities.append(FeederBootSensor(coordinator))
        async_add_entities(entities)

    _add_host_sensors()
    entry.async_on_unload(coordinator.async_add_listener(_add_host_sensors))


class FeederStatsSensor(FeederEntity, SensorEntity):
    """A value from readsb's stats.json."""

    entity_description: FeederSensorDescription

    def __init__(self, coordinator: FeederCoordinator, description: FeederSensorDescription):
        """Remember what to read."""
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def available(self) -> bool:
        """Only while readsb is still writing its statistics."""
        return super().available and self.coordinator.stats_fresh

    @property
    def native_value(self) -> Any:
        """Current value."""
        return self.entity_description.value_fn(self.coordinator)


class FeederHostSensor(FeederStatsSensor):
    """A value of the feeder computer, from the status agent."""

    @property
    def available(self) -> bool:
        """Only while the agent's file is recent."""
        return self.coordinator.last_update_success and self.coordinator.agent is not None


class FeederBootSensor(FeederEntity, SensorEntity):
    """When the feeder computer last started."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: FeederCoordinator) -> None:
        """No boot time known yet."""
        super().__init__(coordinator, "last_boot")
        self._boot: datetime | None = None

    @property
    def available(self) -> bool:
        """Only while the agent's file is recent."""
        return self.coordinator.last_update_success and self.coordinator.agent is not None

    @property
    def native_value(self) -> datetime | None:
        """Boot time, steady across polls."""
        agent = self.coordinator.agent or {}
        uptime, t = _num(host_value(self.coordinator, "uptime_s")), _num(agent.get("t"))
        if uptime is None or t is None:
            return self._boot
        boot = dt_util.utc_from_timestamp(t - uptime)
        if self._boot is None or abs(boot - self._boot) > BOOT_TIME_TOLERANCE:
            self._boot = boot
        return self._boot
