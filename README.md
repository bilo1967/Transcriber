# Transcriber

GUI PHP/Bootstrap e worker Go per trascrizione, isolamento vocale e clonazione.
Il server web conserva utenti, coda e file; una workstation GPU esegue un task
alla volta tramite script locali. Tutta l'inferenza rimane sulla workstation.

## Struttura

| Percorso | Contenuto |
| --- | --- |
| `webroot/` | DocumentRoot del server web |
| `webroot/config/transcription-models.json` | Etichette ASR, famiglie, lingue, hint e controlli |
| `webroot/config/task-schemas.json` | Schema condiviso di opzioni e ruoli degli allegati |
| `webroot/lib/task_schema.php` | Validazione PHP dello schema |
| `webroot/lib/input_bundle.php` | Creazione degli ZIP di input |
| `webroot/data/` | `.env`, SQLite e file degli utenti, protetti da `.htaccess` |
| `worker/*.go` | Sorgenti Go del worker (Linux) |
| `worker/config.example.yaml` | Configurazione aggiornata dal file fornito |
| `worker/extra/nemo-diarize/` | CLI C++ autonoma: probabilità di diarizzazione per frame in JSON |
| `worker/scripts/` | Script Cohere e dispatcher separazione aggiornato |
| `worker/python_scripts/cohere_process.py` | Esecuzione Cohere ed esportazione dei risultati |
| `tests/` | Validazione condivisa, upload HTTP, script e interfaccia |
| `INSTALL.md` | Ordine di aggiornamento e percorsi da installare |

Il repository non include binari ASR, pesi, ambienti Conda e gli altri script già
installati sulla workstation. Il worker usa Go 1.24.2 e `gopkg.in/yaml.v3`.
La documentazione precedente descriveva un pacchetto con `worker/src` e
`worker/dist`: i sorgenti attuali sono direttamente in `worker/`.

## Trascrizione

La select unica raggruppa WhisperX, Whisper e CohereLabs. Il default resta
**WhisperX Large v3 Turbo**. Ogni voce del catalogo ha `enabled`: con `false`
resta visibile ma non selezionabile, ed è rifiutata dal PHP. Se il default è
disabilitato, la GUI sceglie il primo modello disponibile.

La lingua viene conservata al cambio del modello se compatibile; le varianti
English fissano l'inglese. Cohere ha il proprio elenco di 14 lingue e offre
**Verbatim** (default) e **Clean**. Le due modalità sono prompt del modello,
non garantiscono una trascrizione fonetica o la conservazione di ogni esitazione.

Il browser invia l'identificativo del catalogo e i codici lingua; il PHP ricava
il `task_type`, il modello e il nome della lingua attesi dagli esecutori.
`options` nel catalogo definisce etichette e controlli select, mentre la
validazione effettiva è nello schema condiviso dei task.

| Task | Script | Preparazione principale | Risultato |
| --- | --- | --- | --- |
| `transcription` | `whisper_process.sh` esistente | PCM16 WAV 16 kHz mono | ZIP |
| `transcriptionx` | `whisperx_process.sh` esistente | PCM16 WAV 16 kHz mono | ZIP |
| `cohere` | `cohere_process.sh` | PCM16 WAV 16 kHz mono | ZIP |
| `demucs` | `separation_process.sh` | Preparazione specifica nello script | ZIP |
| `demucs2` | `demucs_process.sh` esistente | PCM16 WAV 44,1 kHz stereo | ZIP |
| `denoise` | `deepfilter_process.sh` esistente | PCM16 WAV 44,1 kHz mono | Audio |
| `omnivoice` | `omnivoice_process.sh` esistente | PCM16 WAV 24 kHz mono | MP3 |

Il dispatcher `demucs` supporta HTDemucs, HTDemucs FT, MossFormer2, Hush e
VoxLock. Per VoxLock si può allegare un campione della voce, di almeno tre
secondi: il worker lo converte separatamente a 16 kHz mono e lo script lo passa
con `--sample`. Senza campione rimane il comportamento automatico del motore.

Cohere usa `cohere-asr.c`, normalmente `/opt/whisper-worker/bin/cohere_asr_cuda`,
e i modelli in `/opt/whisper-worker/models/cohere-transcribe-2.0{,-nano}`.
`COHERE_BINARY` e `COHERE_MODEL_ROOT` possono essere impostati localmente per
usare un altro binario o percorso. Non sono opzioni accettate dai task remoti.
Lo ZIP finale contiene `transcript.json`, `transcript.txt`, `transcript.srt`,
`transcript.vtt` e `words.csv`. Il JSON conserva le parole e i tempi originali;
i sottotitoli sono raggruppati dal nostro esportatore per pause, punteggiatura,
durata e lunghezza. Non vengono aggiunte etichette di parlante.

## Bundle di input

