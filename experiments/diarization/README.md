# Diarizzazione sperimentale sulla workstation

Script autonomi, indipendenti da worker e interfaccia. Soglie e durate in
`defaults.json`, condiviso con i test; percorsi, dispositivi e comandi locali
nella prima sezione di `diarize.py`. Nessuno ZIP viene generato in questa fase.
Conservare `defaults.json` accanto allo script anche quando lo si copia sulla workstation.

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
- `IDENTIFY_LANGUAGE` in `defaults.json`: opzionalmente `it` per le brevi
  trascrizioni identificative.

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

- Attivo: probabilità almeno 0,333.
- Sovrapposizione: almeno due speaker attivi in frame strettamente consecutivi,
  per almeno 0,20 secondi. Cambi nella combinazione di speaker non interrompono
  l'evento globale. Ogni turno continuo che partecipa all'evento viene
  selezionato per intero per quello speaker.
- Tratto esclusivo copiabile: target almeno ad `ACTIVE`, tutti gli altri sotto
  `ACTIVE`. Si usa la stessa soglia del rilevamento overlap, evitando buchi
  quando un altro canale supera `CLEAN_OTHER` ma non risulta attivo.
- Campione: target almeno 0,90, tutti gli altri al massimo 0,10; esclusi
  0,05 secondi ai bordi. Tratti ordinati dal più lungo, aggregati fino a 4 secondi.
- Estrazione sui turni interi coinvolti in sovrapposizioni, estesi ai margini
  secondo i parametri descritti sotto. Si usa qualunque campione non vuoto.
- Intervalli incerti, sovrapposizioni troppo brevi e sovrapposizioni senza
  alcun campione vocale restano silenziosi e sono segnalati in `processing.json`,
  salvo i margini accettati ed elaborati dal separatore. Non sono copiati come
  tratti puliti.

### Turni interi coinvolti in overlap

Un turno è una sequenza continua di frame sopra `ACTIVE` per lo speaker.
Se una sua parte coincide con una sovrapposizione globale accettata, tutto il
turno viene destinato a VoxLock. L'inizio o la fine del parlato altrui non lo
spezzano. Si aggiungono poi i margini `OVERLAP_EDGE_*` ai bordi del turno.

Esempio, prima dei margini:

| Speaker | Parlato | Trattamento |
| --- | --- | --- |
| A | 0–10 s | Intero turno separato, inclusa la parte precedente all'arrivo di B |
| B | 8–12 s | Intero turno separato, inclusa la parte successiva alla fine di A |
| A | 13–18 s | Nuovo turno, copiabile dall'originale se pulito e senza altri overlap |

La simultaneità effettiva è soltanto 8–10 s. Un turno lungo interrotto da più
interventi altrui viene selezionato una volta sola. La stessa regola vale se B
comincia prima di A, finisce dopo A oppure è interamente contenuto nel turno di A.
Una pausa del target termina invece il suo turno: una ripresa successiva viene
classificata separatamente. I segmenti puliti usano `SINGLE_SPEAKER_EDGE_*`
su entrambi i lati, indipendentemente da chi parla prima o dopo.

I campioni per VoxLock continuano a essere prelevati soltanto dalle parti pulite.
`MAX_REFERENCE_SECONDS` limita la durata massima del campione: l'eccedenza
viene tagliata e, se c'è meno materiale, viene usato tutto quello disponibile. Ogni campione non vuoto ottenuto dopo selezione e rifilatura
viene passato al separatore. Se non esiste alcun campione, la separazione
è segnalata come irrisolta (`missing_clean_reference`); restano utilizzabili
i tratti già copiabili dall'originale.

### Estensione dei segmenti separati

I valori seguenti sono definiti in `defaults.json` e letti da `diarize.py`.
I commenti nello script spiegano a cosa servono; il JSON conserva i tuoi ultimi
valori, compresi `ACTIVE=0.333`, `CLEAN_TARGET=0.90` e `CLEAN_OTHER=0.10`.

Le probabilità sono comprese tra 0 e 1. Il **target** è lo speaker della
traccia in costruzione; gli **altri** sono tutti gli speaker diversi dal target.
Ogni confronto si applica al singolo frame, non alla media dell'intero segmento.

