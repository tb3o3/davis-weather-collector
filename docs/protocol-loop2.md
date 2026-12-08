# Davis LOOP2 Protocol Specification

**Versione documento:** 0.3.1

| Parametro | Valore |
|---|---|
| Stazione di riferimento | Davis Vantage Vue |
| Datalogger | WeatherLink IP |
| Firmware console | 2.14 |
| Protocollo | LOOP2 |
| Comando di acquisizione | `LPS 2 1` |
| Porta TCP | `22222` |

## 1. Scopo

Questo documento descrive il formato binario del protocollo LOOP2 utilizzato dalla Davis Vantage Vue con datalogger WeatherLink IP.

Obiettivi:

- acquisire i dati meteorologici direttamente in LAN;
- verificare l’integrità dei pacchetti;
- decodificare i campi secondo la documentazione Davis;
- convertire successivamente i valori nelle unità desiderate;
- rendere disponibili i dati a Home Assistant.

Il collector non deve modificare la configurazione della console né interrompere il normale invio dei dati al cloud Davis.

## 2. Riferimento tecnico

**Documento di riferimento:**

Davis Instruments
*Vantage Pro, Vantage Pro2 and Vantage Vue*
*Serial Communication Reference Manual*
Revision 2.6.1 - 29 marzo 2013.

**Sezioni di riferimento:**

- X.2 - LOOP2 Packet Format;
- XII - CRC Calculation.

Il protocollo LOOP2 è supportato dalla Vantage Vue.

La documentazione Davis costituisce il riferimento per formato, offset e unità dei campi.

La verifica sperimentale sulla nostra stazione è indicata separatamente e non viene dedotta dalla sola conformità documentale.

## 3. Comando di acquisizione

**Comando:**

```text
LPS 2 1\n
```

Il parametro `2` seleziona LOOP2.
Il parametro `1` richiede un solo pacchetto.

La risposta verificata sulla nostra installazione è composta da:

- 1 byte ACK: `0x06`;
- 99 byte di dati LOOP2.

**Lunghezza totale: 100 byte.**

Il byte ACK non appartiene al pacchetto LOOP2 e deve essere escluso dalla decodifica dei campi e dal calcolo CRC.

## 4. Struttura del pacchetto

Gli offset Davis iniziano dal primo byte del pacchetto LOOP2, cioè dalla lettera `L` di `LOO`.

| Offset | Dimensione | Contenuto |
|---|---:|---|
| 0-94 | 95 byte | Dati meteorologici e informazioni |
| 95 | 1 byte | LF = `0x0A` |
| 96 | 1 byte | CR = `0x0D` |
| 97-98 | 2 byte | CRC |
| **Totale** | **99 byte** | **Lunghezza totale** |

Il payload meteorologico e informativo occupa 95 byte.

Il pacchetto LOOP2 completo occupa 99 byte.

La risposta TCP completa, comprensiva di ACK, occupa 100 byte.

## 5. Convenzioni binarie

I valori multibyte sono generalmente trasmessi con il byte meno significativo per primo (*little-endian*).

I valori negativi utilizzano la rappresentazione in complemento a due quando previsto dal campo.

I valori CRC sono trasmessi con il byte più significativo per primo.

Le regole specifiche dei singoli campi prevalgono sulle convenzioni generali.

Gli offset riportati nelle tabelle sono relativi al primo byte LOOP2 e non includono l’ACK.

## 6. Tabella dei campi LOOP2

