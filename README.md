# Transcriber

Applicazione web per accodare elaborazioni audio a una workstation Linux con GPU.
Questa documentazione descrive il codice del pacchetto ricevuto il 4 novembre
2026. La sezione finale propone l'evoluzione degli input: **il supporto ai bundle
non è ancora implementato**. La scheda Trascrizione è stata successivamente aggiornata come descritto sotto.

## Struttura

| Percorso | Contenuto |
| --- | --- |
| `webroot/` | Document root comune a GUI e backend PHP |
| `webroot/tpl/` | Template HTML; quello attivo è `index.tpl`, non `index.tpl_` |
| `webroot/js/app.js` | Dashboard, preparazione dell'upload e chiamate alle API |
| `webroot/js/ffmpeg-tools.js` | Analisi dei media e trasformazioni nel browser |
| `webroot/js/loadFFmpeg.js` | Loader e adattamenti dell'istanza FFmpeg wasm |
| `webroot/api/` | Upload, coda, download, risultati e amministrazione |
| `webroot/cli/` | Inizializzazione DB, utenti, migrazione storica e pulizia |
| `webroot/data/` | Configurazione privata, SQLite e file degli utenti |
| `worker/src/` | Sorgenti Go del worker |
| `worker/dist/` | Layout da installare in `/opt/whisper-worker` |
| `worker/LEGGIMI.txt` | Inventario della workstation, inclusi asset esclusi dal pacchetto |

Il pacchetto non è un'installazione autonoma: binari, pesi, ambienti Conda e parte
di FFmpeg wasm sono stati intenzionalmente esclusi. Alcuni file sono segnaposto
vuoti, compreso `webroot/data/datadb.db`.

## Catalogo dei modelli di trascrizione

La scheda Trascrizione usa una sola select, raggruppata per famiglia (WhisperX e
Whisper). Il default è **WhisperX Large v3 Turbo**; la checkbox separata è stata
rimossa. Lingue disponibili, rilevamento automatico e hint dipendono dal modello.
Le varianti English fissano la lingua all'inglese.

Il catalogo `webroot/config/transcription-models.json` definisce gli identificativi,
le etichette, le famiglie, i profili linguistici condivisi e i valori di esecuzione.
Ogni modello ha `enabled`: con `true` è selezionabile, con `false` resta visibile
ma disabilitato ed è rifiutato dal backend, anche con il vecchio formato di invio.
Se il default è disabilitato, viene selezionato il primo modello abilitato.
Le voci non ancora integrate possono contenere soltanto identificativo, etichetta,
famiglia, hint e `enabled: false`; non devono dichiarare capacità di esecuzione.
`options` è riservato alle future opzioni specifiche: attualmente è vuoto e non
viene interpretato. Il gruppo CohereLabs elenca `cohere-transcribe-2.0` e
`cohere-transcribe-2.0-nano`, entrambi disabilitati. Prima di abilitarli occorre
completare profili linguistici, esecutore e supporto alle opzioni nel worker.

Il PHP incorpora il catalogo nella dashboard e valida le nuove richieste tramite
`webroot/lib/transcription_models.php`. Il browser invia `transcription_model_id`
e la lingua; il server ricava `transcription`/`transcriptionx`, il nome del modello
e la lingua attesi dagli script. L'output resta ZIP. I vecchi invii con `model`
e `task_type` sono ancora accettati se corrispondono al catalogo; i task già
accodati non cambiano. I valori sconosciuti sono rifiutati prima di salvare il file.
Non occorre ricompilare o riconfigurare il worker.

## Flusso attuale

1. L'utente accede con un account locale o con autenticazione LDAP. Anche gli
   utenti esterni devono essere presenti e autorizzati nella tabella `users`.
2. La GUI analizza il file tramite FFmpeg wasm, verifica che contenga audio e,
   se contiene video, ne estrae l'audio in MP3.
3. `api/upload.php` riceve un multipart con un solo campo binario `file`,
   `task_type`, `task_options` JSON e la durata facoltativa. Verifica sessione,
   token CSRF ed esito dell'upload, normalizza alcune opzioni e salva il task.
   La validazione del backend non replica tutti i controlli multimediali della GUI.
