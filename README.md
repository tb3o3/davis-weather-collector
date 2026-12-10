# Davis Weather Collector

**Versione:** 0.2.0
**Autore:** Davide Spaccatrosi
**Copyright © 2026 Davide Spaccatrosi**

Davis Weather Collector è un servizio leggero per acquisire localmente i dati meteorologici di una stazione Davis Vantage Vue tramite datalogger WeatherLink IP.

I dati vengono decodificati, convertiti in unità metriche e possono essere pubblicati su MQTT, con supporto Home Assistant MQTT Discovery.

Il progetto è progettato per essere installato in un container LXC Debian 13 non privilegiato su Proxmox VE. È disponibile anche una procedura di installazione manuale su Debian 13.

---

## 1. Obiettivi

- Acquisire i dati direttamente dal WeatherLink IP tramite rete Ethernet.
- Decodificare i pacchetti Davis LOOP2.
- Verificare l'integrità dei pacchetti tramite CRC.
- Convertire le misurazioni in unità metriche.
- Pubblicare i dati su MQTT.
- Integrare automaticamente i sensori in Home Assistant.
- Mantenere invariato il normale funzionamento e l'upload verso il cloud Davis.

## 2. Architettura

Il collector utilizza connessioni TCP brevi al datalogger:

1. Apertura della connessione TCP.
2. Invio del comando LOOP2.
3. Ricezione del pacchetto.
4. Verifica della struttura e della lunghezza.
5. Verifica CRC.
6. Decodifica e conversione delle misurazioni.
7. Chiusura della connessione.
8. Pubblicazione MQTT, se abilitata.

Il servizio ripete il ciclo secondo l'intervallo configurato.

Non vengono modificati i parametri del datalogger e non viene sostituito il servizio cloud Davis.

L'acquisizione locale è indipendente dall'upload originale Davis. La compatibilità operativa nell'impianto reale deve comunque essere verificata durante la prima messa in esercizio.

## 3. Requisiti

### 3.1 Installazione su Proxmox VE

- Proxmox VE.
- Accesso amministrativo al nodo Proxmox tramite utente root.
- Connessione Internet dal nodo Proxmox.
- Git installato sul nodo Proxmox.
- Storage disponibile per il container e per il template Debian.
- Bridge di rete configurato.
- DNS e accesso Internet dal container durante l'installazione.

### 3.2 Ambiente applicativo

- Debian 13.
- Architettura AMD64.
- Container LXC non privilegiato, se installato su Proxmox.
- Python 3 con supporto virtual environment.
- Accesso TCP al WeatherLink IP sulla porta configurata.
- Broker MQTT, facoltativo.
- systemd per l'esecuzione come servizio.

## 4. Installazione su Proxmox VE

L'installazione automatizzata è suddivisa in due fasi:

1. Creazione e configurazione del container LXC su Proxmox.
2. Installazione dell'applicazione all'interno del container.

La procedura utilizza due script distinti:

- `install.sh`: eseguito sul nodo Proxmox.
- `install-container.sh`: eseguito all'interno del container Debian 13.

### 4.1 Preparazione del nodo Proxmox

Accedere alla shell del nodo Proxmox con l'utente root.

Se Git non è già installato, eseguire:

```bash
apt update
apt install -y git
```

Scaricare il repository ufficiale:

```bash
git clone https://github.com/tb3o3/davis-weather-collector.git
```

Entrare nella directory del progetto:

```bash
cd davis-weather-collector
```

### 4.2 Avvio dell'installer Proxmox

Eseguire:

```bash
bash install.sh
```

Lo script verifica la disponibilità dei comandi necessari e l'ambiente Proxmox.

L'esecuzione richiede i privilegi di root.

### 4.3 Modalità di installazione

L'installer dispone di due modalità.

**Modalità predefinita**

Utilizza i valori consigliati dal progetto e individua automaticamente le risorse disponibili sul nodo Proxmox.