| Parametro | Valore iniziale e significato | Aumentandolo | Diminuendolo |
| --- | --- | --- | --- |
| `ACTIVE` | `0.333`: probabilità minima del target per considerarlo attivo; almeno due speaker attivi creano un candidato overlap | Attività più selettiva; può perdere parlato e overlap | Rileva più attività, anche falsi positivi |
| `CLEAN_TARGET` | `0.90`: probabilità minima del target nei campioni vocali | Meno materiale candidato, più selettivo | Più materiale, potenzialmente meno affidabile |
| `CLEAN_OTHER` | `0.10`: protegge il campione vocale per VoxLock dalla presenza di altre voci | Accetta più materiale per il campione, con maggior rischio di contaminazione | Campioni più selettivi, con meno materiale disponibile |
| `MIN_OVERLAP_SECONDS` | `0.20 s`: durata minima dell'evento globale con almeno due speaker attivi, prima di estenderne i bordi | Scarta più overlap brevi | Conserva più overlap brevi, anche falsi allarmi |
| `OVERLAP_EDGE_THRESHOLD` | `0.15`: probabilità minima del solo target nei frame aggiunti ai bordi | Margini più selettivi, che possono fermarsi prima | Recupera anche code deboli, con maggior rischio di rumore |
| `OVERLAP_EDGE_MAX_MS` | `175 ms per lato`: tetto all'estensione prima e dopo ciascun turno intero coinvolto in overlap | Permette margini più lunghi se la soglia regge | Limita i margini; zero disattiva l'estensione |
| `MAX_REFERENCE_SECONDS` | `4 s`: durata massima del campione; taglia l’eccedenza, senza richiedere di raggiungere il limite | Consente più materiale, se disponibile | Tronca il campione a un limite più basso |
| `REFERENCE_TRIM_SECONDS` | `0.05 s per lato`: audio scartato ai bordi di ogni tratto candidato al campione | Evita maggiormente i cambi turno, riducendo il materiale | Conserva più materiale e bordi meno sicuri; zero non rifila |
| `CONTEXT_SECONDS` | `0.50 s per lato`: audio in più passato a VoxLock oltre i margini conservati, poi scartato | Più contesto e lavoro, senza allungare direttamente il segmento reinserito | Meno contesto e lavoro; zero non aggiunge contesto |
| `CROSSFADE_SECONDS` | `0.02 s per lato`: dissolvenza dentro i bordi estesi del segmento reinserito | Raccordo più graduale, ma attenuazione più lunga della voce | Raccordo più breve e potenzialmente brusco; zero disattiva il fade |
| `IDENTIFY_SECONDS` | `5 s`: primi secondi di attività conservata per la frase identificativa | Indizio più lungo e più lavoro ASR | Indizio più corto, con meno contesto |

I dettagli sono commentati anche direttamente sopra ogni assegnazione nello
script. Mantenere `0 <= CLEAN_OTHER < ACTIVE <= CLEAN_TARGET <= 1` e
`0 <= OVERLAP_EDGE_THRESHOLD <= ACTIVE` e
`0 <= SINGLE_SPEAKER_EDGE_THRESHOLD <= ACTIVE`.

**Campione vocale e copia hanno criteri diversi.** `CLEAN_TARGET` e
`CLEAN_OTHER` servono soltanto a scegliere il campione pulito per VoxLock.
La copia dell'originale dipende invece da `ACTIVE`: se il target è l'unico
speaker attivo, si copia. Un altro canale tra `CLEAN_OTHER` e `ACTIVE` può rendere
quel tratto inadatto al campione, ma non deve creare silenzio nella traccia.
Se almeno due speaker sono attivi, si applicano le regole degli overlap;
se nessuno è attivo, si applicano solo gli eventuali margini ammessi.

**Esempio dei margini:** un intervallo da 10,000 a 11,000 secondi, con limite
175 ms per lato e passo di 10 ms, può diventare al massimo 9,830–11,170:\nil limite viene arrotondato per difetto a 17 frame, ossia 170 ms per lato. Si ferma prima se
incontra un frame del target sotto `OVERLAP_EDGE_THRESHOLD`. Abbassare questa
soglia non obbliga ad raggiungere il limite temporale; alzare il limite temporale
non permette di saltare un frame sotto soglia.

**Margine e contesto hanno effetti diversi:** il margine esteso viene
separato e conservato nella traccia; il contesto aggiuntivo viene fornito al
modello ma scartato prima del reinserimento. Il fade attenua i bordi dentro
l'intervallo conservato e non ne cambia durata o posizione. Se sul bordo
esiste già audio copiato, lo miscela; se lì c'è silenzio, sfuma verso silenzio.
Per le clip corte, ogni fade è limitato a metà della clip.

`IDENTIFY_SPEAKERS=False` salta le frasi identificative. `IDENTIFY_MODEL` e
`IDENTIFY_LANGUAGE` riguardano solo quelle frasi. `DEVICE` sceglie il loro backend;
`GPU` è invece l'indice della GPU della diarizzazione nativa (0 prima GPU,
1 seconda, -1 CPU). Il separatore usa i propri argomenti in `SEPARATE_COMMAND`.
`HUSH_COMMAND=[]` disattiva il denoising dei tratti esclusivi.

