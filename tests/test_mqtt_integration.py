
"""Test dell'integrazione MQTT con il collector."""

import contextlib
import io
import unittest
from unittest.mock import patch

from app.collector.main import publish_mqtt_measurements
from app.mqtt.publisher import MqttError


class TestMqttIntegration(unittest.TestCase):

    def setUp(self):
        self.metrics = {
            "temperature_outside_c": 11.78,
            "humidity_outside_pct": 64,
        }

        self.config = {
            "enabled": True,
            "host": "192.0.2.20",
            "port": 1883,
            "username": None,
            "password": None,
            "client_id": "davis-weather-collector",
            "topic_prefix": "davis_vantage_vue",
            "discovery_prefix": "homeassistant",
            "qos": 1,
            "retain": True,
            "keepalive": 30,
            "connect_timeout": 10,
        }

    def test_disabled_mqtt_does_not_create_publisher(self):
        with patch("app.collector.main.MqttPublisher") as publisher:
            result = publish_mqtt_measurements(
                self.metrics,
                {"enabled": False},
            )

        self.assertFalse(result)
        publisher.assert_not_called()

    def test_successful_publication(self):
        with patch("app.collector.main.MqttPublisher") as publisher_class:
            publisher = publisher_class.return_value

            result = publish_mqtt_measurements(
                self.metrics,
                self.config,
            )

        self.assertTrue(result)
        publisher.connect.assert_called_once()
        publisher.publish_measurements.assert_called_once_with(
            self.metrics
        )
        publisher.disconnect.assert_called_once()

    def test_mqtt_error_does_not_propagate(self):
        stderr = io.StringIO()

        with (
            patch("app.collector.main.MqttPublisher") as publisher_class,
            contextlib.redirect_stderr(stderr),
        ):
            publisher = publisher_class.return_value
            publisher.connect.side_effect = MqttError(
                "Broker non raggiungibile"
            )

            result = publish_mqtt_measurements(
                self.metrics,
                self.config,
            )

        self.assertFalse(result)
        self.assertIn("Broker non raggiungibile", stderr.getvalue())
        publisher.disconnect.assert_called_once()

    def test_invalid_mqtt_configuration_does_not_propagate(self):
        stderr = io.StringIO()

        with (
            patch(
                "app.collector.main.MqttPublisher",
                side_effect=MqttError("Configurazione non valida"),
            ),
            contextlib.redirect_stderr(stderr),
        ):
            result = publish_mqtt_measurements(
                self.metrics,
                self.config,
            )

        self.assertFalse(result)
        self.assertIn("Configurazione non valida", stderr.getvalue())

    def test_publish_error_does_not_propagate(self):
        stderr = io.StringIO()

        with (
            patch("app.collector.main.MqttPublisher") as publisher_class,
            contextlib.redirect_stderr(stderr),
        ):
            publisher = publisher_class.return_value
            publisher.publish_measurements.side_effect = MqttError(
                "Errore durante la pubblicazione"
            )

            result = publish_mqtt_measurements(
                self.metrics,
                self.config,
            )

        self.assertFalse(result)
        self.assertIn(
            "Errore durante la pubblicazione",
            stderr.getvalue(),
        )
        publisher.connect.assert_called_once()
        publisher.disconnect.assert_called_once()

if __name__ == "__main__":
    unittest.main()

