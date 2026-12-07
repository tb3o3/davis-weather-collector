# Davis Weather Collector

**Versione:** 0.1.0

**Autore:** Davide Spaccatrosi

**Copyright © 2026 Davide Spaccatrosi**

Davis Weather Collector è un servizio leggero per acquisire localmente i dati meteorologici di una stazione Davis Vantage Vue tramite datalogger WeatherLink IP.

I dati possono essere convertiti in unità metriche e pubblicati su MQTT, con supporto Home Assistant MQTT Discovery.

## Obiettivi

- Acquisire i dati direttamente dal WeatherLink IP tramite rete Ethernet.
- Decodificare i pacchetti Davis LOOP2.
- Verificare l'integrità dei pacchetti tramite CRC.
- Convertire le misurazioni in unità metriche.
- Pubblicare i dati su MQTT.
- Integrare automaticamente i sensori in Home Assistant.
- Mantenere invariato il normale funzionamento e l'upload verso il cloud Davis.

## Architettura

Il collector utilizza connessioni TCP brevi al datalogger:

1. Apertura della connessione.
2. Invio del comando di acquisizione LOOP2.
3. Ricezione del singolo pacchetto.
4. Verifica della lunghezza e del CRC.
5. Decodifica e conversione delle misurazioni.
6. Chiusura della connessione.
7. Pubblicazione MQTT, se abilitata.

Il servizio ripete il ciclo secondo l'intervallo configurato.

Non vengono modificati i parametri del datalogger e non viene sostituito il servizio cloud Davis.

## Requisiti

- Proxmox VE per l'installazione automatizzata tramite container LXC.
- Debian 13.
- Container LXC non privilegiato.
- Python 3 con supporto virtual environment.
- Accesso TCP al WeatherLink IP sulla porta configurata.
- Broker MQTT, facoltativo.
- systemd per l'esecuzione come servizio.

## Configurazione

La configurazione si trova in:

`app/config/config.yaml`

Creare il file partendo dall'esempio:

```bash
cp app/config/config.yaml.example app/config/config.yaml
```

Modificare i parametri secondo il proprio ambiente.

### WeatherLink IP

```yaml
weatherlink:
  host: "INDIRIZZO_IP_DEL_DATALOGGER"
  port: 22222
  timeout: 3.0
```

L'indirizzo IP e la porta sono configurabili e non sono codificati nel programma.

### Sensori

```yaml
sensors:
  rain_resolution_mm: 0.2
```

La risoluzione pluviometrica supportata è:

- `0.2` mm per scatto.
- `0.254` mm per scatto.

La risoluzione deve corrispondere alla configurazione effettiva della stazione.

### MQTT

MQTT è disabilitato per impostazione predefinita.

Per abilitarlo:

```yaml
mqtt:
  enabled: true
  host: "INDIRIZZO_DEL_BROKER"
  port: 1883
  username: null
  password: null
  client_id: "davis-weather-collector"
  topic_prefix: "davis_vantage_vue"
  discovery_prefix: "homeassistant"
  qos: 1
  retain: true
  keepalive: 30
  connect_timeout: 10
```

Le credenziali devono essere conservate esclusivamente nella configurazione locale.

### Collector

L'intervallo di acquisizione è configurabile:

```yaml
collector:
  interval_seconds: 60
```

Il valore indica il tempo di attesa tra la conclusione di un ciclo di acquisizione e l'inizio del successivo.

## Installazione

L'installazione automatizzata è suddivisa in due fasi.

### 1. Creazione del container LXC su Proxmox

Sul nodo Proxmox, eseguire lo script `install.sh` dalla directory del progetto:

```bash
bash install.sh
```

Lo script guida l'utente nella configurazione del container LXC e gestisce:

