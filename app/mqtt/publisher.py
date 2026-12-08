"""Publisher MQTT con Home Assistant Discovery per Davis Vantage Vue."""

import json
import math
import threading
from collections.abc import Mapping

import paho.mqtt.client as mqtt


DEVICE_ID = "davis_vantage_vue"
DEVICE_NAME = "Davis Vantage Vue"
MANUFACTURER = "Davis Instruments"
MODEL = "Vantage Vue"
SOFTWARE_VERSION = "LOOP2"

SENSORS = {
    "temperature_inside_c": ("Temperatura interna", "°C", "temperature", "measurement"),
    "humidity_inside_pct": ("Umidità interna", "%", "humidity", "measurement"),
    "temperature_outside_c": ("Temperatura esterna", "°C", "temperature", "measurement"),
    "humidity_outside_pct": ("Umidità esterna", "%", "humidity", "measurement"),
    "pressure_hpa": ("Pressione barometrica", "hPa", "atmospheric_pressure", "measurement"),
    "absolute_pressure_hpa": ("Pressione assoluta", "hPa", "atmospheric_pressure", "measurement"),
    "altimeter_setting_hpa": ("Impostazione altimetrica", "hPa", "atmospheric_pressure", "measurement"),
    "wind_speed_kmh": ("Velocità vento", "km/h", "wind_speed", "measurement"),
    "wind_direction_deg": ("Direzione vento", "°", "wind_direction", "measurement"),
    "wind_speed_10min_kmh": ("Velocità media vento 10 min", "km/h", "wind_speed", "measurement"),
    "wind_speed_2min_kmh": ("Velocità media vento 2 min", "km/h", "wind_speed", "measurement"),
    "wind_gust_10min_kmh": ("Raffica vento 10 min", "km/h", "wind_speed", "measurement"),
    "wind_gust_direction_10min_deg": ("Direzione raffica 10 min", "°", "wind_direction", "measurement"),
    "dew_point_c": ("Punto di rugiada", "°C", "temperature", "measurement"),
    "heat_index_c": ("Indice di calore", "°C", "temperature", "measurement"),
    "wind_chill_c": ("Temperatura percepita dal vento", "°C", "temperature", "measurement"),
    "thsw_index_c": ("Indice THSW", "°C", "temperature", "measurement"),
    "rain_rate_mm_h": ("Intensità pioggia", "mm/h", "precipitation_intensity", "measurement"),
    "storm_rain_mm": ("Pioggia temporale", "mm", "precipitation", "measurement"),
    "daily_rain_mm": ("Pioggia giornaliera", "mm", "precipitation", "measurement"),
    "rain_15min_mm": ("Pioggia ultimi 15 minuti", "mm", "precipitation", "measurement"),
    "rain_1hour_mm": ("Pioggia ultima ora", "mm", "precipitation", "measurement"),
    "rain_24hour_mm": ("Pioggia ultime 24 ore", "mm", "precipitation", "measurement"),
    "uv_index": ("Indice UV", None, None, "measurement"),
    "solar_radiation_w_m2": ("Radiazione solare", "W/m²", "irradiance", "measurement"),
}


class MqttError(Exception):
    """Errore durante la pubblicazione MQTT."""


class MqttConfigurationError(MqttError):
    """Configurazione MQTT non valida."""


