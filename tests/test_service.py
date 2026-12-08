
"""Test del servizio continuativo Davis Weather Collector."""

import threading
import unittest
from unittest.mock import MagicMock, call, patch

from app.collector.service import run_service
from app.collector.connection import DavisConnectionError


class TestCollectorService(unittest.TestCase):

    def setUp(self):
        self.config = {
            "weatherlink": {
                "host": "192.0.2.10",
                "port": 22222,
                "timeout": 3.0,
            },
            "sensors": {
                "rain_resolution_mm": 0.2,
            },
            "mqtt": {
                "enabled": False,
            },
            "collector": {
                "interval_seconds": 60.0,
            },
        }

        self.raw_data = {
            "protocol": "LOOP2",
            "crc_valid": True,
        }

        self.metrics = {
            "temperature_outside_c": 11.78,
            "humidity_outside_pct": 64,
            "pressure_hpa": 1026.04,
        }

    @patch("app.collector.service.convert_loop2_sensors")
    @patch("app.collector.service.decode_loop2_packet")
    @patch("app.collector.service.receive_loop2_packet")
    def test_single_successful_cycle(
        self,
        receive,
        decode,
        convert,
    ):
        receive.return_value = b"sample"
        decode.return_value = self.raw_data
        convert.return_value = self.metrics

        result = run_service(
            self.config,
            stop_event=threading.Event(),
            max_cycles=1,
        )

        self.assertEqual(result, 0)
        receive.assert_called_once_with(
            host="192.0.2.10",
            port=22222,
            timeout=3.0,
        )
        decode.assert_called_once_with(b"sample")
        convert.assert_called_once_with(
            self.raw_data,
            rain_resolution_mm=0.2,
        )

    @patch("app.collector.service.receive_loop2_packet")
    def test_acquisition_error_does_not_stop_service(self, receive):
        receive.side_effect = [
            DavisConnectionError("WeatherLink non raggiungibile"),
            b"sample",
        ]

        stop_event = MagicMock()
        stop_event.is_set.return_value = False
        stop_event.wait.return_value = False

        with (
            patch(
                "app.collector.service.decode_loop2_packet",
                return_value=self.raw_data,
            ),
            patch(
                "app.collector.service.convert_loop2_sensors",
                return_value=self.metrics,
            ),
        ):
            result = run_service(
                self.config,
                stop_event=stop_event,
                max_cycles=2,
            )

        self.assertEqual(result, 0)
        self.assertEqual(receive.call_count, 2)
        stop_event.wait.assert_called_once_with(60.0)

    @patch("app.collector.service.MqttPublisher")
    @patch("app.collector.service.convert_loop2_sensors")
    @patch("app.collector.service.decode_loop2_packet")
    @patch("app.collector.service.receive_loop2_packet")
    def test_mqtt_publisher_is_reused(
        self,
        receive,
        decode,
        convert,
        publisher_class,
    ):
        self.config["mqtt"] = {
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

        receive.return_value = b"sample"
        decode.return_value = self.raw_data
        convert.return_value = self.metrics

        publisher = publisher_class.return_value
        publisher.client = MagicMock()

        # Primo ciclo: non connesso.
        # Secondo ciclo: connessione già attiva.
        publisher.client.is_connected.side_effect = [False, True]

        stop_event = MagicMock()
        stop_event.is_set.return_value = False
        stop_event.wait.return_value = False

        result = run_service(
            self.config,
            stop_event=stop_event,
            max_cycles=2,
        )

        self.assertEqual(result, 0)
        publisher_class.assert_called_once()
        publisher.connect.assert_called_once()

        self.assertEqual(
            publisher.publish_measurements.call_args_list,
            [call(self.metrics), call(self.metrics)],
        )

        publisher.disconnect.assert_called_once()

    @patch("app.collector.service.MqttPublisher")
    @patch("app.collector.service.convert_loop2_sensors")
    @patch("app.collector.service.decode_loop2_packet")
    @patch("app.collector.service.receive_loop2_packet")
    def test_mqtt_error_does_not_stop_service(
        self,
        receive,
        decode,
        convert,
        publisher_class,
    ):
        self.config["mqtt"] = {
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

        receive.return_value = b"sample"
        decode.return_value = self.raw_data
        convert.return_value = self.metrics

        publisher = publisher_class.return_value
        publisher.client = MagicMock()
        publisher.client.is_connected.return_value = False

        publisher.publish_measurements.side_effect = [
            RuntimeError("Errore simulato"),
            None,
        ]

        stop_event = MagicMock()
        stop_event.is_set.return_value = False
        stop_event.wait.return_value = False

        result = run_service(
            self.config,
            stop_event=stop_event,
            max_cycles=2,
        )

        self.assertEqual(result, 0)
        self.assertEqual(receive.call_count, 2)
        self.assertEqual(
            publisher.publish_measurements.call_count,
            2,
        )

        self.assertEqual(publisher.connect.call_count, 2)
        publisher.disconnect.assert_called()

if __name__ == "__main__":
    unittest.main()

