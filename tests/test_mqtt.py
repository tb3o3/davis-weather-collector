import json
from unittest.mock import MagicMock, patch

import pytest
import paho.mqtt.client as mqtt

from app.mqtt.publisher import (
    MqttConfigurationError,
    MqttError,
    MqttPublisher,
    SENSORS,
)


def valid_config():
    return {
        "host": "127.0.0.1",
        "port": 1883,
        "username": "weather",
        "password": "secret",
        "client_id": "davis-test",
        "topic_prefix": "davis_vantage_vue",
        "discovery_prefix": "homeassistant",
        "qos": 1,
        "retain": True,
        "keepalive": 30,
        "connect_timeout": 10,
    }


def valid_measurements():
    return {
        key: 1.0 if key not in ("thsw_index_c", "uv_index", "solar_radiation_w_m2") else None
        for key in SENSORS
    }


def prepare_client(monkeypatch):
    client = MagicMock()
    client.loop_start.return_value = mqtt.MQTT_ERR_SUCCESS
    client.is_connected.return_value = True

    info = MagicMock()
    info.rc = mqtt.MQTT_ERR_SUCCESS
    info.is_published.return_value = True
    client.publish.return_value = info

    monkeypatch.setattr(mqtt, "Client", MagicMock(return_value=client))

    return client


def connect_callback(publisher, reason_code=0):
    publisher._on_connect(
        publisher.client,
        None,
        {},
        reason_code,
        None,
    )


def test_invalid_config_type():
    with pytest.raises(MqttConfigurationError):
        MqttPublisher(None)


@pytest.mark.parametrize(
    "change",
    [
        {"host": ""},
        {"port": 0},
        {"port": 65536},
        {"port": True},
        {"qos": 3},
        {"client_id": ""},
        {"topic_prefix": "invalid/#"},
        {"discovery_prefix": "invalid/+"},
        {"keepalive": 0},
        {"connect_timeout": -1},
        {"username": 123},
        {"password": 123},
    ],
)
def test_invalid_config_values(change):
    config = valid_config()
    config.update(change)

    with pytest.raises(MqttConfigurationError):
        MqttPublisher(config)


def test_connect_starts_async_client_and_configures_reconnect(monkeypatch):
    client = prepare_client(monkeypatch)
    publisher = MqttPublisher(valid_config())

    publisher.connect()

    client.username_pw_set.assert_called_once_with("weather", "secret")
    client.will_set.assert_called_once_with(
        "davis_vantage_vue/availability",
        payload="offline",
        qos=1,
        retain=True,
    )
    client.reconnect_delay_set.assert_called_once_with(
        min_delay=5,
        max_delay=30,
    )
    client.connect_async.assert_called_once_with(
        "127.0.0.1",
        1883,
        keepalive=30,
    )
    client.loop_start.assert_called_once()

    assert publisher.client is client
    assert publisher.connected.is_set() is False


def test_connect_does_not_wait_for_broker(monkeypatch):
    client = prepare_client(monkeypatch)
    client.is_connected.return_value = False

    publisher = MqttPublisher(valid_config())
    publisher.connect()

    assert publisher.client is client
    client.connect_async.assert_called_once()
    client.loop_start.assert_called_once()


def test_successful_connection_publishes_availability_and_discovery(monkeypatch):
    client = prepare_client(monkeypatch)
    publisher = MqttPublisher(valid_config())

    publisher.connect()
    connect_callback(publisher)

    assert publisher.connected.is_set()
    assert client.publish.call_count == len(SENSORS) + 1

    first_call = client.publish.call_args_list[0]
    assert first_call.args[0] == "davis_vantage_vue/availability"
    assert first_call.args[1] == "online"

    discovery_call = client.publish.call_args_list[1]
    assert discovery_call.args[0].startswith(
        "homeassistant/sensor/davis_vantage_vue/"
    )
    assert discovery_call.args[0].endswith("/config")


def test_discovery_payload():
    publisher = MqttPublisher(valid_config())

    payload = publisher._discovery_payload(
        "temperature_outside_c",
        SENSORS["temperature_outside_c"],
    )

    assert payload["name"] == "Temperatura esterna"
    assert payload["unique_id"] == "davis_vantage_vue_temperature_outside_c"
    assert payload["state_topic"] == "davis_vantage_vue/state"
    assert payload["availability_topic"] == "davis_vantage_vue/availability"
    assert payload["payload_available"] == "online"
    assert payload["payload_not_available"] == "offline"
    assert payload["device"]["name"] == "Davis Vantage Vue"
    assert payload["unit_of_measurement"] == "°C"
    assert payload["device_class"] == "temperature"


def test_reconnection_republishes_availability_and_discovery(monkeypatch):
    client = prepare_client(monkeypatch)
    publisher = MqttPublisher(valid_config())

    publisher.connect()

    connect_callback(publisher)
    first_count = client.publish.call_count

    publisher._on_disconnect(
        client,
        None,
        None,
        7,
        None,
    )

    assert not publisher.connected.is_set()

    connect_callback(publisher)

    assert publisher.connected.is_set()
    assert client.publish.call_count == first_count * 2


def test_rejected_connection_does_not_destroy_client(monkeypatch, capsys):
    client = prepare_client(monkeypatch)
    publisher = MqttPublisher(valid_config())

    publisher.connect()
    publisher._on_connect(
        client,
        None,
        {},
        5,
        None,
    )

    assert publisher.client is client
    assert not publisher.connected.is_set()

    output = capsys.readouterr()
    assert "rifiutato" in output.err