4. Il file è salvato in `data/users/<utente>/uploads/`; il record SQLite parte
   nello stato `pending`.
5. Il worker interroga `api/dequeue.php`. Una transazione `BEGIN IMMEDIATE`
   seleziona il task pending più vecchio e lo marca `processing`.
6. Il worker scarica il file da `api/download.php`, prepara eventualmente
   l'audio, esegue lo script e invia esito e risultato a `api/webhook.php`.
7. Il backend registra `completed` o `failed`; i risultati sono salvati in
   `data/users/<utente>/results/`. La dashboard aggiorna periodicamente la lista
   tramite `api/tasks.php`.

Il worker elabora un task alla volta e non conserva una coda locale persistente.
La directory temporanea di ciascun task è rimossa alla fine dell'esecuzione,
anche in caso di errore. Questo non equivale a una garanzia di consegna: l'invio
del risultato non dispone attualmente di retry persistenti.

## Task e modelli configurati

| `task_type` | Script | Preparazione nel worker | Output predefinito |
| --- | --- | --- | --- |
| `transcription` | `whisper_process.sh` | WAV, 16 kHz, mono | ZIP |
| `transcriptionx` | `whisperx_process.sh` | WAV, 16 kHz, mono | ZIP |
| `denoise` | `deepfilter_process.sh` | WAV, 44,1 kHz, mono | M4A |
| `demucs` | `separation_process.sh` | Nessun `audio_prep` | ZIP |
| `demucs2` | `demucs_process.sh` | WAV, 44,1 kHz, stereo | ZIP |
| `omnivoice` | `omnivoice_process.sh` | WAV, 24 kHz, mono | MP3 |

`demucs` è il nome storico del task di separazione: il dispatcher supporta
`htdemucs`, `htdemucs_ft`, `mossformer2`, `hush` e `voxlock`. Ogni motore prepara
il proprio input e gli stem sono convertiti in MP3 e confezionati in uno ZIP.
Il vecchio script Demucs resta configurato come `demucs2`, ma l'upload PHP non
accetta questo tipo esplicitamente: i tipi sconosciuti ricadono in `transcription`.
Anche `separation`, usato nella proposta sotto, non è oggi un tipo accettato.

`text_analysis` nel YAML è soltanto un esempio: lo script indicato non è incluso.

## Contratto worker–server e worker–script

Le API del worker usano l'header `X-API-Key`. Il dequeue restituisce HTTP 204
quando la coda è vuota, altrimenti un oggetto con `task_id`, `user_id`,
`file_url`, `task_type` e `task_options`.

Ogni script riceve quattro argomenti:

1. File di input locale, eventualmente già preparato dal worker.
2. Directory temporanea del task.
3. Percorso esatto del risultato da creare.
4. Opzioni del task serializzate in JSON.

Il successo richiede exit code zero e un file di output non vuoto al percorso
atteso. L'estensione proviene da `task_options.output_format`, dal default YAML
o, in assenza di entrambi, da `.bin`.

`task_options` non è una mappa opaca: Go la decodifica nella struct `TaskOptions`
e la serializza nuovamente per lo script. Le proprietà sconosciute vengono perse.
Nuovi metadati arbitrari possono invece viaggiare dentro un manifest nel file.

Prima dello script, il worker applica i filtri nominati in `ffmpeg_filters` e poi
`audio_prep`, se presente. `audio_prep.format` esiste nella configurazione, ma
l'implementazione produce sempre WAV PCM s16le. Senza preparazione né filtri il
file è passato inalterato e si chiama `input`, senza estensione originale.

Il webhook usa multipart con `task_id`, `task_type`, `status`,
`processing_time`, `result_file_ext`, l'eventuale `error` e il binario
`result_file` in caso di successo.

## Database e configurazione