| Offset | Campo | Dimensione | Formato / unità |
|---|---|---:|---|
| 0-2 | Identificatore LOO | 3 | ASCII |
| 3 | Bar Trend | 1 | Signed byte |
| 4 | Packet Type | 1 | 1 = LOOP2 |
| 5-6 | Unused | 2 | Riservato |
| 7-8 | Barometer | 2 | 0,001 inHg |
| 9-10 | Inside Temperature | 2 | 0,1 °F |
| 11 | Inside Humidity | 1 | % |
| 12-13 | Outside Temperature | 2 | 0,1 °F |
| 14 | Wind Speed | 1 | mph |
| 15 | Unused | 1 | Riservato |
| 16-17 | Wind Direction | 2 | Gradi |
| 18-19 | 10-Min Avg Wind Speed | 2 | 0,1 mph |
| 20-21 | 2-Min Avg Wind Speed | 2 | 0,1 mph |
| 22-23 | 10-Min Wind Gust | 2 | 0,1 mph |
| 24-25 | 10-Min Wind Gust Direction | 2 | Gradi |
| 26-27 | Unused | 2 | Riservato |
| 28-29 | Unused | 2 | Riservato |
| 30-31 | Dew Point | 2 | Signed °F interi |
| 32 | Unused | 1 | Riservato |
| 33 | Outside Humidity | 1 | % |
| 34 | Unused | 1 | Riservato |
| 35-36 | Heat Index | 2 | Signed °F interi |
| 37-38 | Wind Chill | 2 | Signed °F interi |
| 39-40 | THSW Index | 2 | Signed °F interi |
| 41-42 | Rain Rate | 2 | Rain clicks/ora |
| 43 | UV | 1 | UV Index |
| 44-45 | Solar Radiation | 2 | W/m² |
| 46-47 | Storm Rain | 2 | Rain clicks |
| 48-49 | Start Date of Current Storm | 2 | Bitfield |
| 50-51 | Daily Rain | 2 | Rain clicks |
| 52-53 | Last 15-min Rain | 2 | Rain clicks |
| 54-55 | Last Hour Rain | 2 | Rain clicks |
| 56-57 | Daily ET | 2 | 0,001 pollici |
| 58-59 | Last 24-Hour Rain | 2 | Rain clicks |
| 60 | Barometric Reduction Method | 1 | Enumerazione |
| 61-62 | User-entered Barometric Offset | 2 | 0,001 inHg |
| 63-64 | Barometric Calibration Number | 2 | 0,001 inHg |
| 65-66 | Barometric Sensor Raw Reading | 2 | 0,001 inHg |
| 67-68 | Absolute Barometric Pressure | 2 | 0,001 inHg |
| 69-70 | Altimeter Setting | 2 | 0,001 inHg |
| 71 | Unused | 1 | Riservato |
| 72 | Undefined | 1 | Non interpretare |
| 73 | Next 10-min Wind Speed Graph Pointer | 1 | Indice |
| 74 | Next 15-min Wind Speed Graph Pointer | 1 | Indice |
| 75 | Next Hourly Wind Speed Graph Pointer | 1 | Indice |
| 76 | Next Daily Wind Speed Graph Pointer | 1 | Indice |
| 77 | Next Minute Rain Graph Pointer | 1 | Indice |
| 78 | Next Rain Storm Graph Pointer | 1 | Indice |
| 79 | Index to Minute within Hour | 1 | 0-59 |
| 80 | Next Monthly Rain | 1 | Indice |
| 81 | Next Yearly Rain | 1 | Indice |
| 82 | Next Seasonal Rain | 1 | Indice |
| 83-84 | Unused | 2 | Riservato |
| 85-86 | Unused | 2 | Riservato |
| 87-88 | Unused | 2 | Riservato |
| 89-90 | Unused | 2 | Riservato |
| 91-92 | Unused | 2 | Riservato |
| 93-94 | Unused | 2 | Riservato |
| 95 | LF | 1 | `0x0A` |
| 96 | CR | 1 | `0x0D` |
| 97-98 | CRC | 2 | CRC-16 |

I valori dei campi riservati non devono essere interpretati come misure meteorologiche.

## 7. Valori speciali e dati non disponibili

La documentazione Davis prevede valori speciali per indicare l’assenza di dati o valori non disponibili.

La rappresentazione dipende dal singolo campo.

Esempi:

- `0x7FFF`: valore riservato o non disponibile in alcuni campi;
- `0xFF`: valore riservato in alcuni campi a un byte;
- `255`: valore speciale per alcuni campi termici.

Non bisogna applicare una singola regola a tutti i campi.

Il decoder dovrà distinguere:

- valore numerico valido;
- valore non disponibile;
- campo riservato;
- campo non ancora interpretato.

Un valore speciale deve essere riconosciuto prima dell’applicazione di qualsiasi conversione fisica.

### 7.1 Direzione del vento

Il campo Wind Direction occupa gli offset 16-17.

Il valore è espresso in gradi:

- 1-360: direzione;
- 0: nessun dato sulla direzione.

La velocità del vento è un campo distinto.

La documentazione Davis specifica che la velocità può essere forzata a zero quando la console perde la sincronizzazione radio o per altre condizioni che rendono indisponibile la misura.

Una velocità pari a zero non deve quindi essere considerata, da sola, prova sufficiente di calma effettiva.

