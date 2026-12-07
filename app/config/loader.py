
"""Caricamento e validazione della configurazione Davis Weather Collector."""

import math
from pathlib import Path
from typing import Any

import yaml


class ConfigurationError(ValueError):
    """Errore nella configurazione dell'applicazione."""


DEFAULT_CONFIG_PATH = Path(__file__).resolve().parent / "config.yaml"

SUPPORTED_RAIN_RESOLUTIONS_MM = (0.2, 0.254)


def _positive_number(value: Any, name: str) -> float:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        or value <= 0
    ):
        raise ConfigurationError(
            f"{name} deve essere un numero positivo e finito."
        )

    return float(value)


def _load_mqtt_config(config: dict[str, Any]) -> dict[str, Any]:
    mqtt = config.get("mqtt", {})

    if not isinstance(mqtt, dict):
        raise ConfigurationError(
            "La sezione 'mqtt' deve essere una mappa YAML."
        )

    enabled = mqtt.get("enabled", False)

    if not isinstance(enabled, bool):
        raise ConfigurationError("mqtt.enabled deve essere true oppure false.")

    host = mqtt.get("host")

    if enabled and (not isinstance(host, str) or not host.strip()):
        raise ConfigurationError(
            "mqtt.host è obbligatorio quando MQTT è abilitato."
        )

    if host is not None and not isinstance(host, str):
        raise ConfigurationError("mqtt.host deve essere una stringa.")

    port = mqtt.get("port", 1883)

    if isinstance(port, bool) or not isinstance(port, int):
        raise ConfigurationError("mqtt.port deve essere un numero intero.")

    if not 1 <= port <= 65535:
        raise ConfigurationError(
            "mqtt.port deve essere compresa tra 1 e 65535."
        )

    qos = mqtt.get("qos", 1)

    if isinstance(qos, bool) or qos not in (0, 1, 2):
        raise ConfigurationError("mqtt.qos deve essere 0, 1 oppure 2.")

    retain = mqtt.get("retain", True)

    if not isinstance(retain, bool):
        raise ConfigurationError("mqtt.retain deve essere true oppure false.")

    client_id = mqtt.get("client_id", "davis-weather-collector")

    if not isinstance(client_id, str) or not client_id.strip():
        raise ConfigurationError("mqtt.client_id non valido.")

    topic_prefix = mqtt.get("topic_prefix", "davis_vantage_vue")
    discovery_prefix = mqtt.get("discovery_prefix", "homeassistant")

    for name, value in (
        ("mqtt.topic_prefix", topic_prefix),
        ("mqtt.discovery_prefix", discovery_prefix),
    ):
        if (
            not isinstance(value, str)
            or not value.strip()
            or "+" in value
            or "#" in value
        ):
            raise ConfigurationError(f"{name} non valido.")

    username = mqtt.get("username")
    password = mqtt.get("password")

    if username is not None and not isinstance(username, str):
        raise ConfigurationError("mqtt.username deve essere una stringa.")

    if password is not None and not isinstance(password, str):
        raise ConfigurationError("mqtt.password deve essere una stringa.")

    return {
        "enabled": enabled,
        "host": host.strip() if isinstance(host, str) else None,
        "port": port,
        "username": username,
        "password": password,
        "client_id": client_id.strip(),
        "topic_prefix": topic_prefix.strip(),
        "discovery_prefix": discovery_prefix.strip(),
        "qos": qos,
        "retain": retain,
        "keepalive": _positive_number(
            mqtt.get("keepalive", 30),
            "mqtt.keepalive",
        ),
        "connect_timeout": _positive_number(
            mqtt.get("connect_timeout", 10),
            "mqtt.connect_timeout",
        ),
    }


def _load_collector_config(config: dict[str, Any]) -> dict[str, Any]:
    collector = config.get("collector", {})

    if not isinstance(collector, dict):
        raise ConfigurationError(
            "La sezione 'collector' deve essere una mappa YAML."
        )

    interval = collector.get("interval_seconds", 60)

    if (
        isinstance(interval, bool)
        or not isinstance(interval, (int, float))
        or not math.isfinite(interval)
        or interval < 5
    ):
        raise ConfigurationError(
            "collector.interval_seconds deve essere un numero "
            "finito maggiore o uguale a 5."
        )

    return {"interval_seconds": float(interval)}

def load_config(path: str | Path = DEFAULT_CONFIG_PATH) -> dict[str, Any]:
    """Carica e valida la configurazione YAML."""

    config_path = Path(path).expanduser()

    if not config_path.is_file():
        raise ConfigurationError(
            f"File di configurazione non trovato: {config_path}"
        )

    try:
        with config_path.open("r", encoding="utf-8") as file:
            config = yaml.safe_load(file)
    except yaml.YAMLError as exc:
        raise ConfigurationError(
            f"File YAML non valido: {config_path}: {exc}"
        ) from exc
    except OSError as exc:
        raise ConfigurationError(
            f"Impossibile leggere la configurazione: {exc}"
        ) from exc

    if not isinstance(config, dict):
        raise ConfigurationError(
            "La configurazione deve contenere una mappa YAML."
        )

    weatherlink = config.get("weatherlink")

    if not isinstance(weatherlink, dict):
        raise ConfigurationError(
            "Sezione 'weatherlink' mancante o non valida."
        )

    host = weatherlink.get("host")
    port = weatherlink.get("port")
    timeout = weatherlink.get("timeout")

    if not isinstance(host, str) or not host.strip():
        raise ConfigurationError(
            "weatherlink.host deve essere una stringa non vuota."
        )

    if isinstance(port, bool) or not isinstance(port, int):
        raise ConfigurationError(
            "weatherlink.port deve essere un numero intero."
        )

    if not 1 <= port <= 65535:
        raise ConfigurationError(
            "weatherlink.port deve essere compresa tra 1 e 65535."
        )

    timeout = _positive_number(timeout, "weatherlink.timeout")

    sensors = config.get("sensors")

    if not isinstance(sensors, dict):
        raise ConfigurationError(
            "Sezione 'sensors' mancante o non valida."
        )

    rain_resolution = sensors.get("rain_resolution_mm")

    if (
        isinstance(rain_resolution, bool)
        or not isinstance(rain_resolution, (int, float))
        or not math.isfinite(rain_resolution)
    ):
        raise ConfigurationError(
            "sensors.rain_resolution_mm deve essere un numero valido."
        )

    if not any(
        math.isclose(
            rain_resolution,
            supported,
            rel_tol=0,
            abs_tol=0.000001,
        )
        for supported in SUPPORTED_RAIN_RESOLUTIONS_MM
    ):
        raise ConfigurationError(
            "sensors.rain_resolution_mm deve essere 0.2 oppure 0.254."
        )

    return {
        "weatherlink": {
            "host": host.strip(),
            "port": port,
            "timeout": timeout,
        },
        "sensors": {
            "rain_resolution_mm": float(rain_resolution),
        },
        "mqtt": _load_mqtt_config(config),
        "collector": _load_collector_config(config),
    }

