
"""Test del salvataggio delle acquisizioni LOOP2."""

import json
import tempfile
import unittest

from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from app.collector.main import save_capture


class TestSaveCapture(unittest.TestCase):

    def setUp(self):
        self.packet = bytes([0x06]) + bytes(range(1, 100))

        self.raw_data = {
            "protocol": "LOOP2",
            "ack": 0x06,
            "crc_valid": True,
            "packet_type": 1,
        }

        self.metrics = {
            "temperature_outside_c": 11.78,
            "humidity_outside_pct": 64,
            "pressure_hpa": 1026.04,
        }

        self.config = {
            "weatherlink": {
                "host": "192.0.2.10",
                "port": 22222,
                "timeout": 3.0,
            },
            "sensors": {
                "rain_resolution_mm": 0.2,
            },
        }

    @patch("app.collector.main.load_config")
    def test_save_capture_creates_valid_json(self, mock_config):
        mock_config.return_value = self.config

        with tempfile.TemporaryDirectory() as temporary_dir:
            capture_dir = Path(temporary_dir)

            output_path = save_capture(
                self.packet,
                self.raw_data,
                self.metrics,
                capture_dir,
            )

            self.assertTrue(output_path.exists())
            self.assertEqual(output_path.suffix, ".json")

            with output_path.open("r", encoding="utf-8") as file:
                saved = json.load(file)

            self.assertEqual(
                saved["raw_hex"],
                self.packet.hex(" "),
            )

            self.assertEqual(
                bytes.fromhex(saved["raw_hex"]),
                self.packet,
            )

            self.assertEqual(
                saved["raw_data"],
                self.raw_data,
            )

            self.assertEqual(
                saved["measurements"],
                self.metrics,
            )

            self.assertEqual(
                saved["capture"]["host"],
                "192.0.2.10",
            )

            self.assertEqual(
                saved["capture"]["port"],
                22222,
            )

            self.assertEqual(
                saved["capture"]["expected_length"],
                100,
            )

            self.assertEqual(
                saved["capture"]["received_length"],
                100,
            )

            self.assertEqual(
                saved["capture"]["ack"],
                "06",
            )

            self.assertEqual(
                saved["conversion"]["rain_resolution_mm"],
                0.2,
            )

            self.assertTrue(
                saved["validation"]["packet_decoded"]
            )

            self.assertTrue(
                saved["validation"]["ack_verified"]
            )

            self.assertTrue(
                saved["validation"]["crc_verified"]
            )

            self.assertFalse(
                saved["validation"]["console_compared"]
            )

            timestamp = datetime.fromisoformat(
                saved["timestamp"]
            )

            self.assertIsNotNone(timestamp.tzinfo)

            files = list(capture_dir.iterdir())

            self.assertEqual(len(files), 1)
            self.assertEqual(files[0], output_path)

    @patch("app.collector.main.load_config")
    def test_save_capture_uses_configured_logger(
        self,
        mock_config,
    ):
        mock_config.return_value = self.config

        with tempfile.TemporaryDirectory() as temporary_dir:
            output_path = save_capture(
                self.packet,
                self.raw_data,
                self.metrics,
                Path(temporary_dir),
            )

            saved = json.loads(
                output_path.read_text(encoding="utf-8")
            )

            self.assertEqual(
                saved["station"]["logger"],
                "WeatherLink IP",
            )

            self.assertEqual(
                saved["capture"]["command"],
                "LPS 2 1",
            )


if __name__ == "__main__":
    unittest.main()