La selezione dello storage per il disco del container viene comunque proposta, mostrando gli storage rilevati e utilizzabili. Il primo storage disponibile viene proposto come scelta predefinita.

**Modalità avanzata**

Permette di personalizzare i parametri del container, compresa la configurazione di rete con indirizzo IPv4 statico.

### 4.4 Parametri predefiniti

| Risorsa | Valore |
|---|---|
| Hostname | `davis-weather` |
| Sistema operativo | Debian 13 |
| Architettura | AMD64 |
| CPU | 1 core |
| RAM | 512 MB |
| Swap | 512 MB |
| Disco | 4 GB |
| Storage container | Selezionabile tra quelli disponibili |
| Storage template preferito | `local` |
| Bridge preferito | `vmbr0` |
| Rete | DHCP |
| Container | Non privilegiato |
| Avvio automatico LXC | Abilitato |
| Avvio automatico collector | Disabilitato |

Gli storage vengono individuati dinamicamente tra quelli disponibili sul nodo Proxmox. Non è richiesto che lo storage del container abbia un nome specifico.

La dimensione del disco viene richiesta durante l'installazione, con valore predefinito di 4 GB. È possibile indicare una diversa dimensione esprimendola in GB interi.

Lo storage del template Debian viene individuato in base alla configurazione dell'installer; nella modalità avanzata è possibile selezionarlo tra quelli disponibili.

Il bridge di rete viene individuato tra quelli presenti sul nodo Proxmox.

In modalità avanzata è possibile selezionare o personalizzare:

- Storage per il disco del container.
- Storage per il template Debian.
- Bridge di rete.
- CTID.
- Nome del container.
- CPU.
- Memoria RAM.
- Swap.
- Dimensione del disco.
- Configurazione di rete DHCP o IPv4 statica.

L'indirizzo IPv4 e il gateway vengono verificati prima della creazione del container.

### 4.5 Conferma e creazione del container

Prima di creare il container, l'installer mostra i parametri selezionati e richiede una conferma.

La richiesta utilizza il formato:

```text
[s/N]
```

- `s`: conferma la creazione.
- `n`: annulla la procedura.
- Invio senza risposta: equivale a No.
- Una risposta non valida provoca una nuova richiesta di conferma.

La creazione del disco utilizza il formato di dimensionamento previsto da Proxmox per lo storage selezionato.

Dopo la conferma, l'installer richiede la password dell'utente root del container.

La password:

- Deve contenere almeno 12 caratteri.
- Viene richiesta due volte per verificarne la corrispondenza.
- Non viene mostrata durante l'inserimento.
- Viene impostata all'interno del container dopo la sua creazione.
- Non viene inserita nei parametri dei comandi né registrata nei messaggi dell'installer.

### 4.6 Creazione del container e installazione applicativa

Dopo la conferma dei parametri e l'impostazione della password root, `install.sh`:

- Individua il template Debian 13 standard AMD64.
- Scarica il template, se non è già presente.
- Crea il container LXC non privilegiato.
- Configura la rete.
- Abilita l'avvio automatico del container.
- Avvia il container.
- Verifica la disponibilità DNS.
- Scarica `install-container.sh` dal repository GitHub.
- Verifica la sintassi dello script applicativo.
- Trasferisce ed esegue l'installer all'interno del container.
- Verifica il completamento dell'installazione.

L'installazione applicativa viene eseguita automaticamente all'interno del container.

Non è necessario eseguire manualmente una seconda installazione quando si utilizza la procedura completa su Proxmox.

Durante l'installazione applicativa vengono inoltre configurati:

- Accesso SSH per l'utente root tramite password.
- Generazione automatica delle chiavi host SSH mancanti.
- Avvio automatico del servizio SSH.
- Accesso automatico dell'utente root alla console del container da Proxmox.
- Banner informativo all'apertura di una shell interattiva.

Il servizio `davis-weather-collector` rimane disabilitato e non viene avviato automaticamente.

