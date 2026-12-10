# Changelog

Tutte le modifiche significative al progetto Davis Weather Collector
sono documentate in questo file.

Il formato segue le convenzioni di Keep a Changelog.
Le versioni utilizzano Semantic Versioning.

## [Unreleased]

### Added
- Script `update.sh` per la gestione degli aggiornamenti applicativi tramite GitHub Releases.
- Creazione di backup preventivi con checksum SHA-256.
- Rotazione automatica dei backup con conservazione degli ultimi cinque archivi.
- Preparazione e verifica della nuova versione in una directory temporanea.
- Rollback automatico in caso di errore durante l'attivazione.
- Comando per il ripristino manuale di un backup precedente.
- Selezione dinamica dello storage per il disco del container LXC.
- Richiesta della dimensione del disco durante l'installazione, con valore predefinito di 4 GB.

### Changed
- Aggiornato `install-container.sh` per verificare la presenza di `update.sh` nel repository.
- Installazione dell'updater separata dall'applicazione in `/usr/local/sbin/davis-weather-collector`.
- Esclusione di `update.sh` dalla directory applicativa durante l'installazione e gli aggiornamenti.
- Allineata la gestione dei valori THSW mancanti al comportamento del driver WeeWX: il campo viene considerato non disponibile quando il byte meno significativo vale `0xFF`.
- Aggiornato l'installer applicativo per escludere la cartella `tests/` dall'installazione nel container.
- Aggiornato `install-container.sh` per installare `curl` tra le dipendenze di sistema.
- Aggiunto l'aggiornamento completo dei pacchetti Debian tramite `apt-get full-upgrade`.
- Aggiunta la verifica dello stato dei pacchetti Debian tramite `dpkg --audit`.
- Rimosso il riferimento fisso allo storage del disco del container: viene ora selezionato tra quelli disponibili sul nodo Proxmox.
- La selezione dello storage del container viene proposta sia nella modalità predefinita sia nella modalità avanzata.
- La dimensione del disco viene richiesta in entrambe le modalità e viene espressa in GB interi.
- Corretto il formato del parametro `rootfs` passato a Proxmox, utilizzando il valore numerico della dimensione in GB senza suffisso.
- Migliorata la richiesta di conferma della creazione del container: visualizzazione `[s/N]`, Invio equivalente a No e nuova richiesta in caso di risposta non valida.

### Documentation
- Aggiornato il README con le procedure di controllo della versione, aggiornamento, backup e rollback.
- Documentata la separazione tra updater e applicazione nel container LXC Debian 13.
- Aggiornata la documentazione della procedura di installazione e della struttura del progetto.
- Chiarita la distinzione tra test disponibili nell'ambiente di sviluppo e componenti installati nel container.
- Documentate la selezione dinamica dello storage, la dimensione del disco e la gestione della conferma nell'installer Proxmox.
- Documentato l'aggiornamento dei pacchetti Debian durante l'installazione applicativa.

### Tests
- Verificata la sintassi Bash di `update.sh` e `install-container.sh`.
- Verificata la creazione dei backup e la rotazione automatica.
- Verificato il rollback completo in ambiente temporaneo, compresi configurazione, dati locali e unità systemd.
- Verificato che il rollback non avvii un servizio precedentemente fermo.
- Verificata la sintassi Bash degli script `install.sh`, `install-container.sh` e `update.sh`.
- Verificato il formato dei file modificati con `git diff --check`.