Il collector conserva il dato grezzo della direzione e applica separatamente le regole di validità della misura.

La rappresentazione `None` utilizzata dal livello di conversione è una scelta applicativa prudenziale, non il valore binario originale del protocollo.

### 7.2 Campi termici

I campi termici non hanno tutti la stessa risoluzione.

**Temperature interna ed esterna:**

- signed 16 bit;
- decimi di grado Fahrenheit.

**Dew Point, Heat Index, Wind Chill e THSW:**

- signed 16 bit;
- gradi Fahrenheit interi.

Il valore speciale di assenza dati deve essere interpretato in funzione del campo e della documentazione Davis.

Per Dew Point, Heat Index, Wind Chill e THSW, il valore `255` indica dati non disponibili secondo il manuale.

**Gestione dei valori mancanti:** il collector adotta la logica del driver WeeWX: THSW viene considerato non disponibile quando il byte meno significativo del valore grezzo è `0xFF`. Questa condizione intercetta anche il valore `0x7FFF` osservato nel campione LOOP2.

## 8. Conversioni delle unità

Le conversioni sono implementate separatamente dal decoder binario.

### 8.1 Temperatura

Per valori espressi in Fahrenheit:

\[
Celsius = (Fahrenheit - 32) \times 5 / 9
\]

Per temperature espresse in decimi di Fahrenheit:

\[
Fahrenheit = valore\_raw / 10
\]

### 8.2 Velocità del vento

Per la velocità espressa in mph:

\[
km/h = mph \times 1.609344
\]

Per le velocità medie e la raffica espresse in decimi di mph:

\[
mph = valore\_raw / 10
\]

L’unità e la risoluzione della raffica sono documentate dal manuale Davis. La verifica sperimentale sulla nostra stazione resta da effettuare.

### 8.3 Pressione

Il barometro LOOP2 è espresso in millesimi di inHg:

\[
inHg = valore\_raw / 1000
\]

Conversione in hPa:

\[
hPa = inHg \times 33.8638866667
\]

### 8.4 Pioggia

I valori sono espressi in rain clicks.

La documentazione Davis indica una risoluzione del click pari a:

- 0,2 mm;
- oppure 0,01 pollici.

La conversione fisica dipende dalla configurazione del pluviometro e dal tipo di collettore.

La conversione della pioggia sarà utilizzata in base alla risoluzione configurata, dopo aver verificato il pluviometro impostato sulla console.

La risoluzione attualmente presente nella configurazione del progetto è provvisoria e non costituisce ancora una conferma sperimentale della calibrazione fisica della nostra stazione.

### 8.5 Evapotraspirazione

Il campo Daily ET è espresso in millesimi di pollice (0,001 in), secondo la documentazione Davis.

**Conversione in pollici:**

\[
pollici = valore\_raw / 1000
\]

**Conversione in millimetri:**

\[
mm = (valore\_raw / 1000) \times 25.4
\]

Nel collector il valore viene esposto attraverso:

- `daily_et_raw`: valore originale ricevuto dal datalogger;
- `daily_et_mm`: valore convertito in millimetri.

La conversione software accetta valori interi non negativi.
I valori non validi restituiscono `None`.

**Test di riferimento:**

- valore grezzo: `100`;
- risultato: `2,54 mm`.

Non essendo documentato in questa sezione un valore sentinella specifico per Daily ET, non vengono applicate esclusioni aggiuntive.

La conversione è verificata dai test automatici.
La validazione sperimentale del campo sulla stazione resta da effettuare.

## 9. Pressione barometrica

I campi relativi alla pressione non sono intercambiabili.

| Campo | Offset | Significato |
|---|---:|---|
| Barometer | 7 | Barometro corrente |
| User-entered offset | 61 | Offset configurato dall’utente |
| Calibration number | 63 | Numero di calibrazione |
| Raw sensor reading | 65 | Lettura grezza del sensore |
| Absolute pressure | 67 | Pressione assoluta |
| Altimeter setting | 69 | Altimeter setting |

Il collector conserverà i valori grezzi e distinguerà i diversi tipi di pressione.

Il valore all’offset 7 è stato confrontato con la console e ha restituito un risultato coerente.

La misura destinata alla visualizzazione dovrà essere selezionata consapevolmente, non dedotta dalla posizione del campo.

### 9.1 Metodo di riduzione barometrica

Il campo all’offset 60 indica il metodo di riduzione:

- 0: user offset;
- 1: altimeter setting;
- 2: NOAA bar reduction.