Ogni segmento originale resta incluso. Da ciascun bordo si accettano solo
timeslice consecutivi con probabilità dello speaker almeno pari alla soglia
ridotta, fermandosi al primo valore inferiore o al massimo temporale.
Il massimo è arrotondato per difetto a timeslice interi (150 ms = 15 frame
con cadenza 10 ms). L'estensione si ferma anche ai limiti del file.
Gli overlap troppo brevi non avviano nuove estensioni; i segmenti dello stesso
speaker che si toccano o sovrappongono dopo l'estensione vengono uniti.

VoxLock elabora i margini insieme al segmento; l'audio separato viene reinserito
nelle posizioni originali, conservando il fade sui bordi estesi.
Il numero di chiamate dipende dalla modalità `--separation` descritta sotto.
I criteri per selezionare i campioni vocali restano quelli indicati sopra.

### Margini di tutti i segmenti con un solo speaker

`SINGLE_SPEAKER_EDGE_*` sostituisce `SAME_SPEAKER_EDGE_*`. La regola si applica
prima e dopo ogni segmento pulito, compreso il primo, l'ultimo o l'unico,
indipendentemente dall'identità dello speaker precedente o successivo.
Non richiede che esistano due turni dello stesso speaker e non controlla
l'attività degli altri canali nei margini aggiunti.

| Parametro | Default | Aumentandolo | Diminuendolo |
| --- | --- | --- | --- |
| `SINGLE_SPEAKER_EDGE_THRESHOLD` | `0.15`: probabilità minima del target nei frame aggiunti | Margini più selettivi, che possono fermarsi prima | Recupera anche code deboli, ma può conservare più rumore o altre voci |
| `SINGLE_SPEAKER_EDGE_MAX_MS` | `175 ms per lato`: estensione massima prima e dopo ogni segmento pulito | Permette margini più lunghi, finché la soglia regge | Margini più corti; zero disattiva la regola |

Con passo di 10 ms il limite di 175 ms consente 170 ms effettivi per lato.
Si arresta al primo frame del target sotto soglia, senza saltare buchi, oppure
ai limiti del file. Se i segmenti estesi si incontrano vengono uniti, altrimenti
resta silenzio fra loro. L'audio aggiunto viene copiato dall'originale oppure
passato a Hush se abilitato; la selezione dei campioni vocali resta invariata.

I turni interi destinati a VoxLock mantengono soltanto i margini `OVERLAP_EDGE_*`:
le due estensioni non si sommano alle loro parti localmente esclusive.
Le regioni separate con VoxLock hanno precedenza nel reinserimento.
Gli intervalli aggiunti sono registrati per speaker in `single_speaker_margins`
in `processing.json` (al posto di `same_speaker_margins`).

Aggiornare anche `defaults.json`: le chiavi `SAME_SPEAKER_*` sono state rinominate
`SINGLE_SPEAKER_*`, `REFERENCE_SECONDS` è stato rinominato `MAX_REFERENCE_SECONDS`
e `MIN_REFERENCE_SECONDS` è stato rimosso.

### Una chiamata VoxLock per speaker oppure per intervallo

`--separation none|split|merge` sceglie la strategia. Il default è `merge`, definito
anche da `SEPARATION_MODE` in cima allo script.

- `merge`: concatena in ordine cronologico tutte le clip di overlap dello
  speaker, ciascuna con il proprio contesto, e chiama VoxLock una sola volta.
  Non inserisce le lunghe pause dell'originale. I contesti comuni a due clip
  restano duplicati, per conservare gli stessi input locali della modalità split.
- `split`: chiama VoxLock una volta per ogni intervallo esteso, come prima.
- `none`: diagnostica senza VoxLock. Gli stessi intervalli estesi vengono riempiti
  con l’audio originale, comprese le altre voci; margini e fade restano applicati.
  Non richiede un campione vocale. Gli altri filtri, se abilitati,
  e l’ASR identificativa mantengono le proprie impostazioni.

Le modalità split e merge scartano il contesto dopo la separazione, reinseriscono
soltanto i segmenti previsti nelle posizioni originali e applicano lo stesso
fade. La concatenazione usa un file temporaneo, evitando di tenere tutto in RAM.
Per ogni speaker con overlap separabili, `processing.json` contiene:

- `separation.mode`, `calls`, `input_seconds`, `wall_seconds`;
- `separation.segments`: mappa in campioni, con `source_samples` (intervallo
  originale da conservare), `context_samples` (clip originale fornita al modello),
  `joined_samples` (posizione nella concatenazione usata da merge) e
  `output_extract_samples` (porzione da prelevare dall'output del separatore).

Tutti gli intervalli in campioni sono `[inizio, fine)`, a 16000 Hz. In split,
`output_extract_samples` è relativo al singolo output; in merge è relativo
all'output concatenato. `joined_samples` descrive la concatenazione teorica
anche in split, per facilitare il confronto. Zero chiamate se non ci sono
overlap o manca completamente un campione vocale. In none le chiamate sono
sempre zero, anche con intervalli presenti; `input_seconds` e
`transform_wall_seconds` sono zero. Le operazioni sono marcate
`original_unseparated`. Il contesto e la concatenazione nella mappa sono teorici;
`output_extract_samples` indica direttamente gli indici nell’audio originale.

`wall_seconds` misura l'intera fase per speaker: preparazione della mappa,
concatenazione eventuale, conversioni, processo del separatore e reinserimento.
`transform_wall_seconds` isola la somma delle chiamate a `transform`, incluse
preparazione/conversione della clip, avvio del separatore e lettura dell'output.
Sono tempi trascorsi reali, non tempi di sola inferenza CUDA.
Al livello principale del JSON sono presenti `separation_mode`,
`separation_calls`, `separation_wall_seconds` (somma per speaker) e
`total_wall_seconds` (pipeline fino alla scrittura del report, inclusa l'ASR
identificativa). I tempi per speaker vengono riportati anche nel log CLI.

Per confrontare riutilizzando le stesse probabilità e lo stesso audio:

```bash
python3 experiments/diarization/diarize.py --separation merge audio.mp3 prova-merge
python3 experiments/diarization/diarize.py --separation split \
  --probabilities prova-merge/probabilities.npz audio.mp3 prova-split
```

Confrontare `separation_wall_seconds` e il numero di chiamate, poi ascoltare
le tracce: VoxLock può lavorare diversamente su clip isolate o concatenate,
quindi l'equivalenza del risultato acustico non è presunta. Per misurare anche
il totale della pipeline a parità di condizioni, riusare le probabilità in
entrambe le prove e mantenere identiche le impostazioni ASR e Hush.

Per cercare buchi causati dal separatore, riusare lo stesso NPZ:

```bash
python3 experiments/diarization/diarize.py --separation none \
  --probabilities prova-merge/probabilities.npz audio.mp3 prova-none
```

In alternativa impostare `"SEPARATION_MODE": "none"` in `defaults.json`.
Il default distribuito rimane `merge`. None mantiene le stesse maschere di
selezione e i raccordi: non riempie i buchi attribuibili a soglie, segmentazione
o criteri di copia. Per un confronto con VoxLock, usare uno speaker con un campione
non vuoto: nelle modalità split/merge l'assenza del campione impedisce la
separazione, mentre none può copiare ugualmente l'originale.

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
  Per speaker, `overlaps` elenca i turni interi coinvolti in overlap,
  `simultaneous_activity` i soli intervalli di simultaneità validati e
  `separation_ranges` i turni dopo estensione dei margini e unione;
  `operations` riporta le elaborazioni eseguite e `unresolved` quelle non eseguite.
  I turni in `diarization.json`/RTTM e gli eventi globali di `overlaps.json`
  mantengono i confini originali.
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

## Corrispondenza NPZ e JSON di nemo-diarize

L'adattatore Python e `nemo-diarize --mode chunked --preset v3-offline`
usano la stessa C ABI, audio mono float32 a 16 kHz, blocchi da 10 secondi e
raccolta progressiva delle probabilità. Con lo stesso audio, GGUF, libreria,
preset e dispositivo producono dati corrispondenti:

| NPZ della pipeline | JSON della utility |
| --- | --- |
| `probabilities[i, c]` | `frames[i].probabilities[c]` |
| `seconds_per_frame` | `seconds_per_frame` |
| Tempo del frame: `i * seconds_per_frame` | `frames[i].time` |

Nessuno dei due esportatori applica `ACTIVE` alla matrice. La soglia
`--detect-threshold` della utility riguarda solo la prima rilevazione dei canali;
non taglia o modifica le probabilità. L'uguaglianza numerica bit per bit tra
esecuzioni diverse non è garantita, specialmente cambiando backend o librerie.
La pipeline continua ad accettare NPZ con `--probabilities`, non direttamente JSON.

## Verifiche locali

```bash
python3 -m unittest discover -s experiments/diarization -p 'test_*.py' -v
```

I test ripristinano i valori condivisi di `defaults.json` prima di ogni caso,
indipendentemente da eventuali assegnazioni locali nello script. Le probabilità
sintetiche distinguono attività, incertezza e margini in base a quelle soglie;
i test delle singole regole usano anche parametri espliciti per i casi limite.
Sono verificati i tre posizionamenti degli overlap, le interruzioni multiple e
la ripresa dopo una pausa, in modalità split e merge.
I separatori sono controllati, con conversione ffmpeg reale.
Non misurano qualità di Nemotron/VoxLock né disponibilità CUDA: queste prove
richiedono la workstation e i modelli installati.