Se la procedura viene interrotta dopo la creazione del container, lo script segnala che il container potrebbe essere stato creato parzialmente. Non lo elimina automaticamente: occorre verificarne lo stato prima di riprendere o ripetere l'installazione.

## 5. Installazione manuale su Debian 13

È possibile installare l'applicazione anche in un container Debian 13 creato manualmente o su un sistema Debian 13 compatibile.

Accedere al sistema come root.

Installare gli strumenti necessari:

```bash
apt update
apt install -y ca-certificates curl
```

Scaricare l'installer applicativo:

```bash
curl -fsSL https://raw.githubusercontent.com/tb3o3/davis-weather-collector/main/install-container.sh -o /root/install-container.sh
```

Eseguire:

```bash
bash /root/install-container.sh
```

Lo script verifica che il sistema sia Debian 13 e che venga eseguito con privilegi root.

Installa le dipendenze di sistema, aggiorna i pacchetti Debian, clona il repository GitHub e prepara l'ambiente applicativo.

La procedura applicativa configura anche il servizio SSH per consentire l'accesso root tramite password e genera automaticamente le chiavi host SSH mancanti.

Nell'installazione manuale la password root deve essere già impostata o deve essere configurata separatamente dall'amministratore. L'installer applicativo non imposta una nuova password root.

La configurazione dell'autologin della console Proxmox è pertinente all'installazione su container LXC gestiti da Proxmox.

## 6. Installazione applicativa

Lo script `install-container.sh` si occupa di:

- Verificare la versione Debian 13.
- Aggiornare gli indici dei pacchetti Debian.
- Aggiornare i pacchetti installati tramite `apt-get full-upgrade`.
- Verificare lo stato del database dei pacchetti con `dpkg --audit`.
- Interrompere l'installazione se vengono rilevati pacchetti con configurazione incompleta.
- Installare le dipendenze di sistema:
  - `ca-certificates`
  - `curl`
  - `git`
  - `python3`
  - `python3-venv`
  - `python3-pip`
- Clonare il branch `main` del repository GitHub.
- Verificare la presenza dei file necessari.
- Creare l'utente e il gruppo di servizio `davis`, se non già presenti.
- Preparare la directory `/opt/davis-weather-collector`.
- Copiare i file necessari all'esecuzione dell'applicazione.
- Escludere la directory `tests/`, i campioni di test, le configurazioni locali, gli ambienti virtuali, le cache e lo script updater.
- Creare l'ambiente virtuale Python.
- Aggiornare pip nell'ambiente virtuale.
- Installare le dipendenze dalle versioni bloccate in `requirements.lock`.
- Installare il servizio systemd.
- Installare separatamente il comando di aggiornamento.
- Configurare SSH per l'accesso root tramite password.
- Generare automaticamente le chiavi host SSH mancanti.
- Abilitare e avviare il servizio SSH.
- Configurare l'autologin root nella console del container LXC.
- Installare il banner informativo per le shell interattive.
- Impostare i permessi delle directory e dei file.
- Ricaricare la configurazione systemd.
- Verificare le dipendenze Python.
- Verificare il file di servizio con `systemd-analyze verify`.

La configurazione locale viene creata a partire da `app/config/config.yaml.example`, senza sovrascrivere un'eventuale configurazione esistente.

### 6.1 Directory di installazione

L'applicazione viene installata in:

```text
/opt/davis-weather-collector
```

La configurazione effettiva si trova in:

```text
/opt/davis-weather-collector/app/config/config.yaml
```

La configurazione SSH dedicata al progetto viene installata in:

```text
/etc/ssh/sshd_config.d/00-davis-weather-collector.conf
```

Il banner informativo viene installato in:

```text
/etc/profile.d/davis-weather-collector.sh
```

La configurazione dell'accesso automatico alla console viene gestita tramite override systemd dei servizi getty del container.

### 6.2 Utente e permessi

L'installer crea, se non già presenti:

- Utente di sistema: `davis`
- Gruppo di sistema: `davis`