- Selezione dello storage per il disco del container.
- Selezione dello storage per il template Debian, se necessario.
- Selezione del bridge di rete.
- Scelta del CTID.
- Scelta del nome del container.
- Creazione di un container Debian 13 standard AMD64.
- Configurazione di CPU, memoria, swap e disco.
- Configurazione della rete tramite DHCP.
- Creazione di un container non privilegiato.
- Abilitazione dell'avvio automatico del container.
- Avvio del container.
- Download ed esecuzione dell'installazione applicativa.

I valori predefiniti sono:

| Risorsa | Valore |
|---|---:|
| Sistema operativo | Debian 13 |
| Architettura | AMD64 |
| CPU | 1 core |
| RAM | 512 MB |
| Swap | 512 MB |
| Disco | 4 GB |
| Rete | DHCP |
| Container | Non privilegiato |
| Avvio automatico LXC | Abilitato |

I parametri possono essere personalizzati durante la procedura.

Lo script individua gli storage compatibili e i bridge di rete disponibili, proponendo le opzioni utilizzabili.

### 2. Installazione dell'applicazione nel container

Lo script `install-container.sh`, eseguito automaticamente all'interno del container, si occupa di:

- Installare le dipendenze di sistema.
- Creare l'utente e il gruppo di servizio `davis`.
- Clonare il repository GitHub.
- Installare le dipendenze Python dalle versioni bloccate in `requirements.lock`.
- Creare l'ambiente virtuale Python.
- Installare l'applicazione in `/opt/davis-weather-collector`.
- Creare la configurazione iniziale, se non già presente.
- Installare il servizio systemd.
- Verificare le dipendenze e la configurazione del servizio.

La configurazione locale viene creata a partire da `app/config/config.yaml.example`, senza sovrascrivere un'eventuale configurazione esistente.

### Avvio del collector

Per sicurezza, l'installazione non abilita e non avvia automaticamente il servizio `davis-weather-collector`.

Al termine della procedura:

- Il container LXC è avviato.
- Il container è configurato per l'avvio automatico con Proxmox.
- L'applicazione è installata.
- Il servizio systemd è installato ma disabilitato.
- Nessuna acquisizione dal WeatherLink viene eseguita.

Prima di avviare il collector è necessario verificare e completare la configurazione locale, in particolare i parametri di connessione al WeatherLink IP e le eventuali impostazioni MQTT.

## Servizio

Il servizio systemd previsto è:

`davis-weather-collector.service`

Il servizio supporta:

- Esecuzione continuativa del collector.
- Acquisizioni periodiche.
- Connessioni TCP brevi al WeatherLink IP.
- Verifica dei pacchetti ricevuti.
- Pubblicazione MQTT, se abilitata.
- Riutilizzo della connessione MQTT tra i cicli di acquisizione.
- Gestione degli errori di acquisizione senza interrompere definitivamente il servizio.
- Arresto controllato tramite SIGINT e SIGTERM.
- Riavvio automatico in caso di errore, secondo la configurazione systemd.
- Registrazione degli eventi nel journal systemd.

Il servizio viene installato ma lasciato disabilitato e non avviato al termine dell'installazione automatizzata.

I log possono essere consultati tramite:

```bash
journalctl -u davis-weather-collector.service
```

Per seguire i log in tempo reale:

```bash
journalctl -u davis-weather-collector.service -f
```

## Modalità di esecuzione

Il collector dispone di due modalità operative:

- `fixture`: utilizza campioni locali per verificare la decodifica e la conversione dei dati.
- `live`: effettua una connessione TCP al WeatherLink IP e acquisisce un pacchetto reale.

La modalità fixture non effettua connessioni al datalogger.

Le acquisizioni live devono essere eseguite consapevolmente nell'ambiente di destinazione.

Per eseguire un test con i campioni locali:

```bash
.venv/bin/python -m app.collector.main --mode fixture
```

La modalità live richiede una configurazione valida e un collegamento di rete al datalogger.

## MQTT e Home Assistant

Quando MQTT è abilitato, il collector pubblica le misurazioni su un broker configurato dall'utente.

