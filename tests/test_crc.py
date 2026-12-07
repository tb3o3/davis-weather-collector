
import json
import unittest
from pathlib import Path

from app.collector.crc import crc16, verify_crc16


FIXTURE_PATH = (
    Path(__file__).parent
    / "fixtures"
    / "loop2_samples.json"
)


class TestDavisCRC(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        fixture = json.loads(FIXTURE_PATH.read_text())
        cls.samples = fixture["samples"]

    def test_real_sample_crc(self):
        for sample in self.samples:
            with self.subTest(sample=sample["id"]):
                packet = bytes.fromhex(sample["raw_hex"])

                self.assertEqual(len(packet), 100)
                self.assertEqual(packet[0], 0x06)

                loop_data = packet[1:]

                self.assertEqual(len(loop_data), 99)
                self.assertEqual(crc16(loop_data), 0)
                self.assertTrue(verify_crc16(loop_data))

    def test_corrupted_packet_is_rejected(self):
        packet = bytes.fromhex(
            self.samples[0]["raw_hex"]
        )

        corrupted = bytearray(packet[1:])
        corrupted[10] ^= 0x01

        self.assertFalse(verify_crc16(corrupted))

    def test_empty_data(self):
        self.assertEqual(crc16(b""), 0)
        self.assertTrue(verify_crc16(b""))

    def test_invalid_input(self):
        with self.assertRaises(TypeError):
            crc16("test")

    def test_invalid_initial_crc(self):
        with self.assertRaises(ValueError):
            crc16(b"test", -1)


if __name__ == "__main__":
    unittest.main()