Il browser invia multipart con il file principale e gli allegati previsti dal
task. Analisi ed eventuale estrazione audio dal video rimangono nel browser.
Il PHP costruisce sempre uno ZIP con un manifest, usando il formato realmente
caricato e conservando il nome del media originale. Gli audio già compressi
sono archiviati senza ulteriore compressione. In SQLite resta un solo `filename`
e il dequeue restituisce un solo `file_url`: non servono migrazioni del DB.

```json
{
  "version": 1,
  "inputs": [
    {"role": "source", "path": "inputs/source.mp3", "original_name": "lezione.mp4"},
    {"role": "voice_reference", "path": "inputs/voice_reference.wav", "original_name": "voce.wav"}
  ]
}
```

Il manifest descrive soltanto i file, senza duplicare `task_options`.
Il worker accetta anche ZIP senza manifest se contengono un solo file, assunto
come `source`. Con più file il manifest è obbligatorio. Un ZIP riconosciuto ma
invalido produce errore; non viene reinterpretato come media singolo.

Prima di estrarre, il worker verifica versione, ruoli, file mancanti o non
referenziati, duplicati anche senza distinzione di maiuscole, percorsi relativi,
assenza di link e limiti di numero/dimensione. I limiti sono verificati anche
durante estrazione e download. Le directory di lavoro sono private e rimosse
alla fine del task. I vecchi input non ZIP sono accettati con
`bundles.allow_legacy: true`, utile per i task già accodati.

Dopo l'estrazione il worker applica i filtri al solo `source`, nello stesso ordine
del passato (filtri e poi `audio_prep`). Gli allegati hanno eventuali preparazioni
proprie nello schema, senza i filtri del principale.

## Opzioni e contratto degli script

Il YAML indica `option_schema_file`, da installare come copia esatta di
`webroot/config/task-schemas.json`. PHP e Go leggono lo stesso schema.
Ogni task elenca opzioni ammesse e ruoli di input; una regola può definire
`type`, `enum`, `default`, `required`, `min`, `max`, `max_length` e `pattern`.
Sono supportati `string`, `boolean`, `integer` e `number`, senza conversioni da
stringa a booleano/numero. Sono rifiutati valori null, opzioni sconosciute,
valori fuori limite e tentativi di fornire la sezione riservata `inputs`.

Per aggiungere un'opzione di questi tipi si aggiornano schema, eventuale
controllo GUI e script interessato, senza ricompilare Go. Per un nuovo motore
si aggiungono schema, catalogo, script e voce YAML. I percorsi di esecuzione e
le definizioni FFmpeg sono locali, mai scelti dal JSON remoto.

Ogni script continua a ricevere quattro argomenti:

1. Percorso del `source` già preparato dal worker.
2. Directory temporanea del task.
3. Percorso esatto del risultato da creare.
4. JSON delle opzioni validate, con `inputs` aggiunto dal worker.

Esempio della sezione aggiunta dal worker:

```json
{"inputs":{"source":{"path":"/tmp/.../prepared.wav","original_name":"lezione.mp4"},"voice_reference":{"path":"/tmp/.../prepared-voice_reference/prepared.wav","original_name":"voce.wav"}}}
```

La stessa mappa è salvata in `input-manifest.json` nella directory del task.
Gli script esistenti possono ignorare `inputs`. Gli script devono usare array
di argomenti/quoting corretto: validare i tipi non rende sicuro l'uso di `eval`.
Exit code zero e file di risultato regolare e non vuoto determinano il successo.
Gli output conservano il formato del task: il nuovo ZIP è il trasporto dell'input,
non un ulteriore involucro applicato ai risultati audio.

## Esecuzione e verifiche

Il timeout del task comprende download, estrazione, conversione e script.
Il timeout di download resta un limite aggiuntivo; l'invio del risultato ha
ancora il proprio timeout di 30 secondi e non ha retry persistenti.
Alla scadenza dello script vengono terminati anche i processi figli del suo gruppo.
I log conservati per gli errori sono limitati e catturati anche in modalità verbose.

La dashboard considera un task bloccato dopo `TASK_TIMEOUT` PHP (600 secondi
nella configurazione attuale): questo non interrompe il worker. Il suo timeout
YAML è 9600 secondi. Un retry manuale può quindi riaccodare un task ancora attivo.
La pulizia CLI è stata corretta per eliminare anche il file di input/bundle.

La CI verifica Go con race detector e vet, validazione PHP, upload multipart con
ZipArchive e SQLite, estrazione Go di uno ZIP creato dal PHP, controlli JavaScript
e confezionamento Cohere con un esecutore simulato. Produce un aggiornamento
Linux amd64 con binario, schema, configurazione e script. L'inferenza GPU reale
va verificata sulla workstation con i pesi e gli ambienti già installati.

