# Diarizzazione sperimentale sulla workstation

Script autonomi, indipendenti da worker e interfaccia. Parametri nella prima
sezione di `diarize.py`; nessuno ZIP viene generato in questa fase.

È disponibile anche la CLI C++ autonoma
[`nemo-diarize`](../../worker/extra/nemo-diarize/README.md), con output JSON
per frame e modalità full-attention o a blocchi. La pipeline descritta qui
continua a usare `nemo_probabilities.py` e il formato NPZ.

## Preparazione

Servono Python 3 con NumPy, ffmpeg, il pacchetto CUDA di NeMo-Speech.cpp e
VoxLock già configurato sulla workstation. Non serve installare NeMo Python.

```bash
python3 -m pip install numpy
```

Controllare in cima a `diarize.py`:

- `NEMO`: eseguibile, inizialmente `~/nemo-speech/bin/nemo-speech`.
- `NEMO_LIBRARY`: percorso di `libnemo_speech_asr_c.so`. Se vuoto, cerca accanto
  al binario e nelle directory `lib`/`lib64` sorelle. Le librerie CUDA e ggml
  del pacchetto devono restare disponibili al loader, come per il binario.
- `NEMO_GGUF`: pesi Nemotron-3-Diarization. Se vuoto, esegue `pull` e cerca
  nella cache, rispettando `NEMO_SPEECH_MODEL_DIR` e `XDG_CACHE_HOME`.
  Con più GGUF compatibili bisogna indicare esplicitamente quello desiderato.
- `SEPARATE_COMMAND`: usa inizialmente il launcher VoxLock di Transcriber,
  con `--sample`, `--out`, CUDA e FP32. Il launcher deve usare il suo ambiente
  Python con onnxruntime-gpu. Si può anteporre `conda run --no-capture-output
  -n NOME_ENV python` se necessario. I token `{input}`, `{reference}` e
  `{output}` sono sostituiti senza passare attraverso una shell.
- `HUSH_COMMAND`: vuoto per impostazione iniziale; esempio nei commenti.
- `LANGUAGE`: opzionalmente `it` per le brevi trascrizioni identificative.

La sola CLI RTTM non contiene le probabilità necessarie alla pipeline.
`nemo_probabilities.py` chiama la C ABI della libreria nativa tramite ctypes:
serve una libreria che esponga le funzioni di `include/nemo_speech/diar.h`,
compresa `nemo_speech_diar_frame_probs_start`. Se il pacchetto installato
non le espone, lo script si arresta: non sostituisce le probabilità con valori
inventati. Usare binario e librerie della stessa release (verificare 0.3.1).

Riferimento ABI: https://github.com/NVIDIA/NeMo-Speech.cpp/blob/main/include/nemo_speech/diar.h

## Esecuzione

Dalla radice del repository:

```bash
python3 experiments/diarization/diarize.py /percorso/puntata0.mp3 /percorso/risultato
# Sostituzione di un risultato precedente, solo dopo esecuzione riuscita:
python3 experiments/diarization/diarize.py -f /percorso/puntata0.mp3 /percorso/risultato
```

ffmpeg decodifica l'audio in mono float32 a 16 kHz. La diarizzazione usa un
unico stream continuo con preset `v3-offline`, conservando l'identità degli
speaker. Il preset non attiva la modalità full-attention `--offline`.
Lo script legge le probabilità durante l'elaborazione: aspettare soltanto la
fine perderebbe i frame più vecchi nelle registrazioni oltre circa 20 minuti.
NeMo gira in un processo separato, liberando la GPU prima di VoxLock e ASR.

## Criteri iniziali

- Attivo: probabilità almeno 0,60.
- Sovrapposizione: almeno due speaker attivi in frame strettamente consecutivi,
  per almeno 0,20 secondi. Cambi nella combinazione di speaker non interrompono
  l'evento globale; l'estrazione resta specifica per ciascuno speaker attivo.
- Tratto esclusivo copiabile: target attivo, tutti gli altri al massimo 0,20.
- Campione: target almeno 0,80, tutti gli altri al massimo 0,20; esclusi
  0,10 secondi ai bordi. Tratti ordinati dal più lungo, aggregati fino a 4 secondi.
- Estrazione sulle sovrapposizioni effettive, estese per speaker ai margini
  secondo i parametri descritti sotto. Minimo campione iniziale: 1 secondo.
- Intervalli incerti, sovrapposizioni troppo brevi e sovrapposizioni senza
  campione sufficiente restano silenziosi e sono segnalati in `processing.json`,
  salvo i margini accettati ed elaborati dal separatore. Non sono copiati come
  tratti puliti.

### Estensione dei segmenti separati

