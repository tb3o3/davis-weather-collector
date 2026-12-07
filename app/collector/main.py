
"""Punto di ingresso del Davis Weather Collector.

Modalità:
- fixture: elabora un campione LOOP2 già acquisito;
- live: acquisisce un singolo pacchetto dal WeatherLink IP.

Le acquisizioni live non vengono salvate automaticamente.
Il salvataggio diagnostico si attiva con --save-capture.
La pubblicazione MQTT avviene solo in modalità live e se abilitata.
Non esegue polling automatico.
"""

import argparse
import json
import sys

from contextlib import suppress
from datetime import datetime
from pathlib import Path
from typing import Any

from app.config.loader import load_config, ConfigurationError
from app.collector.connection import (
    receive_loop2_packet,
    DavisConnectionError,
    LOOP2_COMMAND,
)
from app.collector.loop2 import (
    decode_loop2_packet,
    Loop2Error,
    PACKET_LENGTH,
)
from app.collector.sensors import convert_loop2_sensors
from app.mqtt.publisher import MqttPublisher, MqttError


PROJECT_ROOT = Path(__file__).resolve().parents[2]

DEFAULT_FIXTURE = PROJECT_ROOT / "tests" / "fixtures" / "loop2_samples.json"
DEFAULT_CAPTURE_DIR = PROJECT_ROOT / "data" / "captures"


