"""Test del publisher MQTT e di Home Assistant Discovery."""

import json
import unittest
from unittest.mock import MagicMock, patch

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
    }


def valid_measurements():
    return {
        key: (None if key in ("thsw_index_c", "uv_index",
                              "solar_radiation_w_m2") else 1.0)
        for key in SENSORS
    }


class TestMqttPublisher(unittest.TestCase):

    def setUp(self):
        self.publisher = MqttPublisher(valid_config())

    def prepare_client(self, mock_client):
        client = mock_client.return_value

        client.is_connected.return_value = True

        info = MagicMock()
        info.rc = mqtt.MQTT_ERR_SUCCESS
        info.is_published.return_value = True
        client.publish.return_value = info

        def connect_side_effect(*args, **kwargs):
            client.on_connect(client, None, {}, 0, None)

        client.connect.side_effect = connect_side_effect

        return client

    def test_valid_configuration(self):
        self.assertEqual(self.publisher.host, "127.0.0.1")
        self.assertEqual(self.publisher.port, 1883)
        self.assertEqual(self.publisher.qos, 1)
        self.assertTrue(self.publisher.retain)

    def test_missing_host(self):
        config = valid_config()
        config["host"] = ""

        with self.assertRaises(MqttConfigurationError):
            MqttPublisher(config)

    def test_invalid_port(self):
        for port in (0, 65536, True, "1883"):
            config = valid_config()
            config["port"] = port

            with self.subTest(port=port):
                with self.assertRaises(MqttConfigurationError):
                    MqttPublisher(config)

    def test_invalid_qos(self):
        for qos in (-1, 3, True):
            config = valid_config()
            config["qos"] = qos

            with self.subTest(qos=qos):
                with self.assertRaises(MqttConfigurationError):
                    MqttPublisher(config)

    def test_invalid_timeout(self):
        for timeout in (0, -1, float("inf"), True):
            config = valid_config()
            config["connect_timeout"] = timeout

            with self.subTest(timeout=timeout):
                with self.assertRaises(MqttConfigurationError):
                    MqttPublisher(config)

    @patch("app.mqtt.publisher.mqtt.Client")
    def test_connect_and_discovery(self, mock_client):
        client = self.prepare_client(mock_client)

        self.publisher.connect()

        mock_client.assert_called_once()
        client.connect.assert_called_once_with(
            "127.0.0.1", 1883, keepalive=30
        )
        client.loop_start.assert_called_once()

        # Un messaggio availability online e un Discovery per ogni sensore.
        self.assertEqual(client.publish.call_count, len(SENSORS) + 1)

        topics = [
            call.args[0]
            for call in client.publish.call_args_list
        ]

        self.assertIn(
            "davis_vantage_vue/availability",
            topics,
        )

        discovery_topics = [
            topic for topic in topics
            if topic.startswith("homeassistant/sensor/")
        ]

        self.assertEqual(len(discovery_topics), len(SENSORS))

    @patch("app.mqtt.publisher.mqtt.Client")
    def test_discovery_payload(self, mock_client):
        client = self.prepare_client(mock_client)

        self.publisher.connect()

        call = next(
            call for call in client.publish.call_args_list
            if call.args[0].endswith(
                "temperature_outside_c/config"
            )
        )

        payload = json.loads(call.args[1])

        self.assertEqual(
            payload["name"],
            "Temperatura esterna",
        )
        self.assertEqual(
            payload["state_topic"],
            "davis_vantage_vue/state",
        )
        self.assertEqual(
            payload["device"]["identifiers"],
            ["davis_vantage_vue"],
        )
        self.assertEqual(
            payload["unit_of_measurement"],
            "°C",
        )
        self.assertEqual(
            payload["device_class"],
            "temperature",
        )

    @patch("app.mqtt.publisher.mqtt.Client")
    def test_publish_all_measurements(self, mock_client):
        client = self.prepare_client(mock_client)
        self.publisher.connect()

        client.publish.reset_mock()

        measurements = valid_measurements()
        self.publisher.publish_measurements(measurements)

        client.publish.assert_called_once()

        call = client.publish.call_args
        self.assertEqual(
            call.args[0],
            "davis_vantage_vue/state",
        )

        payload = json.loads(call.args[1])

        self.assertEqual(len(payload), len(SENSORS))
        self.assertEqual(payload["temperature_outside_c"], 1.0)
        self.assertIsNone(payload["thsw_index_c"])
        self.assertIsNone(payload["uv_index"])
        self.assertIsNone(payload["solar_radiation_w_m2"])

        self.assertEqual(call.kwargs["qos"], 1)
        self.assertTrue(call.kwargs["retain"])

    @patch("app.mqtt.publisher.mqtt.Client")
    def test_missing_measurements_are_null(self, mock_client):
        client = self.prepare_client(mock_client)
        self.publisher.connect()

        client.publish.reset_mock()

        self.publisher.publish_measurements({})

        payload = json.loads(
            client.publish.call_args.args[1]
        )

        self.assertEqual(len(payload), len(SENSORS))
        self.assertTrue(all(v is None for v in payload.values()))

    @patch("app.mqtt.publisher.mqtt.Client")
    def test_invalid_measurement_type(self, mock_client):
        client = self.prepare_client(mock_client)
        self.publisher.connect()

        measurements = valid_measurements()
        measurements["temperature_outside_c"] = "11.8"

        with self.assertRaises(ValueError):
            self.publisher.publish_measurements(measurements)

    @patch("app.mqtt.publisher.mqtt.Client")
    def test_non_finite_measurement(self, mock_client):
        client = self.prepare_client(mock_client)
        self.publisher.connect()

        measurements = valid_measurements()
        measurements["temperature_outside_c"] = float("nan")

        with self.assertRaises(ValueError):
            self.publisher.publish_measurements(measurements)

    def test_publish_without_connection(self):
        with self.assertRaises(MqttError):
            self.publisher.publish_measurements(valid_measurements())

    @patch("app.mqtt.publisher.mqtt.Client")
    def test_disconnect(self, mock_client):
        client = self.prepare_client(mock_client)
        self.publisher.connect()

        client.publish.reset_mock()

        self.publisher.disconnect()

        client.loop_stop.assert_called_once()
        client.disconnect.assert_called_once()

        client.publish.assert_called_once_with(
            "davis_vantage_vue/availability",
            "offline",
            qos=1,
            retain=True,
        )

        self.assertIsNone(self.publisher.client)

    @patch("app.mqtt.publisher.mqtt.Client")
    def test_connection_rejected(self, mock_client):
        self.publisher.connect_timeout = 0.1
        client = mock_client.return_value
        client.is_connected.return_value = False

        def connect_side_effect(*args, **kwargs):
            client.on_connect(client, None, {}, 5, None)

        client.connect.side_effect = connect_side_effect

        with self.assertRaises(MqttError):
            self.publisher.connect()

        client.loop_stop.assert_called_once()
        self.assertIsNone(self.publisher.client)

    @patch("app.mqtt.publisher.mqtt.Client")
    def test_last_will_configuration(self, mock_client):
        client = self.prepare_client(mock_client)

        self.publisher.connect()

        client.will_set.assert_called_once_with(
            "davis_vantage_vue/availability",
            payload="offline",
            qos=1,
            retain=True,
        )

if __name__ == "__main__":
    unittest.main()
