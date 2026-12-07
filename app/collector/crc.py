
"""CRC-16 utilizzato dal protocollo Davis Vantage.

Implementazione CRC-16/CCITT con:
- polinomio: 0x1021
- valore iniziale: 0x0000
- nessuna riflessione
- nessuno XOR finale

Per un blocco Davis completo, comprensivo dei due byte CRC,
il valore restituito deve essere 0x0000.
"""


def crc16(data: bytes | bytearray | memoryview, crc_start: int = 0) -> int:
    """Calcola il CRC-16 su una sequenza di byte.

    Args:
        data: dati binari da verificare.
        crc_start: valore iniziale del CRC (default 0).

    Returns:
        CRC a 16 bit.

    Raises:
        TypeError: se data non è una sequenza di byte.
        ValueError: se crc_start non è compreso tra 0 e 65535.
    """
    if not isinstance(data, (bytes, bytearray, memoryview)):
        raise TypeError("data deve essere bytes, bytearray o memoryview")

    if not isinstance(crc_start, int) or not 0 <= crc_start <= 0xFFFF:
        raise ValueError("crc_start deve essere un intero tra 0 e 65535")

    crc = crc_start

    for byte in data:
        crc ^= byte << 8

        for _ in range(8):
            if crc & 0x8000:
                crc = ((crc << 1) ^ 0x1021) & 0xFFFF
            else:
                crc = (crc << 1) & 0xFFFF

    return crc


def verify_crc16(data: bytes | bytearray | memoryview) -> bool:
    """Restituisce True se il blocco completo supera il controllo CRC."""
    return crc16(data) == 0
