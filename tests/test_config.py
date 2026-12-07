
"""Test per il caricamento e la validazione della configurazione."""

import tempfile
import unittest
from pathlib import Path

from app.config.loader import load_config, ConfigurationError


class TestConfigLoader(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.config_path = Path(self.temp_dir.name) / "config.yaml"

    def tearDown(self):
        self.temp_dir.cleanup()

    def write_config(self, content):
        self.config_path.write_text(content, encoding="utf-8")

    def valid_config(self, rain_resolution="0.2", mqtt="", collector=""):
        return (
            'weatherlink:\n'
            '  host: "192.0.2.10"\n'
            '  port: 22222\n'
            '  timeout: 3.0\n'
            'sensors:\n'
            f'  rain_resolution_mm: {rain_resolution}\n'
            f'{mqtt}'
            f'{collector}'
        )

    def test_valid_configuration(self):
        self.write_config(self.valid_config())

        config = load_config(self.config_path)

        self.assertEqual(
            config["weatherlink"],
            {
                "host": "192.0.2.10",
                "port": 22222,
                "timeout": 3.0,
            },
        )
        self.assertEqual(
            config["sensors"],
            {"rain_resolution_mm": 0.2},
        )
        self.assertFalse(config["mqtt"]["enabled"])
        self.assertEqual(config["mqtt"]["port"], 1883)
        self.assertEqual(
            config["collector"],
            {"interval_seconds": 60.0},
        )

    def test_valid_us_rain_resolution(self):
        self.write_config(self.valid_config("0.254"))

        config = load_config(self.config_path)

        self.assertEqual(
            config["sensors"]["rain_resolution_mm"],
            0.254,
        )

    def test_missing_file(self):
        with self.assertRaises(ConfigurationError):
            load_config(self.config_path)

    def test_invalid_yaml(self):
        self.write_config("weatherlink: [")

        with self.assertRaises(ConfigurationError):
            load_config(self.config_path)

    def test_root_must_be_dictionary(self):
        self.write_config("- elemento1\n- elemento2\n")

        with self.assertRaises(ConfigurationError):
            load_config(self.config_path)

    def test_missing_weatherlink_section(self):
        self.write_config(
            "sensors:\n"
            "  rain_resolution_mm: 0.2\n"
        )

        with self.assertRaises(ConfigurationError):
            load_config(self.config_path)

    def test_missing_sensors_section(self):
        self.write_config(
            'weatherlink:\n'
            '  host: "192.0.2.10"\n'
            '  port: 22222\n'
            '  timeout: 3.0\n'
        )

        with self.assertRaises(ConfigurationError):
            load_config(self.config_path)

    def test_invalid_host(self):
        self.write_config(
            self.valid_config().replace(
                'host: "192.0.2.10"',
                "host: ''",
            )
        )

        with self.assertRaises(ConfigurationError):
            load_config(self.config_path)

    def test_invalid_port(self):
        self.write_config(
            self.valid_config().replace(
                "port: 22222",
                "port: 70000",
            )
        )

        with self.assertRaises(ConfigurationError):
            load_config(self.config_path)

    def test_invalid_timeout(self):
        self.write_config(
            self.valid_config().replace(
                "timeout: 3.0",
                "timeout: 0",
            )
        )

        with self.assertRaises(ConfigurationError):
            load_config(self.config_path)

    def test_invalid_rain_resolution(self):
        for value in ("0", "-0.2", "0.3", "1.0", "nan", ".inf"):
            with self.subTest(value=value):
                self.write_config(self.valid_config(value))

                with self.assertRaises(ConfigurationError):
                    load_config(self.config_path)

    def test_boolean_rain_resolution(self):
        self.write_config(self.valid_config("true"))

        with self.assertRaises(ConfigurationError):
            load_config(self.config_path)

    def test_missing_rain_resolution(self):
        self.write_config(
            'weatherlink:\n'
            '  host: "192.0.2.10"\n'
            '  port: 22222\n'
            '  timeout: 3.0\n'
            'sensors: {}\n'
        )

        with self.assertRaises(ConfigurationError):
            load_config(self.config_path)

    def test_mqtt_disabled_by_default(self):
        self.write_config(self.valid_config())

        config = load_config(self.config_path)

        self.assertFalse(config["mqtt"]["enabled"])
        self.assertIsNone(config["mqtt"]["host"])

    def test_mqtt_enabled_requires_host(self):
        self.write_config(
            self.valid_config(
                mqtt="mqtt:\n  enabled: true\n"
            )
        )

        with self.assertRaises(ConfigurationError):
            load_config(self.config_path)

    def test_valid_mqtt_configuration(self):
        self.write_config(
            self.valid_config(
                mqtt=(
                    'mqtt:\n'
                    '  enabled: true\n'
                    '  host: "192.0.2.20"\n'
                    '  port: 1883\n'
                    '  qos: 1\n'
                    '  retain: true\n'
                )
            )
        )

        config = load_config(self.config_path)

        self.assertTrue(config["mqtt"]["enabled"])
        self.assertEqual(config["mqtt"]["host"], "192.0.2.20")
        self.assertEqual(config["mqtt"]["port"], 1883)
        self.assertEqual(config["mqtt"]["qos"], 1)
        self.assertTrue(config["mqtt"]["retain"])

    def test_invalid_mqtt_port(self):
        self.write_config(
            self.valid_config(
                mqtt=(
                    'mqtt:\n'
                    '  enabled: true\n'
                    '  host: "192.0.2.20"\n'
                    '  port: 70000\n'
                )
            )
        )

        with self.assertRaises(ConfigurationError):
            load_config(self.config_path)

    def test_invalid_mqtt_qos(self):
        self.write_config(
            self.valid_config(
                mqtt=(
                    'mqtt:\n'
                    '  enabled: true\n'
                    '  host: "192.0.2.20"\n'
                    '  qos: 3\n'
                )
            )
        )

        with self.assertRaises(ConfigurationError):
            load_config(self.config_path)

    def test_invalid_mqtt_enabled_type(self):
        self.write_config(
            self.valid_config(
                mqtt="mqtt:\n  enabled: yes-maybe\n"
            )
        )

        with self.assertRaises(ConfigurationError):
            load_config(self.config_path)

    def test_invalid_mqtt_retain_type(self):
        self.write_config(
            self.valid_config(
                mqtt=(
                    'mqtt:\n'
                    '  enabled: true\n'
                    '  host: "192.0.2.20"\n'
                    '  retain: "yes"\n'
                )
            )
        )

        with self.assertRaises(ConfigurationError):
            load_config(self.config_path)

    def test_invalid_mqtt_timeout(self):
        self.write_config(
            self.valid_config(
                mqtt=(
                    'mqtt:\n'
                    '  enabled: true\n'
                    '  host: "192.0.2.20"\n'
                    '  connect_timeout: 0\n'
                )
            )
        )

        with self.assertRaises(ConfigurationError):
            load_config(self.config_path)

    # Test della sezione collector

    def test_collector_default_interval(self):
        self.write_config(self.valid_config())

        config = load_config(self.config_path)

        self.assertEqual(
            config["collector"]["interval_seconds"],
            60.0,
        )

    def test_collector_custom_interval(self):
        self.write_config(
            self.valid_config(
                collector=(
                    "collector:\n"
                    "  interval_seconds: 120\n"
                )
            )
        )

        config = load_config(self.config_path)

        self.assertEqual(
            config["collector"]["interval_seconds"],
            120.0,
        )

    def test_invalid_collector_interval(self):
        for value in ("0", "4", "-10", "true", "nan", ".inf"):
            with self.subTest(value=value):
                self.write_config(
                    self.valid_config(
                        collector=(
                            "collector:\n"
                            f"  interval_seconds: {value}\n"
                        )
                    )
                )

                with self.assertRaises(ConfigurationError):
                    load_config(self.config_path)

    def test_collector_section_must_be_dictionary(self):
        self.write_config(
            self.valid_config(collector="collector: 60\n")
        )

        with self.assertRaises(ConfigurationError):
            load_config(self.config_path)


if __name__ == "__main__":
    unittest.main()