L’interpretazione e la compatibilità con il modello di console devono essere considerate in relazione alla documentazione specifica Davis.

## 10. Validazione del pacchetto

La validazione controlla:

1. presenza dell’ACK `0x06`;
2. lunghezza totale di 100 byte;
3. identificatore `LOO`;
4. Packet Type uguale a 1;
5. terminatori LF e CR;
6. CRC valido sui 99 byte LOOP2.

Il CRC viene calcolato escludendo l’ACK.

L’implementazione è nel modulo:

`app/collector/crc.py`

Il controllo è stato verificato sul campione reale con residuo finale:

`0x0000`

È stato inoltre verificato il rilevamento di una modifica artificiale di un byte.

## 11. Campione reale acquisito

**Stazione:**

- Davis Vantage Vue;
- WeatherLink IP;
- firmware 2.14;
- protocollo LOOP2.

**Comando:**

`LPS 2 1`

**Lunghezza risposta:**

100 byte.

Il campione completo è conservato in:

`tests/fixtures/loop2_samples.json`

Il campione ha superato:

- controllo ACK;
- controllo lunghezza;
- controllo identificatore;
- controllo terminatori;
- controllo CRC;
- decodifica dei campi implementati.

La fixture rappresenta un campione reale di riferimento per i test automatici.

## 12. Confronto con la console

Osservazioni manuali effettuate durante la prima acquisizione:

| Misura | Console |
|---|---:|
| Temperatura esterna | 11,8 °C |
| Umidità esterna | 64% |
| Pressione | 1026,0 hPa |
| Temperatura interna | 21,6 °C |
| Umidità interna | 48% |
| Velocità vento | 0 |

La direzione del vento risultava variabile tra N, NE ed E.

Questi valori sono riferimenti di confronto, non una certificazione di tutti i campi LOOP2.

Le misure sono state osservate manualmente e non necessariamente nello stesso istante della lettura del pacchetto.

Le differenze minime tra console e conversioni possono dipendere da risoluzione, aggiornamento e arrotondamento.

## 13. Stato della validazione

La validazione viene suddivisa in due livelli.

### 13.1 Conformità documentale

Campi e formati descritti dal manuale Davis:

- struttura generale LOOP2;
- offset dei campi;
- dimensioni;
- formati numerici;
- unità documentate;
- struttura CRC.

La conformità documentale non equivale a verifica sperimentale sulla nostra installazione.

### 13.2 Verifica sperimentale

**Verificato**

- connessione TCP al WeatherLink IP;
- comando `LPS 2 1`;
- risposta ACK;
- lunghezza del pacchetto;
- identificatore LOOP;
- terminatori;
- CRC sul campione reale;
- rilevamento di un pacchetto alterato;
- decodifica dei campi implementati.

**Confrontato parzialmente con la console**

- barometro;
- temperatura esterna;
- umidità esterna;
- temperatura interna;
- umidità interna;
- velocità vento.

**Da verificare sperimentalmente**

- direzione vento;
- velocità media e raffica;
- conversioni dei campi termici;
- pioggia e rain rate;
- ET;
- radiazione solare;
- UV;
- campi grafici;
- valori speciali dei sensori non installati.

## 14. Regole per il decoder

Il decoder dovrà:

- accettare esclusivamente pacchetti LOOP2 completi;
- validare il pacchetto prima di interpretare i dati;
- usare offset e dimensioni espliciti;
- rispettare endianess e segno dei campi;
- riconoscere i valori speciali prima delle conversioni;
- mantenere separati valori grezzi e conversioni;
- restituire errori espliciti per pacchetti non validi;
- non inventare valori per campi non disponibili;
- non confondere assenza di dato e misura pari a zero.

Il decoder non dovrà effettuare connessioni di rete.

Riceverà un pacchetto binario già acquisito, comprensivo dell’ACK iniziale.

Il decoder verificherà autonomamente struttura, intestazione, terminatori e CRC prima di interpretare i campi.

## 15. Riferimenti

**Davis Instruments**

*Vantage Pro, Vantage Pro2 and Vantage Vue*
*Serial Communication Reference Manual*
Revision 2.6.1, 29 March 2013.

- Sezione X.2 - LOOP2 Packet Format.
- Sezione XII - CRC Calculation.

**Documento di riferimento:**

<https://www.davis.cz/download/VantageSerialProtocolDocs_v261.pdf>