L'utente non dispone di una shell interattiva.

I file applicativi vengono gestiti con proprietà `root:davis` e permessi restrittivi.

La configurazione effettiva è leggibile dal gruppo `davis`, ma non è resa accessibile agli altri utenti del sistema.

Le modifiche alla configurazione devono essere eseguite con privilegi root.

La configurazione effettiva mantiene proprietà e permessi dedicati, in modo da consentire al servizio di leggere i parametri senza rendere pubbliche eventuali credenziali.

### 6.3 Accesso SSH

L'installer configura il servizio SSH per consentire l'accesso remoto con l'utente root e autenticazione tramite password.

La configurazione dedicata prevede:

- `PermitRootLogin yes`
- `PasswordAuthentication yes`
- `KbdInteractiveAuthentication no`
- `PermitEmptyPasswords no`

Le chiavi host SSH mancanti vengono generate automaticamente durante l'installazione.

Il servizio SSH viene abilitato e avviato.

La configurazione non impone restrizioni a specifici indirizzi IP o subnet: il controllo degli accessi di rete è demandato all'infrastruttura e alle regole firewall predisposte dall'amministratore.

Per l'installazione completa tramite Proxmox, la password root viene impostata dall'installer prima della configurazione finale del container.

Per l'installazione manuale, l'amministratore deve assicurarsi che la password root sia già configurata.

### 6.4 Console Proxmox e banner informativo

Per i container LXC installati tramite Proxmox, viene configurato l'accesso automatico dell'utente root alla console del container.

L'accesso automatico riguarda la console Proxmox e non sostituisce né modifica il metodo di autenticazione SSH.

All'apertura di una shell interattiva viene mostrato un banner informativo contenente:

- Nome del progetto.
- Autore e riferimento al repository GitHub.
- Versione di Debian.
- Hostname del container.
- Indirizzo IPv4 dell'interfaccia di rete `eth0`, se disponibile.
- Versione installata del Davis Weather Collector.

Il banner non modifica la configurazione della shell e non sostituisce il normale prompt.

## 7. Configurazione

Dopo l'installazione, modificare il file:

```bash
nano /opt/davis-weather-collector/app/config/config.yaml
```

La configurazione deve essere completata prima di eseguire acquisizioni reali o avviare il servizio.

### 7.1 WeatherLink IP

Esempio:

```yaml
weatherlink:
  host: "INDIRIZZO_IP_DEL_DATALOGGER"
  port: 22222
  timeout: 3.0
```

L'indirizzo IP e la porta sono configurabili e non sono codificati nel programma.

La porta TCP predefinita del datalogger WeatherLink IP è `22222`.

L'indirizzo deve corrispondere a quello effettivamente assegnato al datalogger nell'ambiente di destinazione.

### 7.2 Risoluzione pluviometrica

```yaml
sensors:
  rain_resolution_mm: 0.2
```

La risoluzione pluviometrica supportata è:

- `0.2` mm per scatto.
- `0.254` mm per scatto.

La risoluzione deve corrispondere alla configurazione effettiva della stazione.

### 7.3 MQTT

MQTT è disabilitato per impostazione predefinita.

Per abilitarlo:

```yaml
mqtt:
  enabled: true
  host: "INDIRIZZO_DEL_BROKER"
  port: 1883
  username: "UTENTE_MQTT"
  password: "PASSWORD_MQTT"
  client_id: "davis-weather-collector"
  topic_prefix: "davis_vantage_vue"
  discovery_prefix: "homeassistant"
  qos: 0
  retain: true
  keepalive: 30
  connect_timeout: 10
```

Le credenziali sono facoltative se il broker non richiede autenticazione.

Le credenziali MQTT devono essere conservate esclusivamente nella configurazione locale e non devono essere pubblicate su GitHub.

### 7.4 Intervallo di acquisizione

```yaml
collector:
  interval_seconds: 60
```

Il valore indica il tempo di attesa tra la conclusione di un ciclo di acquisizione e l'inizio del successivo.