`webroot/data/schema_database.txt` descrive lo schema del database esistente.
`tasks` contiene identità, utente, tipo, opzioni JSON, percorso del singolo input,
nome visualizzato, stato, timestamp e riferimenti al risultato. `users` contiene
credenziali locali o autorizzazione LDAP, scadenza e privilegio amministratore.
Gli stati sono `pending`, `processing`, `completed`, `failed` e `deleted`.

`cli/setup_db.php` crea un nuovo DB; non è una migrazione dello schema esistente.
Non crea le colonne legacy `model` e `language` presenti nello schema esportato:
il nuovo upload usa `task_options`. Non eseguire automaticamente `cli/migra.php`
su un'installazione funzionante: è una migrazione storica con presupposti propri.

La configurazione privata PHP è caricata da `data/.env`:
`WORKER_API_KEY`, `DSA_SERVER`, `DSA_DOMAINS` (separati da `:`).
Il file `config.inc.php` definisce directory, timeout, intervalli della dashboard,
captcha ed estensioni dei risultati. I valori privati non sono riprodotti qui.

La configurazione del worker è `worker/dist/etc/config.yaml`: endpoint, chiave,
directory temporanea, polling, timeout, filtri FFmpeg e mappa dei task.
`common.sh` imposta `HF_HOME`; gli script attivano gli ambienti Conda necessari.
WhisperX usa `whisper-x`, MossFormer2 usa `mossformer2`, diversi altri script
usano `whisp-worker`; VoxLock è lanciato tramite il proprio launcher Python.

Per compilare, dalla directory `worker/src`:

```sh
go build -o ../dist/bin/whisp-worker .
```

Il modulo dichiara Go 1.24.2 e dipende da `gopkg.in/yaml.v3`.
Il layout installato e il servizio systemd puntano a `/opt/whisper-worker`.
Sono richiesti FFmpeg, gli strumenti usati dagli script (fra cui `jq` e `zip`)
e i rispettivi runtime/modelli. PHP richiede SQLite3 e, per gli account esterni,
LDAP. Il server deve applicare le protezioni `.htaccess`; la variante multithread
di FFmpeg wasm richiede anche gli header COOP/COEP già presenti nella webroot.

## Osservazioni da verificare prima di altre modifiche

Questi punti derivano dalla lettura del pacchetto; non sono diagnosi di guasti
dell'installazione in uso e non sono stati corretti in questa revisione.

- La dashboard considera bloccato un task dopo 600 secondi, mentre il timeout
  dello script nel YAML è 9600 secondi. Il primo valore segnala `is_stuck`, non
  interrompe il worker. Un retry manuale può riaccodare un task ancora attivo.
- Il timeout di esecuzione dello script non comprende download e preparazione
  audio; il POST del risultato ha un timeout separato di 30 secondi.
- `cli/purge_tasks.php` tenta di eliminare `filename`, ma la query del ciclo
  seleziona soltanto `result_file` e `user_id`: la pulizia degli input va rivista
  prima di affidarle anche i futuri bundle.
- `cli/migra.php` include `config.inc.php` dalla propria directory, dove nel
  pacchetto non è presente. È un altro motivo per trattarlo come script storico.

## Evoluzione proposta: bundle di input, versione 1

Questa sezione è una proposta, non il comportamento del codice attuale.

La GUI invia più parti multipart al PHP, ciascuna con un ruolo noto. Il PHP
costruisce un unico ZIP e salva il suo percorso nell'attuale colonna `filename`.
Il worker continua a scaricare un solo oggetto e lo script risolve gli allegati
tramite un helper comune. Non servono una seconda colonna binaria o nuove API
fra server e worker.

Esempio di manifest alla radice dello ZIP:

```json
{
  "version": 1,
  "inputs": [
    {
      "role": "source",
      "path": "inputs/source.wav",
      "original_name": "registrazione.m4a"
    },
    {
      "role": "voice_reference",
      "path": "inputs/voice_reference.wav",
      "original_name": "campione_interprete.wav"
    }
  ]
}
```

I percorsi interni devono rispecchiare i formati realmente scritti: rinominare un
M4A in WAV non converte l'audio. `original_name` conserva invece il nome prima
delle eventuali trasformazioni nel browser, da inviare esplicitamente al PHP.
`source` è unico e obbligatorio; `voice_reference` è unico e facoltativo per
VoxLock. Altri ruoli potranno essere introdotti con regole per ciascun task.

