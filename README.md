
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

- Debian 13.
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
```

Le credenziali devono essere conservate esclusivamente nella configurazione locale.

## Installazione

L'installazione automatizzata per Debian 13 sarà gestita tramite `install.sh`.

La procedura definitiva sarà documentata quando saranno completati il sistema di aggiornamento e la gestione delle versioni.

## Servizio

Il servizio systemd previsto è:

`davis-weather-collector.service`

Il servizio supporta:

- Avvio automatico.
- Riavvio in caso di errore.
- Arresto controllato.
- Registrazione degli eventi nel journal systemd.

## Modalità di esecuzione

Il collector dispone di una modalità di test basata su fixture e di una modalità live.

La modalità fixture non effettua connessioni al datalogger.

Le acquisizioni live devono essere eseguite consapevolmente nell'ambiente di destinazione.

## Test

Eseguire i test dall'ambiente virtuale:

```bash
.venv/bin/python -m unittest discover -s tests -v
```

I test utilizzano campioni e simulazioni locali e non richiedono un collegamento reale al WeatherLink IP.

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

## Sicurezza e dati

- Il repository non deve contenere configurazioni personali.
- `app/config/config.yaml` è escluso da Git.
- Le credenziali MQTT non devono essere pubblicate.
- Il collector non deve modificare la configurazione del datalogger.
- Le chiavi e le credenziali di accesso non devono essere inserite nel codice sorgente.

## Stato del progetto

**Versione 0.1.0 – Sviluppo**

Il progetto è in fase di sviluppo e validazione.

La validazione completa delle misurazioni e dell'esecuzione continuativa nell'ambiente reale è ancora da effettuare.

## Licenza

Questo progetto è distribuito secondo i termini della **GNU General Public License versione 3.0 (GPL-3.0-only)**.

**Copyright © 2026 Davide Spaccatrosi.**

È consentito utilizzare, studiare, modificare e ridistribuire il software nel rispetto delle condizioni della licenza GPL-3.0-only.

Il testo integrale della licenza è disponibile nel file `LICENSE` incluso nel repository.

Consultare il file `LICENSE` per conoscere tutti i diritti e gli obblighi applicabili.