def load_fixture(path: Path) -> bytes:
    """Carica il primo campione LOOP2 dalla fixture JSON."""

    try:
        with path.open("r", encoding="utf-8") as file:
            content = json.load(file)
    except FileNotFoundError as exc:
        raise ValueError(f"Fixture non trovata: {path}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"Fixture JSON non valida: {exc}") from exc
    except OSError as exc:
        raise ValueError(f"Impossibile leggere la fixture: {exc}") from exc

    samples = content.get("samples") if isinstance(content, dict) else None

    if not isinstance(samples, list) or not samples:
        raise ValueError("La fixture non contiene campioni.")

    sample = samples[0]

    if not isinstance(sample, dict):
        raise ValueError("Il primo campione della fixture non è valido.")

    raw_hex = sample.get("raw_hex")

    if not isinstance(raw_hex, str) or not raw_hex.strip():
        raise ValueError("Il campione non contiene il campo raw_hex.")

    try:
        return bytes.fromhex(raw_hex)
    except ValueError as exc:
        raise ValueError(
            "Il campo raw_hex contiene dati non validi."
        ) from exc


def acquire_packet(
    mode: str,
    fixture_path: Path,
    config: dict[str, Any] | None = None,
) -> bytes:
    """Ottiene un pacchetto LOOP2 dalla fixture o dal datalogger."""

    if mode == "fixture":
        print(f"Modalità: fixture ({fixture_path})")
        return load_fixture(fixture_path)

    if config is None:
        config = load_config()

    weatherlink = config["weatherlink"]

    print(f"Modalità live: {weatherlink['host']}:{weatherlink['port']}")

    return receive_loop2_packet(
        host=weatherlink["host"],
        port=weatherlink["port"],
        timeout=weatherlink["timeout"],
    )

def publish_mqtt_measurements(
    metrics: dict[str, Any],
    mqtt_config: dict[str, Any],
) -> bool:
    """Pubblica le misure MQTT senza compromettere l'acquisizione."""

    if not mqtt_config.get("enabled", False):
        return False

    publisher = None

    try:
        publisher_config = {
            key: value
            for key, value in mqtt_config.items()
            if key != "enabled"
        }

        publisher = MqttPublisher(publisher_config)
        publisher.connect()
        publisher.publish_measurements(metrics)

        print("\nMisure pubblicate su MQTT.")
        return True

    except (MqttError, ValueError) as exc:
        print(
            f"\nATTENZIONE: pubblicazione MQTT non riuscita: {exc}",
            file=sys.stderr,
        )
        return False

    finally:
        if publisher is not None:
            with suppress(MqttError, OSError, RuntimeError):
                publisher.disconnect()

def save_capture(
    packet: bytes,
    raw_data: dict[str, Any],
    metrics: dict[str, Any],
    capture_dir: Path = DEFAULT_CAPTURE_DIR,
    config: dict[str, Any] | None = None,
) -> Path:
    """Salva un'acquisizione reale in un file JSON autonomo."""

    if config is None:
        config = load_config()

    weatherlink = config["weatherlink"]
    sensors = config["sensors"]

    timestamp = datetime.now().astimezone()

    filename = timestamp.strftime("loop2_%Y%m%d_%H%M%S_%f.json")

    capture_dir.mkdir(parents=True, exist_ok=True)

    capture = {
        "id": filename.removesuffix(".json"),
        "description": "Acquisizione reale Davis WeatherLink IP",
        "station": {
            "model": "Davis Vantage Vue",
            "logger": "WeatherLink IP",
            "protocol": "LOOP2",
        },
        "timestamp": timestamp.isoformat(),
        "capture": {
            "host": weatherlink["host"],
            "port": weatherlink["port"],
            "command": LOOP2_COMMAND.decode("ascii").strip(),
            "expected_length": PACKET_LENGTH,
            "received_length": len(packet),
            "ack": f"{packet[0]:02x}" if packet else None,
        },
        "conversion": {
            "rain_resolution_mm": sensors["rain_resolution_mm"],
        },
        "raw_hex": packet.hex(" "),
        "raw_data": raw_data,
        "measurements": metrics,
        "validation": {
            "packet_decoded": True,
            "ack_verified": raw_data.get("ack") == 0x06,
            "crc_verified": raw_data.get("crc_valid") is True,
            "console_compared": False,
        },
    }

    output_path = capture_dir / filename
    temporary_path = capture_dir / f"{filename}.tmp"

    try:
        temporary_path.write_text(
            json.dumps(capture, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        temporary_path.replace(output_path)

    except OSError:
        with suppress(OSError):
            temporary_path.unlink(missing_ok=True)
        raise

    return output_path


def print_measurements(
    raw: dict[str, Any],
    metrics: dict[str, Any],
) -> None:
    """Stampa le misure principali."""

    print("\n--- Davis Vantage Vue ---")
    print("Protocollo:", raw["protocol"])
    print("CRC valido:", raw["crc_valid"])

    print("\nMisure:")
    print("Temperatura interna:", metrics["temperature_inside_c"], "°C")
    print("Umidità interna:", metrics["humidity_inside_pct"], "%")
    print("Temperatura esterna:", metrics["temperature_outside_c"], "°C")
    print("Umidità esterna:", metrics["humidity_outside_pct"], "%")
    print("Pressione:", metrics["pressure_hpa"], "hPa")
    print("Velocità vento:", metrics["wind_speed_kmh"], "km/h")
    print("Direzione vento:", metrics["wind_direction_deg"], "°")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Davis Weather Collector"
    )

    parser.add_argument(
        "--mode",
        choices=("fixture", "live"),
        default="fixture",
        help="Origine del pacchetto (default: fixture).",
    )

    parser.add_argument(
        "--fixture",
        type=Path,
        default=DEFAULT_FIXTURE,
        help="Percorso del file JSON con il campione LOOP2.",
    )

    parser.add_argument(
        "--capture-dir",
        type=Path,
        default=DEFAULT_CAPTURE_DIR,
        help="Directory di destinazione delle acquisizioni diagnostiche.",
    )

    parser.add_argument(
        "--save-capture",
        action="store_true",
        help="Salva il pacchetto live in un JSON diagnostico.",
    )

    args = parser.parse_args()

    if args.save_capture and args.mode != "live":
        parser.error(
            "--save-capture può essere usato soltanto con --mode live."
        )

    try:
        config = load_config()

        packet = acquire_packet(
            args.mode,
            args.fixture,
            config=config,
        )

        raw_data = decode_loop2_packet(packet)

        rain_resolution_mm = config["sensors"]["rain_resolution_mm"]

        metrics = convert_loop2_sensors(
            raw_data,
            rain_resolution_mm=rain_resolution_mm,
        )

        print_measurements(raw_data, metrics)

        if args.mode == "live":
            mqtt_config = config.get("mqtt", {})

            if mqtt_config.get("enabled", False):
                publish_mqtt_measurements(metrics, mqtt_config)

            if args.save_capture:
                try:
                    saved_path = save_capture(
                        packet,
                        raw_data,
                        metrics,
                        args.capture_dir,
                        config=config,
                    )

                    print("\nAcquisizione diagnostica salvata:")
                    print(saved_path)

                except (OSError, ConfigurationError) as exc:
                    print(
                        f"\nATTENZIONE: acquisizione riuscita, "
                        f"ma salvataggio non riuscito: {exc}",
                        file=sys.stderr,
                    )
            else:
                print(
                    "\nAcquisizione completata. "
                    "Nessun file diagnostico salvato."
                )

        return 0

    except (
        ConfigurationError,
        DavisConnectionError,
        Loop2Error,
        ValueError,
    ) as exc:
        print(f"\nERRORE: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())

