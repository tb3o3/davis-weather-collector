
# Changelog

Tutte le modifiche significative al progetto Davis Weather Collector
saranno documentate in questo file.

Il formato segue le convenzioni di Keep a Changelog.
Le versioni utilizzano Semantic Versioning.

## [0.1.0] - 2026-12-07

### Added
- Prima struttura del Davis Weather Collector.
- Connessione TCP al datalogger Davis WeatherLink IP.
- Acquisizione singola del pacchetto LOOP2.
- Verifica CRC e decodifica dei dati meteorologici.
- Conversione delle misurazioni in unità metriche.
- Configurazione YAML centralizzata.
- Pubblicazione MQTT con Home Assistant Discovery.
- Servizio continuativo con gestione degli errori.
- Test automatici per collector, protocollo, sensori e MQTT.
- Prima unità systemd per Debian.
