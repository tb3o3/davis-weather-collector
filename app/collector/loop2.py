
"""Decoder binario per pacchetti Davis Vantage LOOP2.

Responsabilità:
- validare la risposta completa del comando LPS 2 1;
- verificare ACK, intestazione, tipo, terminatori e CRC;
- estrarre i campi LOOP2 come valori grezzi.

Le conversioni delle unità sono volutamente escluse.
"""

from app.collector.crc import verify_crc16


ACK = 0x06
PACKET_LENGTH = 100
LOOP_LENGTH = 99
PAYLOAD_LENGTH = 95

LF = 0x0A
CR = 0x0D


class Loop2Error(ValueError):
    """Errore generico durante la validazione LOOP2."""


class PacketLengthError(Loop2Error):
    """Lunghezza del pacchetto non valida."""


class AckError(Loop2Error):
    """ACK iniziale assente o non valido."""


class HeaderError(Loop2Error):
    """Identificatore o tipo di pacchetto non valido."""


class TerminatorError(Loop2Error):
    """Terminatori LOOP2 non validi."""


class CRCError(Loop2Error):
    """Controllo CRC non superato."""


def _u16(data: bytes, offset: int) -> int:
    """Legge un intero unsigned a 16 bit little-endian."""
    return int.from_bytes(
        data[offset:offset + 2],
        byteorder="little",
        signed=False,
    )


def _s16(data: bytes, offset: int) -> int:
    """Legge un intero signed a 16 bit little-endian."""
    return int.from_bytes(
        data[offset:offset + 2],
        byteorder="little",
        signed=True,
    )


def decode_loop2_packet(packet: bytes) -> dict:
    """Valida e decodifica una risposta completa LOOP2.

    Args:
        packet: risposta binaria completa, ACK incluso.

    Returns:
        Dizionario con i valori grezzi decodificati.

    Raises:
        PacketLengthError: lunghezza diversa da 100 byte.
        AckError: ACK iniziale diverso da 0x06.
        HeaderError: identificatore o tipo non valido.
        TerminatorError: LF o CR non validi.
        CRCError: CRC non valido.
    """
    if not isinstance(packet, (bytes, bytearray, memoryview)):
        raise TypeError("packet deve essere una sequenza di byte")

    packet = bytes(packet)

    if len(packet) != PACKET_LENGTH:
        raise PacketLengthError(
            f"Attesi {PACKET_LENGTH} byte, ricevuti {len(packet)}"
        )

    if packet[0] != ACK:
        raise AckError(
            f"ACK non valido: 0x{packet[0]:02X}"
        )

    loop_data = packet[1:]

    if loop_data[0:3] != b"LOO":
        raise HeaderError(
            f"Identificatore non valido: {loop_data[0:3]!r}"
        )

    if loop_data[4] != 1:
        raise HeaderError(
            f"Tipo pacchetto non valido: {loop_data[4]}"
        )

    if loop_data[95] != LF or loop_data[96] != CR:
        raise TerminatorError(
            "Terminatori LOOP2 non validi"
        )

    if not verify_crc16(loop_data):
        raise CRCError("CRC LOOP2 non valido")

    # I primi 95 byte contengono i campi informativi.
    payload = loop_data[:PAYLOAD_LENGTH]

    return {
        "protocol": "LOOP2",
        "packet_type": payload[4],

        # Informazioni generali
        "bar_trend": int.from_bytes(
            payload[3:4],
            byteorder="little",
            signed=True,
        ),

        # Barometro corrente: millesimi di inHg.
        "barometer_raw": _u16(payload, 7),

        # Temperature: valori grezzi in decimi di °F.
        # La conversione e la gestione dei valori speciali
        # saranno implementate separatamente.
        "inside_temperature_raw": _s16(payload, 9),
        "inside_humidity_raw": payload[11],
        "outside_temperature_raw": _s16(payload, 12),

        # Vento
        "wind_speed_raw_mph": payload[14],
        "wind_direction_raw_deg": _u16(payload, 16),
        "wind_speed_10min_raw": _u16(payload, 18),
        "wind_speed_2min_raw": _u16(payload, 20),
        "wind_gust_10min_raw": _u16(payload, 22),
        "wind_gust_direction_raw_deg": _u16(payload, 24),

        # Temperature derivate trasmesse dalla console.
        # Questi campi sono signed e in gradi Fahrenheit interi.
        "dew_point_raw_f": _s16(payload, 30),
        "outside_humidity_raw": payload[33],
        "heat_index_raw_f": _s16(payload, 35),
        "wind_chill_raw_f": _s16(payload, 37),
        "thsw_index_raw_f": _s16(payload, 39),

        # Pioggia e radiazione
        "rain_rate_raw": _u16(payload, 41),
        "uv_index_raw": payload[43],
        "solar_radiation_raw": _u16(payload, 44),
        "storm_rain_raw": _u16(payload, 46),
        "storm_start_date_raw": _u16(payload, 48),
        "daily_rain_raw": _u16(payload, 50),
        "rain_15min_raw": _u16(payload, 52),
        "rain_1hour_raw": _u16(payload, 54),
        "daily_et_raw": _u16(payload, 56),
        "rain_24hour_raw": _u16(payload, 58),

        # Pressione atmosferica
        "barometric_reduction_method": payload[60],
        "barometric_user_offset_raw": _u16(payload, 61),
        "barometric_calibration_raw": _u16(payload, 63),
        "barometric_sensor_raw": _u16(payload, 65),
        "absolute_pressure_raw": _u16(payload, 67),
        "altimeter_setting_raw": _u16(payload, 69),

        # Puntatori grafici
        "graph_pointers": list(payload[73:83]),

        # Informazioni di validazione
        "ack": ACK,
        "packet_length": len(packet),
        "loop_length": len(loop_data),
        "crc_valid": True,
    }
