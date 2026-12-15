"""Publisher MQTT con Home Assistant Discovery per Davis Vantage Vue."""

import json
import math
import sys
import threading
from collections.abc import Mapping
from contextlib import suppress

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
    """Gestisce MQTT, riconnessione automatica e Home Assistant Discovery."""

    def __init__(self, config: Mapping):
        if not isinstance(config, Mapping):
            raise MqttConfigurationError(
                "La configurazione MQTT deve essere una mappa"
            )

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

        if (
            isinstance(self.port, bool)
            or not isinstance(self.port, int)
            or not 1 <= self.port <= 65535
        ):
            raise MqttConfigurationError("port MQTT non valida")

        if isinstance(self.qos, bool) or self.qos not in (0, 1, 2):
            raise MqttConfigurationError("qos deve essere 0, 1 oppure 2")

        if not isinstance(self.client_id, str) or not self.client_id.strip():
            raise MqttConfigurationError("client_id non valido")

        for name, value in (
            ("topic_prefix", self.topic_prefix),
            ("discovery_prefix", self.discovery_prefix),
        ):
            if (
                not isinstance(value, str)
                or not value.strip()
                or "+" in value
                or "#" in value
            ):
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
        self._loop_started = False
        self._stopping = False

        self.state_topic = f"{self.topic_prefix}/state"
        self.availability_topic = f"{self.topic_prefix}/availability"

    def _log_warning(self, message):
        print(f"ATTENZIONE MQTT: {message}", file=sys.stderr, flush=True)

    def _publish(self, topic, payload, retain=True):
        """Pubblica e attende la conferma, dal thread del collector."""
        if self.client is None:
            raise MqttError("Client MQTT non inizializzato")

        info = self.client.publish(
            topic,
            payload,
            qos=self.qos,
            retain=retain,
        )

        if info.rc != mqtt.MQTT_ERR_SUCCESS:
            raise MqttError(
                f"Pubblicazione MQTT fallita sul topic {topic}"
            )

        info.wait_for_publish(timeout=self.connect_timeout)

        if not info.is_published():
            raise MqttError(
                f"Timeout pubblicazione MQTT sul topic {topic}"
            )

    def _publish_nonblocking(self, topic, payload, retain=True):
        """Accoda un messaggio senza bloccare il thread di rete Paho."""
        if self.client is None:
            return False

        try:
            info = self.client.publish(
                topic,
                payload,
                qos=self.qos,
                retain=retain,
            )

            if info.rc != mqtt.MQTT_ERR_SUCCESS:
                self._log_warning(
                    f"Impossibile accodare il messaggio sul topic {topic}"
                )
                return False

            return True

        except (OSError, RuntimeError, ValueError) as exc:
            self._log_warning(
                f"Errore pubblicazione non bloccante su {topic}: {exc}"
            )
            return False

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

    def _publish_discovery_nonblocking(self):
        """Accoda i messaggi Discovery dopo ogni connessione riuscita."""
        for key, definition in SENSORS.items():
            topic = (
                f"{self.discovery_prefix}/sensor/"
                f"{DEVICE_ID}/{key}/config"
            )
            payload = json.dumps(
                self._discovery_payload(key, definition),
                ensure_ascii=False,
            )

            if not self._publish_nonblocking(topic, payload, retain=True):
                break

    def _on_connect(self, client, userdata, flags, reason_code, properties):
        """Callback Paho eseguita a ogni connessione o riconnessione."""
        if self._stopping:
            return

        if reason_code != 0:
            self.connected.clear()
            self._log_warning(
                f"Il broker ha rifiutato la connessione: {reason_code}"
            )
            return

        self.connected.set()
        print("MQTT: connessione al broker ripristinata.", flush=True)

        # Queste pubblicazioni devono restare non bloccanti:
        # la callback viene eseguita dal thread di rete Paho.
        self._publish_nonblocking(
            self.availability_topic,
            "online",
            retain=True,
        )
        self._publish_discovery_nonblocking()

    def _on_disconnect(
        self,
        client,
        userdata,
        disconnect_flags,
        reason_code,
        properties,
    ):
        """Callback Paho alla perdita della connessione."""
        self.connected.clear()

        if not self._stopping:
            self._log_warning(
                f"Connessione al broker persa: {reason_code}. "
                "Paho tenterà automaticamente di riconnettersi."
            )

    def _on_connect_fail(self, client, userdata):
        """Callback Paho quando un tentativo di connessione fallisce."""
        if not self._stopping:
            self._log_warning(
                "Tentativo di connessione al broker non riuscito. "
                "Nuovo tentativo automatico in programma."
            )

    def connect(self):
        """Avvia il client e lascia a Paho la gestione delle connessioni."""
        if self.client is not None:
            return

        self._stopping = False
        self.connected.clear()

        try:
            client = mqtt.Client(
                callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
                client_id=self.client_id,
                protocol=mqtt.MQTTv311,
            )

            if self.username is not None or self.password is not None:
                client.username_pw_set(self.username, self.password)

            client.will_set(
                self.availability_topic,
                payload="offline",
                qos=self.qos,
                retain=True,
            )

            client.on_connect = self._on_connect
            client.on_disconnect = self._on_disconnect
            client.on_connect_fail = self._on_connect_fail

            # Riconnessione automatica progressiva: da 5 a 30 secondi.
            client.reconnect_delay_set(min_delay=5, max_delay=30)

            self.client = client

            # Non blocca il collector se il broker non è disponibile.
            client.connect_async(
                self.host,
                self.port,
                keepalive=int(self.keepalive),
            )

            result = client.loop_start()

            if result != mqtt.MQTT_ERR_SUCCESS:
                raise MqttError(
                    f"Impossibile avviare il loop MQTT: codice {result}"
                )

            self._loop_started = True

            print(
                "MQTT: client avviato; connessione e riconnessione automatiche.",
                flush=True,
            )

        except (MqttError, OSError, ValueError, RuntimeError) as exc:
            self.disconnect()
            if isinstance(exc, MqttError):
                raise
            raise MqttError(
                f"Avvio del client MQTT non riuscito: {exc}"
            ) from exc

    def publish_measurements(self, measurements: Mapping):
        """Pubblica tutte le misure in un unico messaggio JSON."""
        if not isinstance(measurements, Mapping):
            raise ValueError("measurements deve essere una mappa")

        if (
            self.client is None
            or not self.connected.is_set()
            or not self.client.is_connected()
        ):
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
        """Arresta il client e chiude ordinatamente il loop Paho."""
        client = self.client

        if client is None:
            self.connected.clear()
            return

        self._stopping = True

        try:
            if self.connected.is_set() and client.is_connected():
                with suppress(MqttError, OSError, RuntimeError, ValueError):
                    self._publish(
                        self.availability_topic,
                        "offline",
                        retain=True,
                    )

            with suppress(OSError, RuntimeError, ValueError):
                client.disconnect()

        finally:
            if self._loop_started:
                with suppress(RuntimeError, ValueError):
                    client.loop_stop()

            self._loop_started = False
            self.client = None
            self.connected.clear()