L'intervallo minimo consentito è di 5 secondi.

## 8. Prima verifica dopo l'installazione

L'installazione non abilita e non avvia automaticamente il servizio `davis-weather-collector`.

Al termine della procedura:

- Il container LXC è avviato.
- Il container è configurato per l'avvio automatico con Proxmox.
- L'applicazione è installata.
- L'utente di sistema `davis` è stato creato.
- Il servizio systemd è installato ma disabilitato.
- Il servizio SSH è abilitato.
- L'accesso SSH root tramite password è configurato.
- Le chiavi host SSH sono state generate, se mancanti.
- L'accesso automatico root alla console Proxmox è configurato.
- Il banner informativo è installato.
- L'updater è installato separatamente.
- Nessuna acquisizione dal WeatherLink viene eseguita automaticamente.
- I test e i relativi campioni non sono presenti nell'installazione.

Prima di procedere è necessario:

1. Verificare la configurazione locale.
2. Impostare l'indirizzo IP effettivo del WeatherLink IP.
3. Verificare la risoluzione pluviometrica.
4. Configurare MQTT, se necessario.
5. Effettuare le verifiche preliminari.

### 8.1 Test offline

La modalità fixture utilizza campioni locali e non effettua connessioni al WeatherLink IP.

Questa modalità è disponibile nel repository sorgente e nell'ambiente di sviluppo. Non è inclusa nell'installazione del container.

Consente di verificare la decodifica e la conversione delle misurazioni senza interrogare la stazione.

### 8.2 Suite automatica

La suite automatica è inclusa nel repository GitHub e viene utilizzata durante lo sviluppo e la verifica del progetto.

I test e i relativi campioni non vengono copiati nel container durante l'installazione e non sono necessari per il funzionamento del collector.

Per eseguire la suite completa occorre utilizzare una copia del repository nell'ambiente di sviluppo, dopo aver installato le dipendenze Python.

## 9. Acquisizione reale

La modalità live effettua una connessione TCP al WeatherLink IP e acquisisce un pacchetto reale.

L'acquisizione deve essere eseguita consapevolmente e soltanto dopo aver verificato la configurazione.

Per eseguire un'acquisizione singola:

```bash
cd /opt/davis-weather-collector
.venv/bin/python -m app.collector.main --mode live
```

Questa operazione non equivale all'avvio del servizio periodico.

Prima del primo test reale è opportuno:

- Verificare la raggiungibilità del datalogger.
- Controllare l'indirizzo IP e la porta.
- Verificare che il normale upload Davis Cloud continui a funzionare.
- Valutare inizialmente la disabilitazione di MQTT, se si desidera isolare il test di acquisizione.

Non avviare il servizio continuativo prima di aver verificato il risultato dell'acquisizione singola.

## 10. Servizio systemd

Il servizio previsto è:

```text
davis-weather-collector.service
```

Il servizio supporta:

- Esecuzione continuativa del collector.
- Acquisizioni periodiche.
- Connessioni TCP brevi al WeatherLink IP.
- Verifica dei pacchetti ricevuti.
- Pubblicazione MQTT, se abilitata.
- Riutilizzo della connessione MQTT tra i cicli di acquisizione.
- Gestione degli errori di acquisizione senza interrompere definitivamente il servizio.
- Riconnessione MQTT in caso di errore.
- Arresto controllato tramite SIGINT e SIGTERM.
- Registrazione degli eventi nel journal systemd.

Il servizio viene eseguito con l'utente di sistema dedicato `davis`.

### 10.1 Avvio manuale

Soltanto dopo aver completato le verifiche precedenti, è possibile avviare il servizio:

```bash
systemctl start davis-weather-collector.service
```

Per abilitarne anche l'avvio automatico al riavvio del container:

```bash
systemctl enable davis-weather-collector.service
```

In alternativa, per abilitare e avviare contemporaneamente:

```bash
systemctl enable --now davis-weather-collector.service
```

