
"""Test per il punto di ingresso Davis Weather Collector."""

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import app.collector.main as main_module


class TestDavisMain(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.fixture_path = Path(self.temp_dir.name) / "fixture.json"

        self.valid_hex = (
            "06 4c 4f 4f ec 01 ff 7f 5b 76 c1 02 30 14 02 00 "
            "ff 51 00 00 00 00 00 00 00 68 01 ff 7f ff 7f "
            "29 00 ff 40 ff 34 00 35 00 ff 7f 00 00 ff ff "
            "7f 00 00 ff ff 00 00 00 00 00 00 00 00 00 00 "
            "02 00 00 d3 ff 14 75 14 75 55 76 ff 09 09 13 "
            "14 0e 0e 06 09 0d 0d 0c ff 7f ff 7f ff 7f "
            "ff 7f ff 7f ff 7f 0a 0d 4c 80"
        )

    def tearDown(self):
        self.temp_dir.cleanup()

    def write_fixture(self, raw_hex=None):
        sample = {
            "id": "test_sample",
            "capture": {
                "command": "LPS 2 1"
            },
        }

        if raw_hex is not None:
            sample["raw_hex"] = raw_hex

        content = {"samples": [sample]}

        self.fixture_path.write_text(
            json.dumps(content),
            encoding="utf-8",
        )

    def test_load_fixture_returns_bytes(self):
        self.write_fixture(self.valid_hex)

        packet = main_module.load_fixture(self.fixture_path)

        self.assertIsInstance(packet, bytes)
        self.assertEqual(len(packet), 100)
        self.assertEqual(packet[0], 0x06)

    def test_fixture_without_raw_hex_is_rejected(self):
        self.write_fixture()

        with self.assertRaises(ValueError):
            main_module.load_fixture(self.fixture_path)

    def test_fixture_with_invalid_hex_is_rejected(self):
        self.write_fixture("06 4c GG")

        with self.assertRaises(ValueError):
            main_module.load_fixture(self.fixture_path)

    def test_missing_fixture_is_rejected(self):
        missing_path = Path(self.temp_dir.name) / "missing.json"

        with self.assertRaises(ValueError):
            main_module.load_fixture(missing_path)

    def test_main_fixture_end_to_end(self):
        output = io.StringIO()

        with (
            patch(
                "sys.argv",
                ["davis-collector", "--mode", "fixture"],
            ),
            patch(
                "app.collector.main.receive_loop2_packet"
            ) as network_mock,
            contextlib.redirect_stdout(output),
        ):
            result = main_module.main()

        self.assertEqual(result, 0)
        network_mock.assert_not_called()

        printed = output.getvalue()

        self.assertIn("Protocollo: LOOP2", printed)
        self.assertIn("CRC valido: True", printed)
        self.assertIn("Temperatura esterna:", printed)
        self.assertIn("Pressione:", printed)

    def test_main_rejects_invalid_crc(self):
        packet = bytearray.fromhex(self.valid_hex)
        packet[-1] ^= 0x01

        stderr = io.StringIO()

        with (
            patch(
                "sys.argv",
                ["davis-collector", "--mode", "fixture"],
            ),
            patch(
                "app.collector.main.acquire_packet",
                return_value=bytes(packet),
            ),
            contextlib.redirect_stderr(stderr),
        ):
            result = main_module.main()

        self.assertEqual(result, 1)
        self.assertIn("ERRORE:", stderr.getvalue())

    def test_main_handles_missing_fixture(self):
        missing_path = Path(self.temp_dir.name) / "missing.json"
        stderr = io.StringIO()

        with (
            patch(
                "sys.argv",
                [
                    "davis-collector",
                    "--mode",
                    "fixture",
                    "--fixture",
                    str(missing_path),
                ],
            ),
            contextlib.redirect_stderr(stderr),
        ):
            result = main_module.main()

        self.assertEqual(result, 1)
        self.assertIn("Fixture non trovata", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
