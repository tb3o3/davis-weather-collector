# Changelog

Tutte le modifiche significative al progetto Davis Weather Collector
saranno documentate in questo file.

Il formato segue le convenzioni di Keep a Changelog.
Le versioni utilizzano Semantic Versioning.

## [0.2.0] - 2026-12-10

### Added
- Installer per la creazione automatizzata di un container LXC su Proxmox VE.
- Selezione interattiva di CTID, hostname, risorse, storage e bridge di rete.
- Configurazione dell'accesso SSH per root tramite password.
- Generazione delle chiavi host SSH durante l'installazione.
- Abilitazione e avvio del servizio SSH.
- Accesso automatico di root alla console del container Proxmox.
- Banner informativo all'apertura della shell, con informazioni sul sistema e sulla versione installata.
- Updater dedicato per la gestione degli aggiornamenti dell'applicazione.
- Creazione di backup prima degli aggiornamenti.
- Verifica dell'integrità dei backup tramite SHA-256.
- Rotazione dei backup, conservando gli ultimi cinque archivi.
- Funzione di rollback per ripristinare una versione precedente.

### Changed
- Migliorata la procedura di installazione su Debian 13.
- Migliorata la configurazione iniziale del container LXC.
- Migliorata la gestione della password root durante la creazione del container: inserimento nascosto, doppia conferma e lunghezza minima di 12 caratteri.
- La password viene trasferita al container tramite standard input, senza inserirla direttamente negli argomenti dei comandi.
- Aggiornata la documentazione per descrivere le procedure di installazione, configurazione SSH, aggiornamento e ripristino.
- Aggiornate le istruzioni relative alla gestione del servizio e alla console del container.

### Fixed
- Corretta la gestione dei valori THSW mancanti secondo il comportamento adottato da WeeWX.
- Migliorata la gestione dei valori sentinella nei campi di temperatura derivata.
- Esclusa la directory `tests/` dal pacchetto distribuito dall'installer.
- Corretta la gestione della dimensione del disco durante la creazione dei container su storage LVM-thin.
- Migliorata la verifica degli storage disponibili e dei bridge di rete.
- Corretta la gestione della configurazione SSH e delle informazioni mostrate al termine dell'installazione.

### Documentation
- Aggiornata la documentazione del protocollo LOOP2.
- Aggiornate le istruzioni per l'installazione manuale su Debian 13.
- Aggiornate le istruzioni per l'installazione automatizzata su Proxmox VE.
- Documentate le procedure di aggiornamento, backup e rollback.
- Aggiornato il README con le nuove funzionalità e le procedure operative.

## [0.1.0] - 2026-12-07

### Added
- Prima struttura del Davis Weather Collector.
- Connessione TCP locale al datalogger Davis WeatherLink IP.
- Acquisizione dei dati meteorologici tramite protocollo LOOP2.
- Verifica della lunghezza, dell'ACK, dei terminatori e del CRC dei pacchetti ricevuti.
- Decodifica dei dati meteorologici e conversione delle unità di misura in sistema metrico.
- Configurazione tramite file YAML.
- Supporto alla pubblicazione dei dati tramite MQTT.
- Integrazione con Home Assistant tramite MQTT Discovery.
- Servizio di acquisizione continuativa con intervallo configurabile.
- Gestione degli errori di connessione e pubblicazione MQTT.
- Test automatici e campioni di pacchetti LOOP2.
- Unità systemd per l'esecuzione del collector su Debian.