### 10.2 Controllo dello stato

```bash
systemctl status davis-weather-collector.service
```

### 10.3 Arresto

```bash
systemctl stop davis-weather-collector.service
```

### 10.4 Disabilitazione dell'avvio automatico

```bash
systemctl disable davis-weather-collector.service
```

Per arrestare e disabilitare contemporaneamente:

```bash
systemctl disable --now davis-weather-collector.service
```

### 10.5 Consultazione dei log

Per visualizzare i log:

```bash
journalctl -u davis-weather-collector.service
```

Per visualizzare gli ultimi 100 messaggi:

```bash
journalctl -u davis-weather-collector.service -n 100 --no-pager
```

Per seguire i log in tempo reale:

```bash
journalctl -u davis-weather-collector.service -f
```

## 11. MQTT e Home Assistant

Quando MQTT è abilitato, il collector pubblica le misurazioni su un broker configurato dall'utente.

Il sistema supporta Home Assistant MQTT Discovery.

Le entità vengono create automaticamente da Home Assistant utilizzando le informazioni pubblicate dal collector.

La pubblicazione comprende:

- Valori delle misurazioni.
- Unità di misura.
- Identificativi univoci.
- Informazioni del dispositivo.
- Stato di disponibilità.

I topic predefiniti sono:

```text
davis_vantage_vue/state
davis_vantage_vue/availability
homeassistant/sensor/davis_vantage_vue/<sensore>/config
```

I valori non disponibili vengono pubblicati come `null`, evitando di interpretarli come misurazioni valide.

MQTT è facoltativo e il collector può funzionare anche senza un broker.

## 12. Aggiornamenti

Il progetto utilizza GitHub Releases come fonte ufficiale per gli aggiornamenti:

https://github.com/tb3o3/davis-weather-collector/releases

La gestione degli aggiornamenti applicativi è affidata allo script `update.sh`, installato automaticamente da `install-container.sh` nel container Debian 13.

L'updater viene installato separatamente dall'applicazione nel percorso:

```text
/usr/local/sbin/davis-weather-collector
```

Tutte le operazioni di aggiornamento e ripristino devono essere eseguite come `root` all'interno del container.

### 12.1 Controllo dello stato

Per verificare la versione installata e lo stato del servizio:

```bash
davis-weather-collector status
```

Per verificare la disponibilità di una nuova release GitHub senza modificare il sistema:

```bash
davis-weather-collector update --check
```

Gli aggiornamenti vengono ricercati esclusivamente tra le release pubblicate su GitHub e non direttamente sul branch `main`.

### 12.2 Creazione di un backup

Per creare manualmente un backup:

```bash
davis-weather-collector backup --create
```

I backup vengono salvati in:

```text
/var/backups/davis-weather-collector/
```

Ogni archivio comprende:

- Sorgenti applicativi.
- Configurazione locale.
- Dati locali.
- Versione installata.
- Unità systemd.
- Metadati del backup.

Per ogni archivio viene inoltre generato un file contenente il checksum SHA-256.

Il sistema conserva gli ultimi cinque backup. La rotazione elimina gli archivi più vecchi soltanto dopo il completamento corretto dell'operazione.

### 12.3 Aggiornamento applicativo

Per avviare la procedura di aggiornamento:

```bash
davis-weather-collector update
```

L'aggiornamento richiede una conferma esplicita prima di procedere.

La procedura:

1. Individua l'ultima release GitHub disponibile.
2. Crea un backup preventivo dell'installazione.
3. Scarica e verifica l'archivio della release.
4. Prepara la nuova applicazione in una directory temporanea.
5. Ricrea l'ambiente virtuale Python.
6. Installa le dipendenze definite in `requirements.lock`.
7. Verifica le dipendenze, la compilazione e gli import dell'applicazione.
8. Verifica l'unità systemd.
9. Attiva la nuova versione soltanto dopo il superamento dei controlli.

