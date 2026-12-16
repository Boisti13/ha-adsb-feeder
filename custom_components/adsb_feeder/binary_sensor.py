"""Binary sensors: receiving, one per network fed, MLAT, the stick, the computer's power."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import slugify

from .const import network_name
from .coordinator import FeederConfigEntry, FeederCoordinator
from .entity import FeederEntity
from .sensor import host_value, messages_per_second

# vcgencmd get_throttled bits (Raspberry Pi)
UNDER_VOLTAGE_NOW, THROTTLED_NOW = 0x1, 0x4
UNDER_VOLTAGE_SINCE_BOOT, THROTTLED_SINCE_BOOT = 0x10000, 0x40000


def receiving(coordinator: FeederCoordinator) -> bool:
    """Readsb is writing statistics and hears messages."""
    rate = messages_per_second(coordinator.data.stats)
    return coordinator.stats_fresh and bool(rate)


def throttled_bits(coordinator: FeederCoordinator) -> int | None:
    """The Raspberry Pi's throttled flags, if the agent reports them."""
    value = host_value(coordinator, "throttled")
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def agent_list(coordinator: FeederCoordinator, key: str) -> list[dict[str, Any]]:
    """A list from the agent's file (feeds, mlat), entries with a name only."""
    agent = coordinator.agent or {}
    items = agent.get(key)
    if not isinstance(items, list):
        return []
    return [i for i in items if isinstance(i, dict) and isinstance(i.get("network"), str)]


def network_view(coordinator: FeederCoordinator, network: str) -> dict[str, Any]:
    """What the network's own API says about this feeder (adsb.fi, adsb.lol)."""
    remote = (coordinator.agent or {}).get("remote")
    networks = remote.get("networks") if isinstance(remote, dict) else None
    view = networks.get(network) if isinstance(networks, dict) else None
    return view if isinstance(view, dict) else {}


def problems(coordinator: FeederCoordinator) -> list[str]:
    """Everything that is wrong with the feeder right now."""
    out: list[str] = []
    if not coordinator.stats_fresh:
        out.append("readsb not running")
    elif not receiving(coordinator):
        out.append("no messages")
    for key, up in (coordinator.data.connectors or {}).items():
        if not up:
            out.append(f"feed to {network_name(key.rsplit(':', 1)[0])} down")
    agent = coordinator.agent
    if coordinator.agent_missing:
        out.append("status agent silent")
    if agent:
        if agent.get("stick") is False:
            out.append("stick missing")
        out.extend(
            f"MLAT {m['network']} {m.get('state')}"
            for m in agent_list(coordinator, "mlat")
            if m.get("state") != "active"
        )
        bits = throttled_bits(coordinator)
        if bits is not None and bits & UNDER_VOLTAGE_NOW:
            out.append("under-voltage")
        if bits is not None and bits & THROTTLED_NOW:
            out.append("throttled")
    return out


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FeederConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the binary sensors; per-network ones as the feeder reports them."""
    coordinator = entry.runtime_data
    async_add_entities([ReceivingSensor(coordinator), ProblemSensor(coordinator)])

    known: set[str] = set()

    @callback
    def _add_new() -> None:
        new: list[BinarySensorEntity] = []
        for key in coordinator.data.connectors or {}:
            if f"feed:{key}" not in known:
                known.add(f"feed:{key}")
                new.append(FeedSensor(coordinator, key))
        for m in agent_list(coordinator, "mlat"):
            if f"mlat:{m['network']}" not in known:
                known.add(f"mlat:{m['network']}")
                new.append(MlatSensor(coordinator, m["network"]))
        agent = coordinator.agent
        if agent and isinstance(agent.get("stick"), bool) and "stick" not in known:
            known.add("stick")
            new.append(StickSensor(coordinator))
        if throttled_bits(coordinator) is not None and "power" not in known:
            known.add("power")
            new += [
                PowerSensor(
                    coordinator, "under_voltage", UNDER_VOLTAGE_NOW, UNDER_VOLTAGE_SINCE_BOOT
                ),
                PowerSensor(coordinator, "throttled", THROTTLED_NOW, THROTTLED_SINCE_BOOT),
            ]
        if new:
            async_add_entities(new)

    _add_new()
    entry.async_on_unload(coordinator.async_add_listener(_add_new))


class ReceivingSensor(FeederEntity, BinarySensorEntity):
    """On while readsb writes statistics and hears messages."""

    _attr_device_class = BinarySensorDeviceClass.RUNNING

    def __init__(self, coordinator: FeederCoordinator) -> None:
        """One per feeder."""
        super().__init__(coordinator, "receiving")

    @property
    def is_on(self) -> bool:
        """Receiving."""
        return receiving(self.coordinator)


class ProblemSensor(FeederEntity, BinarySensorEntity):
    """On while anything is wrong; the reasons are an attribute."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, coordinator: FeederCoordinator) -> None:
        """One per feeder."""
        super().__init__(coordinator, "problem")

    @property
    def is_on(self) -> bool:
        """Something is wrong."""
        return bool(problems(self.coordinator))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """What is wrong."""
        return {"problems": problems(self.coordinator)}


