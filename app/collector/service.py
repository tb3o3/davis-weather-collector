"""Servizio continuativo Davis Weather Collector.

Ogni ciclo:
1. acquisisce un singolo pacchetto LOOP2;
2. verifica e decodifica il pacchetto;
3. converte le misure;
4. pubblica su MQTT, se abilitato e connesso;
5. attende l'intervallo configurato.

La connessione MQTT rimane attiva indipendentemente
dall'acquisizione Davis. La riconnessione è gestita da Paho.

Non salva automaticamente acquisizioni diagnostiche.
"""

import signal
import sys
import threading

from contextlib import suppress
from typing import Any

from app.config.loader import load_config, ConfigurationError
from app.collector.connection import (
    receive_loop2_packet,
    DavisConnectionError,
)
from app.collector.loop2 import (
    decode_loop2_packet,
    Loop2Error,
)
from app.collector.sensors import convert_loop2_sensors
from app.mqtt.publisher import MqttPublisher, MqttError


def run_service(
    config: dict[str, Any],
    stop_event: threading.Event | None = None,
    max_cycles: int | None = None,
) -> int:
    """Esegue il collector fino alla richiesta di arresto.

    max_cycles è previsto per i test e non viene usato dal servizio reale.
    Gli errori di acquisizione o MQTT non interrompono il ciclo successivo.
    """

    if stop_event is None:
        stop_event = threading.Event()

    weatherlink = config["weatherlink"]
    sensors = config["sensors"]
    mqtt_config = config.get("mqtt", {})
    collector_config = config.get("collector", {})

    interval = collector_config.get("interval_seconds", 60)
    mqtt_enabled = mqtt_config.get("enabled", False)

    publisher = None
    cycle = 0

    print("Davis Weather Collector - servizio avviato")
    print(
        f"WeatherLink: {weatherlink['host']}:{weatherlink['port']}"
    )
    print(f"Intervallo: {interval:g} secondi")
    print(
        "MQTT: abilitato"
        if mqtt_enabled
        else "MQTT: disabilitato"
    )

    try:
        while not stop_event.is_set():
            cycle += 1
            print(f"\n--- Ciclo {cycle} ---")

            try:
                packet = receive_loop2_packet(
                    host=weatherlink["host"],
                    port=weatherlink["port"],
                    timeout=weatherlink["timeout"],
                )

                raw_data = decode_loop2_packet(packet)

                metrics = convert_loop2_sensors(
                    raw_data,
                    rain_resolution_mm=sensors["rain_resolution_mm"],
                )

                print("Pacchetto LOOP2 valido.")
                print(
                    "Temperatura esterna:",
                    metrics["temperature_outside_c"],
                    "°C",
                )
                print(
                    "Umidità esterna:",
                    metrics["humidity_outside_pct"],
                    "%",
                )
                print(
                    "Pressione:",
                    metrics["pressure_hpa"],
                    "hPa",
                )

                if mqtt_enabled:
                    try:
                        if publisher is None:
                            publisher_options = {
                                key: value
                                for key, value in mqtt_config.items()
                                if key != "enabled"
                            }
                            publisher = MqttPublisher(publisher_options)

                        # Un client già creato viene mantenuto anche quando
                        # il broker è irraggiungibile: Paho gestisce il retry.
                        # Si riprova connect() solo se l'avvio del client
                        # non è riuscito e il client non esiste.
                        if publisher.client is None:
                            publisher.connect()

                        if (
                            publisher.connected.is_set()
                            and publisher.client is not None
                            and publisher.client.is_connected()
                        ):
                            publisher.publish_measurements(metrics)
                            print("Misure pubblicate su MQTT.")
                        else:
                            print(
                                "MQTT non connesso: acquisizione Davis "
                                "regolarmente completata, pubblicazione "
                                "rimandata."
                            )

                    except (
                        MqttError,
                        ValueError,
                        RuntimeError,
                        OSError,
                    ) as exc:
                        print(
                            f"ATTENZIONE MQTT: {exc}",
                            file=sys.stderr,
                            flush=True,
                        )

                        # Non chiamare disconnect() qui:
                        # il client deve restare attivo per la
                        # riconnessione automatica gestita da Paho.

            except (
                DavisConnectionError,
                Loop2Error,
                ValueError,
            ) as exc:
                print(
                    f"ERRORE acquisizione: {exc}",
                    file=sys.stderr,
                    flush=True,
                )

            if max_cycles is not None and cycle >= max_cycles:
                break

            if stop_event.wait(interval):
                break

    finally:
        if publisher is not None:
            with suppress(MqttError, OSError, RuntimeError, ValueError):
                publisher.disconnect()

        print("\nDavis Weather Collector - servizio arrestato")

    return 0


def main() -> int:
    """Avvia il servizio e gestisce i segnali di arresto."""

    stop_event = threading.Event()

    def request_stop(signum, frame):
        print(f"\nRicevuta richiesta di arresto ({signum}).")
        stop_event.set()

    previous_sigint = signal.signal(signal.SIGINT, request_stop)
    previous_sigterm = signal.signal(signal.SIGTERM, request_stop)

    try:
        config = load_config()
        return run_service(config, stop_event=stop_event)

    except ConfigurationError as exc:
        print(f"ERRORE configurazione: {exc}", file=sys.stderr)
        return 1

    except KeyboardInterrupt:
        stop_event.set()
        return 0

    finally:
        signal.signal(signal.SIGINT, previous_sigint)
        signal.signal(signal.SIGTERM, previous_sigterm)


if __name__ == "__main__":
    sys.exit(main())