La configurazione locale e i dati vengono preservati e non sono sovrascritti dai sorgenti della nuova release.

Se il servizio era attivo prima dell'aggiornamento, viene riavviato dopo l'attivazione della nuova versione. Se era fermo, rimane fermo.

Lo stato di abilitazione all'avvio automatico del servizio non viene modificato.

In caso di errore durante l'attivazione, il sistema tenta automaticamente di ripristinare la versione precedente.

### 12.4 Rollback manuale

Per ripristinare l'ultimo backup disponibile:

```bash
davis-weather-collector rollback --latest
```

È possibile indicare anche il nome di un archivio specifico:

```bash
davis-weather-collector rollback NOME_BACKUP.tar.gz
```

Prima del ripristino viene creato un ulteriore backup di sicurezza della versione attualmente installata.

Durante il rollback vengono ricreati l'ambiente virtuale e le dipendenze Python e vengono verificate l'applicazione e l'unità systemd.

### 12.5 Aggiornamenti del sistema operativo

Gli aggiornamenti dei pacchetti Debian sono gestiti separatamente dall'aggiornamento applicativo.

Durante l'installazione iniziale, `install-container.sh` aggiorna i pacchetti Debian tramite `apt-get full-upgrade` e verifica lo stato del database dei pacchetti con `dpkg --audit`.

Il comando `davis-weather-collector` gestisce esclusivamente il software Davis Weather Collector e non aggiorna il sistema operativo né modifica la configurazione del nodo Proxmox.

L'updater non avvia il collector quando il servizio era precedentemente fermo.

## 13. Sicurezza e dati

- Il repository non deve contenere configurazioni personali.
- `app/config/config.yaml` è escluso da Git.
- Le credenziali MQTT non devono essere pubblicate.
- Il collector non deve modificare la configurazione del datalogger.
- Le credenziali di accesso non devono essere inserite nel codice sorgente.
- Il servizio viene eseguito con un utente di sistema dedicato.
- Il container LXC viene creato in modalità non privilegiata.
- L'installazione non avvia il collector senza una verifica preventiva della configurazione.
- L'acquisizione locale utilizza connessioni TCP brevi e non richiede modifiche alla configurazione del WeatherLink IP.
- L'accesso SSH root tramite password è abilitato dal progetto.
- La password root deve essere impostata durante l'installazione Proxmox oppure configurata dall'amministratore nell'installazione manuale.
- Le chiavi host SSH vengono generate automaticamente quando mancanti.
- Il controllo degli accessi alla rete e l'eventuale limitazione delle connessioni SSH sono demandati all'amministratore e all'infrastruttura di rete.
- La console Proxmox del container consente l'accesso automatico come root: l'accesso alla gestione del nodo Proxmox deve quindi essere adeguatamente protetto.

La prima acquisizione reale e il successivo esercizio continuativo devono essere verificati nell'ambiente di destinazione.

## 14. Struttura del progetto

La struttura seguente rappresenta il repository sorgente completo. La directory `tests/` e i relativi campioni sono mantenuti nel repository GitHub, ma non vengono trasferiti nell'installazione su Debian 13.

```text
davis-weather-collector/
├── app/
│   ├── collector/
│   │   ├── connection.py
│   │   ├── crc.py
│   │   ├── loop2.py
│   │   ├── main.py
│   │   ├── sensors.py
│   │   └── service.py
│   ├── config/
│   │   ├── config.yaml.example
│   │   └── loader.py
│   └── mqtt/
│       └── publisher.py
├── deploy/
│   └── davis-weather-collector.service
├── docs/
│   └── protocol-loop2.md
├── tests/
│   ├── fixtures/
│   │   └── loop2_samples.json
│   ├── test_capture.py
│   ├── test_config.py
│   ├── test_connection.py
│   ├── test_crc.py
│   ├── test_loop2.py
│   ├── test_main.py
│   ├── test_mqtt.py
│   ├── test_mqtt_integration.py
│   ├── test_sensors.py
│   └── test_service.py
├── .gitignore
├── CHANGELOG.md
├── install.sh
├── install-container.sh
├── update.sh
├── LICENSE
├── README.md
├── requirements.txt
├── requirements.lock
└── VERSION
```

