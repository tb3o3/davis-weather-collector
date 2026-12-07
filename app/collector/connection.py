
"""Connessione TCP al datalogger Davis WeatherLink IP.

Invia una singola richiesta LOOP2, riceve il pacchetto completo
e chiude la connessione.

Non esegue decodifica, conversioni o polling automatico.
"""

import socket


LOOP2_COMMAND = b"LPS 2 1\n"
EXPECTED_PACKET_LENGTH = 100
DEFAULT_TIMEOUT = 3.0


class DavisConnectionError(Exception):
    """Errore durante la comunicazione con il datalogger Davis."""


class DavisTimeoutError(DavisConnectionError):
    """Timeout durante la comunicazione con il datalogger."""


class DavisPacketReceiveError(DavisConnectionError):
    """Pacchetto ricevuto incompleto o connessione interrotta."""


def receive_loop2_packet(
    host: str,
    port: int,
    timeout: float = DEFAULT_TIMEOUT,
) -> bytes:
    """Richiede e riceve un singolo pacchetto LOOP2.

    Args:
        host: indirizzo IP o nome host del WeatherLink IP.
        port: porta TCP del datalogger.
        timeout: timeout massimo in secondi.

    Returns:
        Pacchetto completo di 100 byte, ACK incluso.

    Raises:
        ValueError: configurazione non valida.
        DavisTimeoutError: timeout durante la comunicazione.
        DavisPacketReceiveError: risposta incompleta.
        DavisConnectionError: errore di connessione o trasmissione.
    """
    if not isinstance(host, str) or not host.strip():
        raise ValueError("host deve essere una stringa non vuota")

    if isinstance(port, bool) or not isinstance(port, int):
        raise ValueError("port deve essere un numero intero")

    if not 1 <= port <= 65535:
        raise ValueError("port deve essere compresa tra 1 e 65535")

    if (
        isinstance(timeout, bool)
        or not isinstance(timeout, (int, float))
        or timeout <= 0
    ):
        raise ValueError("timeout deve essere un numero positivo")

    try:
        with socket.create_connection(
            (host.strip(), port),
            timeout=float(timeout),
        ) as connection:
            connection.settimeout(float(timeout))
            connection.sendall(LOOP2_COMMAND)

            packet = bytearray()

            while len(packet) < EXPECTED_PACKET_LENGTH:
                remaining = EXPECTED_PACKET_LENGTH - len(packet)
                chunk = connection.recv(remaining)

                if not chunk:
                    raise DavisPacketReceiveError(
                        "Connessione chiusa dal datalogger: "
                        f"ricevuti {len(packet)} byte su "
                        f"{EXPECTED_PACKET_LENGTH}"
                    )

                packet.extend(chunk)

            return bytes(packet)

    except socket.timeout as exc:
        raise DavisTimeoutError(
            f"Timeout durante la comunicazione con {host}:{port}"
        ) from exc

    except DavisConnectionError:
        raise

    except OSError as exc:
        raise DavisConnectionError(
            f"Errore TCP verso {host}:{port}: {exc}"
        ) from exc
