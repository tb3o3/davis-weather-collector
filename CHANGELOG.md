# Changelog

Tutte le modifiche significative al progetto Davis Weather Collector
sono documentate in questo file.

Il formato segue le convenzioni di Keep a Changelog.
Le versioni utilizzano Semantic Versioning.

## [Unreleased]

## [Unreleased]

### Added
- Script `update.sh` per la gestione degli aggiornamenti applicativi tramite GitHub Releases.
- Creazione di backup preventivi con checksum SHA-256.
- Rotazione automatica dei backup con conservazione degli ultimi cinque archivi.
- Preparazione e verifica della nuova versione in una directory temporanea.
- Rollback automatico in caso di errore durante l'attivazione.
- Comando per il ripristino manuale di un backup precedente.

### Changed
- Aggiornato `install-container.sh` per verificare la presenza di `update.sh` nel repository.
- Installazione dell'updater separata dall'applicazione in `/usr/local/sbin/davis-weather-collector`.
- Esclusione di `update.sh` dalla directory applicativa durante l'installazione e gli aggiornamenti.
- Allineata la gestione dei valori THSW mancanti al comportamento del driver WeeWX: il campo viene considerato non disponibile quando il byte meno significativo vale `0xFF`.
- Aggiornato l'installer applicativo per escludere la cartella `tests/` dall'installazione nel container.

### Documentation
- Aggiornato il README con le procedure di controllo della versione, aggiornamento, backup e rollback.
- Documentata la separazione tra updater e applicazione nel container LXC Debian 13.
- Aggiornata la documentazione della procedura di installazione e della struttura del progetto.
- Chiarita la distinzione tra test disponibili nell'ambiente di sviluppo e componenti installati nel container.

### Tests
- Verificata la sintassi Bash di `update.sh` e `install-container.sh`.
- Verificata la creazione dei backup e la rotazione automatica.
- Verificato il rollback completo in ambiente temporaneo, compresi configurazione, dati locali e unità systemd.
- Verificato che il rollback non avvii un servizio precedentemente fermo.