Il sistema supporta Home Assistant MQTT Discovery.

Le entità vengono create automaticamente da Home Assistant utilizzando le informazioni di discovery pubblicate dal collector.

La pubblicazione comprende:

- Valori delle misurazioni.
- Unità di misura.
- Identificativi univoci.
- Informazioni del dispositivo.
- Stato di disponibilità.

I valori non disponibili vengono pubblicati come `null`, evitando di interpretarli come misurazioni valide.

MQTT è facoltativo e il collector può funzionare anche senza un broker.

## Test

Eseguire i test dall'ambiente virtuale:

```bash
.venv/bin/python -m unittest discover -s tests -v
```

I test utilizzano campioni e simulazioni locali e non richiedono un collegamento reale al WeatherLink IP né un broker MQTT reale.

La suite verifica:

- Gestione della configurazione.
- Connessione TCP simulata.
- Ricezione dei pacchetti.
- Verifica CRC.
- Decodifica LOOP2.
- Conversione delle misurazioni.
- Pubblicazione MQTT simulata.
- Integrazione MQTT Discovery.
- Comportamento del servizio continuativo.
- Gestione degli errori.

## Aggiornamenti

Il progetto utilizza GitHub come fonte ufficiale del software.

Il comando di aggiornamento previsto sarà:

```bash
davis-weather-collector update
```

Gli aggiornamenti comprenderanno:

- Codice applicativo.
- Dipendenze Python.
- Verifiche automatiche.
- Backup preventivo.
- Ripristino della versione precedente in caso di errore.

Gli aggiornamenti dei pacchetti Debian saranno gestiti separatamente.

Il sistema di aggiornamento automatico e la relativa gestione delle versioni sono ancora da completare.

## Sicurezza e dati

- Il repository non deve contenere configurazioni personali.
- `app/config/config.yaml` è escluso da Git.
- Le credenziali MQTT non devono essere pubblicate.
- Il collector non deve modificare la configurazione del datalogger.
- Le chiavi e le credenziali di accesso non devono essere inserite nel codice sorgente.
- Il servizio viene eseguito con un utente di sistema dedicato.
- Il container LXC viene creato in modalità non privilegiata.
- L'installazione non avvia il collector senza una verifica preventiva della configurazione.

## Struttura del progetto

La struttura principale del repository è organizzata in questo modo:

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
│   └── test_*.py
├── CHANGELOG.md
├── LICENSE
├── README.md
├── VERSION
├── install.sh
├── install-container.sh
├── requirements.txt
└── requirements.lock
```

La configurazione effettiva `app/config/config.yaml` non viene inclusa nel repository.

## Stato del progetto

**Versione 0.1.0 – Sviluppo**

Il progetto è in fase di sviluppo e validazione.

Sono attualmente implementati:

- Acquisizione TCP del pacchetto LOOP2.
- Verifica CRC.
- Decodifica dei dati.
- Conversione delle misurazioni.
- Configurazione centralizzata.
- Pubblicazione MQTT.
- Home Assistant MQTT Discovery.
- Servizio continuativo systemd.
- Test automatici.
- Installazione automatizzata su Proxmox VE tramite LXC Debian 13.

La validazione completa delle misurazioni e dell'esecuzione continuativa nell'ambiente reale è ancora da effettuare.

Il sistema di aggiornamento automatico è pianificato ma non ancora implementato.

## Licenza

Questo progetto è distribuito secondo i termini della **GNU General Public License versione 3.0 (GPL-3.0-only)**.

**Copyright © 2026 Davide Spaccatrosi.**

È consentito utilizzare, studiare, modificare e ridistribuire il software nel rispetto delle condizioni della licenza GPL-3.0-only.

Il testo integrale della licenza è disponibile nel file `LICENSE` incluso nel repository.

Consultare il file `LICENSE` per conoscere tutti i diritti e gli obblighi applicabili.
