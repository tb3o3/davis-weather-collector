
import json
import unittest
from pathlib import Path
from unittest.mock import patch

from app.collector.loop2 import (
    decode_loop2_packet,
    PacketLengthError,
    AckError,
    HeaderError,
    TerminatorError,
    CRCError,
)


FIXTURE_PATH = (
    Path(__file__).parent
    / "fixtures"
    / "loop2_samples.json"
)


class TestDavisLoop2(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        fixture = json.loads(FIXTURE_PATH.read_text())
        cls.samples = fixture["samples"]
        cls.packet = bytes.fromhex(
            cls.samples[0]["raw_hex"]
        )

    def test_real_sample_decoding(self):
        data = decode_loop2_packet(self.packet)

        self.assertEqual(data["protocol"], "LOOP2")
        self.assertEqual(data["packet_type"], 1)
        self.assertTrue(data["crc_valid"])

        self.assertEqual(data["inside_temperature_raw"], 705)
        self.assertEqual(data["inside_humidity_raw"], 48)
        self.assertEqual(data["outside_temperature_raw"], 532)
        self.assertEqual(data["outside_humidity_raw"], 64)

        self.assertEqual(data["barometric_sensor_raw"], 29972)
        self.assertEqual(data["absolute_pressure_raw"], 29972)

        self.assertEqual(data["wind_speed_raw_mph"], 0)
        self.assertEqual(data["wind_direction_raw_deg"], 81)
        self.assertEqual(data["dew_point_raw_f"], 41)

    def test_negative_temperatures(self):
        corrupted = bytearray(self.packet)

        # Temperatura interna: -10 (signed 16 bit).
        corrupted[10:12] = (-10).to_bytes(
            2,
            byteorder="little",
            signed=True,
        )

        # Temperatura esterna: -25 (signed 16 bit).
        corrupted[13:15] = (-25).to_bytes(
            2,
            byteorder="little",
            signed=True,
        )

        # Isola il test dalla verifica CRC:
        # qui verifichiamo esclusivamente la decodifica signed.
        with patch(
            "app.collector.loop2.verify_crc16",
            return_value=True,
        ):
            data = decode_loop2_packet(corrupted)

        self.assertEqual(data["inside_temperature_raw"], -10)
        self.assertEqual(data["outside_temperature_raw"], -25)

    def test_invalid_packet_length(self):
        with self.assertRaises(PacketLengthError):
            decode_loop2_packet(self.packet[:-1])

    def test_invalid_ack(self):
        corrupted = bytearray(self.packet)
        corrupted[0] = 0x00

        with self.assertRaises(AckError):
            decode_loop2_packet(corrupted)

    def test_invalid_header(self):
        corrupted = bytearray(self.packet)
        corrupted[1] = ord("X")

        with self.assertRaises(HeaderError):
            decode_loop2_packet(corrupted)

    def test_invalid_packet_type(self):
        corrupted = bytearray(self.packet)
        corrupted[5] = 0x02

        with self.assertRaises(HeaderError):
            decode_loop2_packet(corrupted)

    def test_invalid_terminator(self):
        corrupted = bytearray(self.packet)
        corrupted[96] = 0x00

        with self.assertRaises(TerminatorError):
            decode_loop2_packet(corrupted)

    def test_invalid_crc(self):
        corrupted = bytearray(self.packet)
        corrupted[20] ^= 0x01

        with self.assertRaises(CRCError):
            decode_loop2_packet(corrupted)

    def test_invalid_input_type(self):
        with self.assertRaises(TypeError):
            decode_loop2_packet("not a packet")


if __name__ == "__main__":
    unittest.main()