La configurazione effettiva `app/config/config.yaml` non viene inclusa nel repository.

Lo script `update.sh` viene installato separatamente e non viene copiato nella directory applicativa.

## 15. Stato del progetto

**Versione 0.2.0 – Preparazione della release**

La versione 0.2.0 comprende le funzionalità applicative già presenti nella 0.1.0 e gli aggiornamenti alla procedura di installazione e gestione del container.

Sono implementati:

- Acquisizione TCP del pacchetto LOOP2.
- Verifica CRC.
- Decodifica dei dati meteorologici.
- Conversione delle misurazioni in unità metriche.
- Configurazione YAML centralizzata.
- Pubblicazione MQTT.
- Home Assistant MQTT Discovery.
- Servizio continuativo systemd.
- Gestione degli errori e delle riconnessioni MQTT.
- Test automatici nell'ambiente di sviluppo.
- Installazione automatizzata su Proxmox VE tramite container LXC Debian 13 non privilegiato.
- Installazione applicativa su Debian 13.
- Selezione dinamica dello storage per il disco del container.
- Scelta della dimensione del disco durante l'installazione.
- Aggiornamento dei pacchetti Debian e verifica del database dei pacchetti durante l'installazione applicativa.
- Script di aggiornamento applicativo basato sulle release GitHub.
- Backup preventivo e rotazione degli archivi.
- Ripristino manuale di una versione precedente.
- Meccanismo di rollback automatico in caso di errore durante l'attivazione.
- Configurazione dell'accesso SSH root tramite password.
- Generazione automatica delle chiavi host SSH mancanti.
- Abilitazione del servizio SSH.
- Configurazione dell'autologin root nella console del container LXC.
- Installazione del banner informativo all'accesso.

La suite automatica è stata verificata durante lo sviluppo.

Lo script di aggiornamento è stato sottoposto a verifiche in ambiente temporaneo, compresi:

- Creazione dei backup.
- Verifica dei checksum.
- Rotazione degli archivi.
- Preparazione della nuova versione.
- Verifica delle dipendenze.
- Ripristino completo di una versione precedente.
- Conservazione della configurazione e dei dati locali.
- Verifica del comportamento del servizio quando precedentemente fermo.

La procedura aggiornata di creazione del container e installazione applicativa è stata verificata su un container LXC di prova in ambiente Proxmox.

Durante la verifica sono stati controllati:

- Creazione del container Debian 13 non privilegiato.
- Installazione applicativa.
- Presenza e permessi della configurazione.
- Disponibilità dell'ambiente virtuale e delle dipendenze Python per l'utente `davis`.
- Configurazione SSH per l'accesso root tramite password.
- Generazione delle chiavi host SSH.
- Abilitazione e funzionamento del servizio SSH.
- Accesso automatico root alla console Proxmox.
- Visualizzazione del banner informativo.

L'aggiornamento completo dalla versione 0.1.0 alla versione 0.2.0 nel container LXC di esercizio deve ancora essere verificato.

La prima acquisizione reale e il successivo esercizio continuativo nell'ambiente di destinazione sono ancora da validare.

L'interfaccia web di gestione e le funzionalità avanzate di amministrazione non fanno parte della versione 0.2.0.

## 16. Licenza

Questo progetto è distribuito secondo i termini della **GNU General Public License versione 3.0 (GPL-3.0-only)**.

**Copyright © 2026 Davide Spaccatrosi.**

È consentito utilizzare, studiare, modificare e ridistribuire il software nel rispetto delle condizioni della licenza GPL-3.0-only.

Il testo integrale della licenza è disponibile nel file `LICENSE` incluso nel repository.

Consultare il file `LICENSE` per conoscere tutti i diritti e gli obblighi applicabili.
