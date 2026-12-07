# Changelog

Tutte le modifiche significative al progetto Davis Weather Collector
sono documentate in questo file.

Il formato segue le convenzioni di Keep a Changelog.
Le versioni utilizzano Semantic Versioning.

## [Unreleased]

### Changed
- Allineata la gestione dei valori THSW mancanti al comportamento del driver WeeWX: il campo viene considerato non disponibile quando il byte meno significativo vale `0xFF`.

### Added
- Conversione dell'evapotraspirazione giornaliera (Daily ET)
  da millesimi di pollice a millimetri.
- Test automatici per la conversione ET e la gestione dei valori non validi.

### Documentation
- Aggiornata la documentazione del protocollo LOOP2 per Daily ET.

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
- Installer automatico per la creazione di container LXC Debian 13 su Proxmox VE.
- Installer applicativo per Debian 13.
- Configurazione automatica dell'utente di servizio e dell'ambiente virtuale Python.
- Installazione delle dipendenze tramite requirements.lock.
- Installazione e verifica del servizio systemd.
- Documentazione della procedura di installazione.