I parametri sono in cima a `diarize.py`:

| Parametro | Default | Uso |
| --- | --- | --- |
| `ACTIVE` | `0.60` | Soglia principale, usata per individuare l'attività e gli overlap |
| `OVERLAP_EDGE_THRESHOLD` | `0.30` | Probabilità minima dello speaker accettata nei margini, tra 0 e `ACTIVE` |
| `OVERLAP_EDGE_MAX_MS` | `150` | Massima estensione in millisecondi per lato; `0` la disattiva |
| `CONTEXT_SECONDS` | `0.50` | Contesto aggiuntivo per VoxLock, oltre i margini conservati; poi scartato |
| `CROSSFADE_SECONDS` | `0.01` | Dissolvenza ai nuovi bordi esterni del segmento |

Ogni segmento originale resta incluso. Da ciascun bordo si accettano solo
timeslice consecutivi con probabilità dello speaker almeno pari alla soglia
ridotta, fermandosi al primo valore inferiore o al massimo temporale.
Il massimo è arrotondato per difetto a timeslice interi (150 ms = 15 frame
con cadenza 10 ms). L'estensione si ferma anche ai limiti del file.
Gli overlap troppo brevi non avviano nuove estensioni; i segmenti dello stesso
speaker che si toccano o sovrappongono dopo l'estensione vengono uniti.

VoxLock elabora i margini insieme al segmento; l'audio separato viene reinserito
nelle posizioni originali, conservando il fade sui bordi estesi.
Ogni intervallo risultante usa ancora una chiamata separata a VoxLock.
I criteri per selezionare i campioni vocali restano quelli indicati sopra.

Ogni traccia WAV ha esattamente il numero di campioni della conversione
iniziale. L'output del separatore deve avere uguale lunghezza: non vengono
applicati padding o tagli arbitrari per nascondere eventuali ritardi.
Questo controllo non misura un eventuale ritardo interno a lunghezza invariata:
va verificato ascoltando; per ora non si stima un offset automatico.

## Risultati

- `speaker_XX.wav`: tracce mono PCM16 a 16 kHz, allineate e con silenzi.
- `references/`: campioni usati per l'isolamento degli speaker con overlap.
- `introductions/`: primi 5 secondi di attività conservata nella traccia di
  ciascuno speaker, concatenati in ordine cronologico, e relativa trascrizione.
  Modello `nemotron-asr` (0.6B), mai il modello da 30B. Un errore in questa
  trascrizione accessoria viene registrato e non invalida le tracce estratte.
- `probabilities.npz`: matrice float32 `[frame, speaker]`, indici da zero
  (colonna 0 = speaker 1), e `seconds_per_frame` scalare. Frame `i`:
  `[i*step, (i+1)*step)`, limitato alla durata della registrazione.
- `diarization.json` e `.rttm`: turni derivati dalle probabilità con le soglie
  dello script, senza il postprocessing predefinito della CLI; i due risultati
  possono quindi differire anche usando gli stessi pesi e lo stesso preset.
- `overlaps.json`: eventi di sovrapposizione effettiva.
- `processing.json`: parametri, campioni sorgente, operazioni e tratti incerti.
  Per speaker, `overlaps` conserva gli intervalli originali, mentre
  `separation_ranges` contiene quelli estesi e uniti richiesti al separatore;
  `operations` riporta le elaborazioni eseguite e `unresolved` quelle non eseguite.
  I turni in `diarization.json`/RTTM e gli overlap globali non vengono estesi.
- `README.txt`: spiegazione semplice e indizi testuali sugli speaker.
- `pipeline.log`: passaggi e diagnostica dei programmi.

Usare WhisperX o un altro ASR con VAD attivo per trascrivere le tracce;
Whisper standard senza VAD può allucinare nei silenzi. Le frasi identificative
sono indizi automatici, non un riconoscimento dell'identità personale.

In caso di errore, la directory `.in-progress-...` viene conservata insieme
a log e file intermedi; il risultato precedente resta disponibile.

Per riprovare soglie o separatore senza rieseguire la diarizzazione:

```bash
python3 experiments/diarization/diarize.py \
  --probabilities /percorso/risultato/probabilities.npz \
  /percorso/puntata0.mp3 /percorso/seconda-prova
```

Usare esattamente lo stesso audio: viene controllata la durata, non l'identità
acustica. Non usare questa opzione con un altro file della stessa durata.

## Verifiche locali

```bash
python3 -m unittest discover -s experiments/diarization -p 'test_*.py' -v
```

I test usano probabilità e separatori controllati, con conversione ffmpeg reale.
Non misurano qualità di Nemotron/VoxLock né disponibilità CUDA: queste prove
richiedono la workstation e i modelli installati.


