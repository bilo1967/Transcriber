# Aggiornamento del worker e del server web

Aggiornare prima il worker, poi il server web: la nuova interfaccia PHP accoda
ZIP che il vecchio worker non sa elaborare. Non avviare due worker sulla stessa
coda durante l'aggiornamento. È prudente attendere che il task in corso termini
prima di fermare il servizio.

## Workstation

Scaricare l'artifact `whisper-worker-update-linux-amd64` dalla CI, oppure
compilare i sorgenti da `worker/` con Go 1.24.2 o successivo:

```sh
cd worker
go test ./...
go build -o whisp-worker .
```

Nel pacchetto CI i percorsi sono già relativi a `/opt/whisper-worker`:

| File del pacchetto | Destinazione |
| --- | --- |
| `bin/whisp-worker` | `/opt/whisper-worker/bin/whisp-worker` |
| `etc/config.yaml` | `/opt/whisper-worker/etc/config.yaml` |
| `etc/task-schemas.json` | `/opt/whisper-worker/etc/task-schemas.json` |
| `scripts/cohere_process.sh` | `/opt/whisper-worker/scripts/cohere_process.sh` |
| `scripts/separation_process.sh` | `/opt/whisper-worker/scripts/separation_process.sh` |
| `python_scripts/cohere_process.py` | `/opt/whisper-worker/python_scripts/cohere_process.py` |

Conservare una copia del vecchio binario e del YAML. La configurazione fornita
mantiene endpoint, filtri, timeout e task esistenti, e aggiunge `option_schema_file`,
`bundles` e il task `cohere`. Inserire la vera API key al posto del segnaposto;
non sostituire le personalizzazioni locali con il segnaposto del pacchetto.
Il servizio systemd e il wrapper esistenti non richiedono modifiche.

Installare il binario Cohere già compilato come
`/opt/whisper-worker/bin/cohere_asr_cuda` e i pesi in:

- `/opt/whisper-worker/models/cohere-transcribe-2.0/`
- `/opt/whisper-worker/models/cohere-transcribe-2.0-nano/`

Entrambe le directory devono contenere tutti i file scaricati dallo script del
progetto `antirez/cohere-asr.c`, compresi tokenizer e teste di allineamento.
Non sono inclusi nell'artifact. L'utente del servizio deve poter eseguire il
binario e leggere i pesi. Lo script Cohere richiede Python 3 standard, senza
Conda; il dispatcher di separazione conserva le dipendenze già presenti.

Rendere eseguibili gli script dopo l'estrazione dell'artifact ZIP, perché
GitHub può non conservarne i permessi:

```sh
chmod +x /opt/whisper-worker/bin/whisp-worker
chmod +x /opt/whisper-worker/bin/cohere_asr_cuda
chmod +x /opt/whisper-worker/scripts/cohere_process.sh
chmod +x /opt/whisper-worker/scripts/separation_process.sh
systemctl restart whisper-worker
journalctl -u whisper-worker -n 40 --no-pager
```

Con `allow_legacy: true`, il worker aggiornato continua a leggere task con
input singolo accodati dal vecchio PHP. La validazione dello schema è attiva
anche per questi task.

## Server web

Aggiornare i file di `webroot/`, conservando `data/.env`, database e file utenti.
Oltre alle estensioni PHP già usate, è ora necessaria **ZipArchive** (`php-zip`).
La DocumentRoot deve continuare a essere `webroot/`.

La copia dello schema sulla workstation deve corrispondere esattamente a
`webroot/config/task-schemas.json`. Distribuire entrambi insieme quando si
aggiungono opzioni o task. Non è richiesta una migrazione del database.
I limiti PHP `upload_max_filesize`, `post_max_size` e `max_file_uploads` devono
consentire il principale e l'eventuale campione; `post_max_size` deve coprire
la somma dei file. Il PHP crea lo ZIP su disco, senza caricare il media in RAM.

## Prova dopo l'aggiornamento

1. Un task WhisperX già accodato deve completarsi normalmente.
2. Nuovo task WhisperX: verificare download e ZIP di input sul server.
3. Cohere 2.0 e Nano, modalità Verbatim e Clean: verificare TXT, JSON, SRT, VTT e CSV.
4. VoxLock con e senza un campione di almeno tre secondi.
5. Una separazione HTDemucs e una clonazione OmniVoice, per verificare i vecchi script.

La CI prova il protocollo e gli esportatori con dati sintetici e un binario
Cohere simulato; non sostituisce queste prove GPU sulla workstation.