class FeedSensor(FeederEntity, BinarySensorEntity):
    """readsb's connection to one network (from stats.prom)."""

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY

    def __init__(self, coordinator: FeederCoordinator, key: str) -> None:
        """key: host:port of the connector."""
        super().__init__(coordinator, f"feed_{slugify(key)}")
        self._key = key
        self._host = key.rsplit(":", 1)[0]
        self._network = network_name(self._host)
        self._attr_translation_key = "feed"
        self._attr_translation_placeholders = {"network": self._network}

    @property
    def available(self) -> bool:
        """Only while readsb still lists this connection."""
        connectors = self.coordinator.data.connectors or {}
        return super().available and self._key in connectors

    @property
    def is_on(self) -> bool | None:
        """Connected."""
        up = (self.coordinator.data.connectors or {}).get(self._key)
        return None if up is None else up > 0

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Server, data rate (agent) and what the network itself sees."""
        attrs: dict[str, Any] = {"server": self._key}
        for feed in agent_list(self.coordinator, "feeds"):
            if feed.get("host") == self._host and feed.get("bytes_per_s") is not None:
                attrs["bytes_per_second"] = feed["bytes_per_s"]
        view = network_view(self.coordinator, self._network)
        if "feeding" in view:
            attrs["network_sees_feed"] = view["feeding"]
        if view.get("messages_per_s") is not None:
            attrs["network_messages_per_second"] = round(view["messages_per_s"], 1)
        return attrs


class MlatSensor(FeederEntity, BinarySensorEntity):
    """The mlat-client for one network (from the agent)."""

    _attr_device_class = BinarySensorDeviceClass.RUNNING

    def __init__(self, coordinator: FeederCoordinator, network: str) -> None:
        """One per network in the agent's mlat list."""
        super().__init__(coordinator, f"mlat_{slugify(network)}")
        self._network = network
        self._attr_translation_key = "mlat"
        self._attr_translation_placeholders = {"network": network}

    def _entry(self) -> dict[str, Any] | None:
        return next(
            (m for m in agent_list(self.coordinator, "mlat") if m["network"] == self._network),
            None,
        )

    @property
    def available(self) -> bool:
        """Only while the agent is recent and still lists it."""
        return self.coordinator.last_update_success and self._entry() is not None

    @property
    def is_on(self) -> bool | None:
        """Client running."""
        entry = self._entry()
        return None if entry is None else entry.get("state") == "active"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Service state and whether the network sees MLAT from this feeder."""
        entry = self._entry() or {}
        attrs: dict[str, Any] = {"service": entry.get("state")}
        view = network_view(self.coordinator, self._network)
        if "mlat" in view:
            attrs["network_sees_mlat"] = view["mlat"]
        return attrs


class StickSensor(FeederEntity, BinarySensorEntity):
    """The SDR stick is on the feeder's USB (from the agent)."""

    _attr_device_class = BinarySensorDeviceClass.PLUG
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: FeederCoordinator) -> None:
        """One per feeder."""
        super().__init__(coordinator, "stick")

    @property
    def available(self) -> bool:
        """Only while the agent is recent."""
        return self.coordinator.last_update_success and self.coordinator.agent is not None

    @property
    def is_on(self) -> bool | None:
        """Plugged in."""
        stick = (self.coordinator.agent or {}).get("stick")
        return stick if isinstance(stick, bool) else None


class PowerSensor(FeederEntity, BinarySensorEntity):
    """A Raspberry Pi power flag: under-voltage or throttling, now (since boot as attribute)."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, coordinator: FeederCoordinator, key: str, now: int, since_boot: int):
        """Which bits to read."""
        super().__init__(coordinator, key)
        self._now, self._since_boot = now, since_boot

    @property
    def available(self) -> bool:
        """Only while the agent is recent and reports the flags."""
        return self.coordinator.last_update_success and throttled_bits(self.coordinator) is not None

    @property
    def is_on(self) -> bool | None:
        """Happening now."""
        bits = throttled_bits(self.coordinator)
        return None if bits is None else bool(bits & self._now)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Whether it happened since the last boot, and the raw flags."""
        bits = throttled_bits(self.coordinator) or 0
        return {"since_boot": bool(bits & self._since_boot), "flags": f"0x{bits:x}"}