def test_connect_failure_is_logged_and_client_is_kept(monkeypatch, capsys):
    client = prepare_client(monkeypatch)
    publisher = MqttPublisher(valid_config())

    publisher.connect()
    publisher._on_connect_fail(client, None)

    assert publisher.client is client
    assert "Tentativo di connessione" in capsys.readouterr().err


def test_publish_all_measurements(monkeypatch):
    client = prepare_client(monkeypatch)
    publisher = MqttPublisher(valid_config())

    publisher.connect()
    connect_callback(publisher)
    client.publish.reset_mock()

    publisher.publish_measurements(valid_measurements())

    client.publish.assert_called_once()
    topic, payload = client.publish.call_args.args[:2]

    assert topic == "davis_vantage_vue/state"

    decoded = json.loads(payload)
    assert len(decoded) == len(SENSORS)
    assert decoded["temperature_inside_c"] == 1.0
    assert decoded["thsw_index_c"] is None


def test_missing_measurements_are_published_as_null(monkeypatch):
    client = prepare_client(monkeypatch)
    publisher = MqttPublisher(valid_config())

    publisher.connect()
    connect_callback(publisher)
    client.publish.reset_mock()

    publisher.publish_measurements({})

    payload = json.loads(client.publish.call_args.args[1])

    assert all(value is None for value in payload.values())


def test_publish_rejects_non_mapping(monkeypatch):
    client = prepare_client(monkeypatch)
    publisher = MqttPublisher(valid_config())

    publisher.connect()
    connect_callback(publisher)

    with pytest.raises(ValueError, match="deve essere una mappa"):
        publisher.publish_measurements([])


@pytest.mark.parametrize("value", ["invalid", True, float("nan"), float("inf")])
def test_publish_rejects_invalid_measurement_values(monkeypatch, value):
    client = prepare_client(monkeypatch)
    publisher = MqttPublisher(valid_config())

    publisher.connect()
    connect_callback(publisher)

    measurements = valid_measurements()
    measurements["temperature_outside_c"] = value

    with pytest.raises(ValueError):
        publisher.publish_measurements(measurements)


def test_publish_without_connection_raises(monkeypatch):
    client = prepare_client(monkeypatch)
    client.is_connected.return_value = False

    publisher = MqttPublisher(valid_config())
    publisher.connect()

    with pytest.raises(MqttError, match="non connesso"):
        publisher.publish_measurements(valid_measurements())


def test_publish_requires_connection_event(monkeypatch):
    client = prepare_client(monkeypatch)
    publisher = MqttPublisher(valid_config())

    publisher.connect()

    with pytest.raises(MqttError, match="non connesso"):
        publisher.publish_measurements(valid_measurements())


def test_disconnect_publishes_offline_and_stops_loop(monkeypatch):
    client = prepare_client(monkeypatch)
    publisher = MqttPublisher(valid_config())

    publisher.connect()
    connect_callback(publisher)
    client.publish.reset_mock()

    publisher.disconnect()

    client.publish.assert_called_once_with(
        "davis_vantage_vue/availability",
        "offline",
        qos=1,
        retain=True,
    )
    client.disconnect.assert_called_once()
    client.loop_stop.assert_called_once()

    assert publisher.client is None
    assert not publisher.connected.is_set()


def test_disconnect_without_connection_does_not_publish_offline(monkeypatch):
    client = prepare_client(monkeypatch)
    client.is_connected.return_value = False

    publisher = MqttPublisher(valid_config())
    publisher.connect()
    client.publish.reset_mock()

    publisher.disconnect()

    client.publish.assert_not_called()
    client.disconnect.assert_called_once()
    client.loop_stop.assert_called_once()
    assert publisher.client is None


def test_last_will_configuration(monkeypatch):
    client = prepare_client(monkeypatch)
    publisher = MqttPublisher(valid_config())

    publisher.connect()

    client.will_set.assert_called_once_with(
        "davis_vantage_vue/availability",
        payload="offline",
        qos=1,
        retain=True,
    )


def test_discovery_retries_all_sensors_after_temporary_publish_failure(
    monkeypatch,
):
    client = prepare_client(monkeypatch)
    publisher = MqttPublisher(valid_config())

    failed_info = MagicMock()
    failed_info.rc = mqtt.MQTT_ERR_NO_CONN

    client.publish.side_effect = [
        # Prima connessione: availability online, poi errore Discovery.
        client.publish.return_value,
        failed_info,
        # Riconnessione: availability online e tutti i Discovery.
        *[client.publish.return_value for _ in range(len(SENSORS) + 1)],
    ]

    publisher.connect()
    connect_callback(publisher)

    assert publisher.connected.is_set()
    assert client.publish.call_count == 2

    client.publish.reset_mock()
    client.publish.side_effect = None

    publisher._on_disconnect(client, None, None, 7, None)
    connect_callback(publisher)

    assert publisher.connected.is_set()
    assert client.publish.call_count == len(SENSORS) + 1

    topics = [
        call.args[0]
        for call in client.publish.call_args_list
    ]

    assert topics[0] == "davis_vantage_vue/availability"

    discovery_topics = [
        topic
        for topic in topics
        if topic.startswith("homeassistant/sensor/")
    ]

    assert len(discovery_topics) == len(SENSORS)