class MqttPublisher:
    """Gestisce MQTT e Home Assistant Discovery."""

    def __init__(self, config: Mapping):
        if not isinstance(config, Mapping):
            raise MqttConfigurationError("La configurazione MQTT deve essere una mappa")

        self.host = config.get("host")
        self.port = config.get("port", 1883)
        self.username = config.get("username")
        self.password = config.get("password")
        self.client_id = config.get("client_id", "davis-weather-collector")
        self.topic_prefix = config.get("topic_prefix", DEVICE_ID)
        self.discovery_prefix = config.get("discovery_prefix", "homeassistant")
        self.qos = config.get("qos", 1)
        self.retain = config.get("retain", True)
        self.keepalive = config.get("keepalive", 30)
        self.connect_timeout = config.get("connect_timeout", 10)

        if not isinstance(self.host, str) or not self.host.strip():
            raise MqttConfigurationError("host MQTT obbligatorio")

        if isinstance(self.port, bool) or not isinstance(self.port, int) or not 1 <= self.port <= 65535:
            raise MqttConfigurationError("port MQTT non valida")

        if isinstance(self.qos, bool) or self.qos not in (0, 1, 2):
            raise MqttConfigurationError("qos deve essere 0, 1 oppure 2")

        if not isinstance(self.client_id, str) or not self.client_id.strip():
            raise MqttConfigurationError("client_id non valido")

        for name, value in (
            ("topic_prefix", self.topic_prefix),
            ("discovery_prefix", self.discovery_prefix),
        ):
            if not isinstance(value, str) or not value.strip() or "+" in value or "#" in value:
                raise MqttConfigurationError(f"{name} non valido")

        for name, value in (
            ("keepalive", self.keepalive),
            ("connect_timeout", self.connect_timeout),
        ):
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise MqttConfigurationError(f"{name} non valido")
            if not math.isfinite(value) or value <= 0:
                raise MqttConfigurationError(f"{name} deve essere positivo")

        if self.username is not None and not isinstance(self.username, str):
            raise MqttConfigurationError("username deve essere una stringa")

        if self.password is not None and not isinstance(self.password, str):
            raise MqttConfigurationError("password deve essere una stringa")

        self.host = self.host.strip()
        self.connected = threading.Event()
        self.client = None

        self.state_topic = f"{self.topic_prefix}/state"
        self.availability_topic = f"{self.topic_prefix}/availability"

    def _publish(self, topic, payload, retain=True):
        info = self.client.publish(
            topic,
            payload,
            qos=self.qos,
            retain=retain,
        )

        if info.rc != mqtt.MQTT_ERR_SUCCESS:
            raise MqttError(f"Pubblicazione MQTT fallita sul topic {topic}")

        info.wait_for_publish(timeout=self.connect_timeout)

        if not info.is_published():
            raise MqttError(f"Timeout pubblicazione MQTT sul topic {topic}")

    def _discovery_payload(self, key, definition):
        name, unit, device_class, state_class = definition
        unique_id = f"{DEVICE_ID}_{key}"

        payload = {
            "name": name,
            "unique_id": unique_id,
            "state_topic": self.state_topic,
            "value_template": (
                f"{{{{ value_json.{key} "
                f"if value_json.{key} is not none else '' }}}}"
            ),
            "availability_topic": self.availability_topic,
            "payload_available": "online",
            "payload_not_available": "offline",
            "device": {
                "identifiers": [DEVICE_ID],
                "name": DEVICE_NAME,
                "manufacturer": MANUFACTURER,
                "model": MODEL,
                "sw_version": SOFTWARE_VERSION,
            },
        }

        if unit is not None:
            payload["unit_of_measurement"] = unit

        if device_class is not None:
            payload["device_class"] = device_class

        if state_class is not None:
            payload["state_class"] = state_class

        return payload

    def _publish_discovery(self):
        for key, definition in SENSORS.items():
            topic = (
                f"{self.discovery_prefix}/sensor/"
                f"{DEVICE_ID}/{key}/config"
            )
            payload = json.dumps(
                self._discovery_payload(key, definition),
                ensure_ascii=False,
            )
            self._publish(topic, payload, retain=True)

    def connect(self):
        """Connette al broker, imposta la disponibilità e registra i sensori."""
        try:
            self.client = mqtt.Client(
                callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
                client_id=self.client_id,
                protocol=mqtt.MQTTv311,
            )

            if self.username is not None or self.password is not None:
                self.client.username_pw_set(self.username, self.password)

            self.client.will_set(
                self.availability_topic,
                payload="offline",
                qos=self.qos,
                retain=True,
            )

            def on_connect(client, userdata, flags, reason_code, properties):
                if reason_code == 0:
                    self.connected.set()
                else:
                    self.connected.clear()

            self.client.on_connect = on_connect
            self.client.connect(
                self.host,
                self.port,
                keepalive=int(self.keepalive),
            )
            self.client.loop_start()

            if not self.connected.wait(timeout=self.connect_timeout):
                raise MqttError("Timeout durante la connessione al broker MQTT")

            if not self.client.is_connected():
                raise MqttError("Connessione al broker MQTT rifiutata")

            self._publish(self.availability_topic, "online")
            self._publish_discovery()

        except MqttError:
            self.disconnect()
            raise
        except (OSError, ValueError, RuntimeError) as exc:
            self.disconnect()
            raise MqttError(f"Connessione MQTT non riuscita: {exc}") from exc

    def publish_measurements(self, measurements: Mapping):
        """Pubblica tutte le misure in un unico messaggio JSON."""
        if not isinstance(measurements, Mapping):
            raise ValueError("measurements deve essere una mappa")

        if self.client is None or not self.client.is_connected():
            raise MqttError("Publisher MQTT non connesso")

        payload_data = {}

        for key in SENSORS:
            value = measurements.get(key)

            if value is None:
                payload_data[key] = None
                continue

            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError(f"Valore non numerico per {key}")

            if not math.isfinite(value):
                raise ValueError(f"Valore non finito per {key}")

            payload_data[key] = value

        payload = json.dumps(
            payload_data,
            ensure_ascii=False,
            allow_nan=False,
        )

        self._publish(self.state_topic, payload, retain=self.retain)

    def disconnect(self):
        """Chiude ordinatamente la connessione MQTT."""
        if self.client is None:
            return

        try:
            if self.client.is_connected():
                self._publish(self.availability_topic, "offline")
                self.client.disconnect()
        finally:
            self.client.loop_stop()
            self.client = None
            self.connected.clear()
