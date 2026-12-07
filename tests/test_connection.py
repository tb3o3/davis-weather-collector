
import socket
import unittest
from unittest.mock import patch, MagicMock

from app.collector.connection import (
    receive_loop2_packet,
    DavisTimeoutError,
    DavisPacketReceiveError,
    DavisConnectionError,
    EXPECTED_PACKET_LENGTH,
    LOOP2_COMMAND,
)


class TestDavisConnection(unittest.TestCase):

    def setUp(self):
        self.packet = bytes(range(100))

    @patch("app.collector.connection.socket.create_connection")
    def test_receive_complete_packet(self, mock_create):
        connection = MagicMock()
        connection.recv.side_effect = [
            self.packet[:40],
            self.packet[40:75],
            self.packet[75:],
        ]
        mock_create.return_value.__enter__.return_value = connection

        result = receive_loop2_packet("192.0.2.10", 22222)

        self.assertEqual(result, self.packet)
        self.assertEqual(len(result), EXPECTED_PACKET_LENGTH)

        connection.sendall.assert_called_once_with(LOOP2_COMMAND)
        mock_create.assert_called_once_with(
            ("192.0.2.10", 22222),
            timeout=3.0,
        )
        mock_create.return_value.__exit__.assert_called_once()

    @patch("app.collector.connection.socket.create_connection")
    def test_connection_closed_before_complete_packet(self, mock_create):
        connection = MagicMock()
        connection.recv.side_effect = [
            self.packet[:50],
            b"",
        ]
        mock_create.return_value.__enter__.return_value = connection

        with self.assertRaises(DavisPacketReceiveError):
            receive_loop2_packet("192.0.2.10", 22222)

        mock_create.return_value.__exit__.assert_called_once()

    @patch("app.collector.connection.socket.create_connection")
    def test_timeout_during_receive(self, mock_create):
        connection = MagicMock()
        connection.recv.side_effect = socket.timeout
        mock_create.return_value.__enter__.return_value = connection

        with self.assertRaises(DavisTimeoutError):
            receive_loop2_packet("192.0.2.10", 22222)

        mock_create.return_value.__exit__.assert_called_once()

    @patch("app.collector.connection.socket.create_connection")
    def test_connection_error(self, mock_create):
        mock_create.side_effect = OSError("Connection refused")

        with self.assertRaises(DavisConnectionError):
            receive_loop2_packet("192.0.2.10", 22222)

    def test_invalid_host(self):
        with self.assertRaises(ValueError):
            receive_loop2_packet("", 22222)

    def test_invalid_port(self):
        with self.assertRaises(ValueError):
            receive_loop2_packet("192.0.2.10", 0)

    def test_invalid_timeout(self):
        with self.assertRaises(ValueError):
            receive_loop2_packet("192.0.2.10", 22222, timeout=0)

    @patch("app.collector.connection.socket.create_connection")
    def test_command_sent_only_once(self, mock_create):
        connection = MagicMock()
        connection.recv.return_value = self.packet
        mock_create.return_value.__enter__.return_value = connection

        receive_loop2_packet("192.0.2.10", 22222)

        connection.sendall.assert_called_once_with(LOOP2_COMMAND)


if __name__ == "__main__":
    unittest.main()