### Vincolo necessario per non modificare il worker

Uno ZIP non può attraversare la preparazione audio del worker. Per i task a
bundle occorre quindi:

- non avere `audio_prep` nella relativa configurazione YAML;
- non inviare `ffmpeg_filters` fra le opzioni che il worker applica;
- applicare conversioni e filtri al `source` dopo l'estrazione nello script,
  mantenendo frequenza, canali, ordine e parametri delle operazioni esistenti.

Il solo `audio_prep` assente non basta: anche `demucs` può oggi ricevere filtri
dalla GUI. Per conservare tali opzioni senza cambiare Go si possono registrare
nel manifest e applicare dall'helper/script, condividendo le definizioni dei
filtri con la configurazione esistente. Aggiungere un campo arbitrario a
`task_options` non basta, perché la struct Go lo scarterebbe.

La prima estensione consigliata riguarda `demucs`/`separation_process.sh`, che
ha già la preparazione per motore. Gli altri task possono continuare a ricevere
il singolo media. La generalizzazione dei bundle a tutti i task richiederebbe
anche lo spostamento dei rispettivi `audio_prep` negli script.

### Componenti da modificare e compatibilità

| Componente | Modifica proposta |
| --- | --- |
| GUI | Campione opzionale per i modelli compatibili, analisi audio e invio dei nomi originali |
| `api/upload.php` | Validare gli allegati per ruolo e creare lo ZIP, ad esempio con PHP `ZipArchive` |
| Helper comune | Riconoscere il bundle dal contenuto, validare manifest ed estrarre nella directory del task |
| `separation_process.sh` | Risolvere `source` e campione, applicare eventuali filtri e passare `--sample` a VoxLock |
| YAML | Garantire il passaggio inalterato del bundle; nessuna modifica al binario Go |
| Coda e protocollo | Conservare un solo `filename` e un solo `file_url` |

Mantenere `task_type=demucs` evita un cambio di nome trasversale a GUI, PHP e
YAML. Il valore `separation` può essere introdotto separatamente, se desiderato.
I vecchi task con media singolo devono restare leggibili dagli script aggiornati;
un archivio riconosciuto come bundle ma invalido deve fallire esplicitamente.

Il PHP deve generare i nomi interni, chiudere correttamente l'archivio prima di
accodarlo e rimuoverlo se la registrazione nel DB fallisce. L'estrattore comune
deve controllare versione, ruoli duplicati, file mancanti, percorsi relativi
confinati nella directory del task, link, nomi duplicati nello ZIP e limiti di
numero/dimensione degli elementi. Non basta una semplice estrazione indiscriminata.
La creazione lato server evita inoltre di costruire un secondo grande oggetto
ZIP nella memoria del browser.

### Comportamento VoxLock verificato nel codice incluso

La CLI espone già `--sample` e passa il campione a `VoxLock.isolate`.
Senza campione, il modo file sceglie la finestra con maggiore energia di tre
secondi nei primi quindici secondi: non identifica semanticamente il primo
parlante. Un campione esplicito deve durare almeno tre secondi; se è più lungo,
vengono scelti i tre secondi più energetici nei primi trenta. La GUI dovrebbe
spiegare che serve un estratto pulito della sola voce da isolare. La validazione
definitiva resta sul percorso di elaborazione, anche se il browser la anticipa.

### Verifiche previste per l'implementazione

Confrontare media singolo e bundle con il solo `source`; verificare VoxLock con
e senza campione, campioni corti o senza audio, conversione del campione, filtri
sul solo source e original_name dopo estrazione video. Provare manifest invalidi,
percorsi fuori directory, archivi sovradimensionati, errori di scrittura/DB e
pulizia. Eseguire almeno un task precedente per ciascun motore interessato.
Le inferenze GPU e la verifica completa della GUI richiedono l'installazione
reale: non sono state eseguite durante questa analisi statica.

