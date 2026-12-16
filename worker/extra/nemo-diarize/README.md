# nemo-diarize

CLI Linux C++17 per la C ABI di NVIDIA/NeMo-Speech.cpp, senza ASR.
Accetta un file audio leggibile da ffmpeg. Richiede ffmpeg nel PATH, i pesi
GGUF locali e la libreria condivisa NeMo con le sue dipendenze.

## Compilazione e uso

```sh
cd worker/extra/nemo-diarize
make
./nemo-diarize --library /percorso/libnemo_speech_asr_c.so \
  --preset v3-offline -o probabilita.json registrazione.mp3
```

Senza `-o` scrive JSON su stdout; log ed errori vanno su stderr.
`--gpu 0` è il default, `--gpu -1` usa la CPU. Compilare sulla workstation
per compatibilità con il sistema locale; il binario generato è escluso da Git.
La libreria viene caricata con dlopen; la compilazione non richiede CUDA o NeMo.
Serve `libnemo_speech_asr_c.so`, che espone la C ABI: `libnemo_speech_asr.so`
è la libreria C++ e non espone le funzioni `nemo_speech_diar_*`.
La verifica della ABI precede la decodifica audio.

## Modello predefinito

`--model /percorso/modello.gguf` è facoltativo e ha sempre precedenza.
Senza parametro cerca il modello Q8_0, nell'ordine:

1. `$NEMO_SPEECH_MODEL_DIR`, se definita e non vuota.
2. `$XDG_CACHE_HOME/nemo-speech/models`, se definita e non vuota.
3. `~/.cache/nemo-speech/models`.

In ogni radice cerca `nvidia/Nemotron-3-Diarization/<revisione>/Nemotron-3-Diarization.q8_0.gguf`.
L'hash della revisione non è fissato nel codice. Per `v2-offline` cerca invece
`nvidia/diar_streaming_sortformer_4spk-v2/<revisione>/diar_streaming_sortformer_4spk-v2.q8_0.gguf`.

Se una radice non contiene il modello passa alla successiva. Se contiene più
revisioni, elenca i candidati e richiede `--model`, senza scegliere in base alla
data dei file. Un parametro esplicito inesistente è un errore, senza fallback.
I percorsi con `~/` vengono espansi. La ricerca è soltanto locale e non scarica
pesi. I percorsi vengono mostrati soltanto negli errori; i link simbolici
non vengono risolti nel percorso reale durante la ricerca.

Layout e nomi dei file corrispondono ad `app/model_store.cpp` e
`models/index.json` di NeMo-Speech.cpp.

## Offline e durata

La modalità predefinita `--mode offline` chiama `nemo_speech_diar_offline_f32`:
un solo passaggio full-attention, senza stato streaming. È soggetta al limite
posizionale dell'encoder e al consumo di memoria dell'attenzione sull'intero file.
Il modello Nemotron-3-Diarization Q8_0 provato sulla workstation ha un limite
di 5000 frame encoder da 80 ms, cioè circa 6 minuti e 40 secondi
(la libreria riporta la durata approssimata per difetto in minuti).
Il limite dipende dai pesi: non è la cadenza delle probabilità V3 da 10 ms.
Se il file supera il limite, il programma riporta l'errore della libreria;
non cambia modalità automaticamente.

Per file lunghi usare esplicitamente `--mode chunked`: l'input resta un file,
ma internamente si usa un unico stream con geometria offline e identità dei
canali mantenute tra i blocchi. Le probabilità vengono raccolte ogni 10 secondi,
prima che la libreria scarti i frame più vecchi. Non si suddivide il file in
job indipendenti. L'intero audio normalizzato e la matrice delle probabilità
restano in RAM in entrambe le modalità.

`--preset` ammette soltanto `v3-offline` (8 canali, normalmente 10 ms) e
`v2-offline` (4 canali, normalmente 80 ms). V2 viene passato alla C ABI come
`offline`, il nome previsto dalla libreria. La cadenza effettiva viene sempre
letta dal modello. Il preset seleziona la geometria a blocchi; non trasforma
la chiamata full-attention in streaming. Occorrono pesi coerenti col preset.

## JSON versione 1

- `sample_rate`, `sample_count`, `duration`: audio mono normalizzato a 16 kHz.
- `mode`, `preset`, `frame_count`, `seconds_per_frame`, `channel_capacity`.
- `channels`: canali con indice da zero e `first_detected_time`, oppure `null`
  quando la soglia non è mai raggiunta.
- `frames`: `index`, `time` (inizio del frame in secondi), `probabilities`
  e `detected_channels`.

`probabilities[c]` è sempre la probabilità originale del canale `c`:
non viene applicata alcuna soglia, rinormalizzazione o segmentazione.
Le probabilità sono indipendenti: possono essere alte per più canali e non
devono sommare a uno. La durata nominale di ogni frame è `seconds_per_frame`;
la coda può oltrepassare la durata audio per il padding del modello.

Il modello ha capacità fissa: non crea nuovi canali senza limite.
`detected_channels` cresce alla prima probabilità >= `--detect-threshold`
(default 0.6). È una vista cumulativa dei canali rilevati, non l'elenco degli
speaker che stanno parlando in quel frame. Non si rinumerano i canali e si
conservano anche tutte le probabilità precedenti alla rilevazione.
La prima rilevazione è una semplice soglia, non una conferma d'identità.
Il programma non esegue clustering globale e non supera gli 8/4 speaker.

I file vengono aperti solo dopo inferenza e validazione; un errore di scrittura
può lasciare un JSON parziale. Un output esistente viene sovrascritto.

## Verifica e provenienza

Header C ABI copiati da NVIDIA/NeMo-Speech.cpp, commit
`745f1fc2bcee76df5a1640a3a924280d5cb461d6` (licenza Apache-2.0).
Il wrapper non include né pesi né librerie NeMo.
Compilazione con warning abilitati; test del contratto CLI/JSON con libreria
simulata. L'inferenza reale richiede una verifica sulla workstation con GPU,
pesi e libreria installati.

## Test del wrapper

Dalla directory di questo strumento:

```sh
make test
```

Servono Python 3, ffmpeg e un compilatore C++. Il test usa una libreria
simulata: verifica JSON, rilevazione dei canali, stdout/file e argomenti,
senza misurare la qualità del modello.

Lo strumento è autonomo: la pipeline in `experiments/diarization` usa ancora
il proprio helper Python e il formato NPZ. Non viene configurato un nuovo
task nel worker.
