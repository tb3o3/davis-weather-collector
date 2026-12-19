# Changelog

Tutte le modifiche significative al progetto Davis Weather Collector
saranno documentate in questo file.

Il formato segue le convenzioni di Keep a Changelog.
Le versioni utilizzano Semantic Versioning.

## [0.3.1] - 2026-12-19

### Added
- Aggiornamento automatico dell'updater insieme all'applicazione.
- Test automatici per la procedura di aggiornamento e rollback.

### Changed
- Preparazione e verifica dell'updater in staging prima dell'attivazione.
- Sostituzione atomica dell'updater dopo l'attivazione e la verifica del servizio.
- Ripristino transazionale dell'applicazione, dell'unità systemd e dello stato del servizio.

### Fixed
- Ripristino dello stato del servizio in caso di interruzione durante l'aggiornamento.

## [0.3.0] - 2026-12-15

### Added
- Riconnessione MQTT automatica al ripristino del broker, con intervallo progressivo da 5 a 30 secondi.
- Ripubblicazione automatica dello stato di disponibilità e delle configurazioni Home Assistant MQTT Discovery dopo ogni riconnessione.

### Changed
- L'acquisizione dei dati Davis prosegue indipendentemente dalla disponibilità temporanea del broker MQTT.
- Migliorata la gestione degli errori di connessione e pubblicazione MQTT, evitando di interrompere il servizio in caso di disconnessioni temporanee.


## [0.2.2] - 2026-12-12

### Fixed
- Corretta la conversione della raffica massima del vento a 10 minuti da mph a km/h, eliminando la divisione impropria per 10.

## [0.2.1] - 2026-12-11

### Fixed
- Corretta la gestione ricorsiva dei permessi durante l'installazione dell'applicazione, per garantire l'accesso ai file e alle dipendenze Python all'utente del servizio.
- Aggiunta la verifica delle dipendenze e degli import Python con l'effettivo utente del servizio durante l'installazione.
- Corretta la preparazione dell'ambiente Python durante gli aggiornamenti e i rollback, con normalizzazione ricorsiva della proprietà e dei permessi.
- Migliorata la verifica dell'applicazione temporanea prima della sua attivazione, eseguendo gli import come utente del servizio.
- Corretta la selezione automatica dell'ultimo archivio di backup durante il rollback.
- Migliorata la verifica dell'avvio del servizio durante il ripristino automatico, introducendo un tempo di attesa per verificarne l'effettiva attivazione.

### Changed
- L'installer Proxmox rileva il fuso orario configurato sul nodo e lo applica al container LXC.
- L'installer Debian rileva e mantiene il fuso orario già configurato nel sistema, senza imporre un fuso orario specifico.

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
