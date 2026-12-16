#!/usr/bin/env python3
"""Experimental standalone diarization and reference-guided speaker extraction."""
# ---------------- Parametri da modificare sulla workstation ----------------
from pathlib import Path

# Eseguibile NeMo: usato per scaricare i pesi e per la frase identificativa.
NEMO = str(Path.home() / 'nemo-speech/bin/nemo-speech')

# Libreria C nativa usata per leggere le probabilità della diarizzazione.
# Stringa vuota: cerca libnemo_speech_asr_c.so accanto a NEMO o in ../lib,
# ../lib64. Un percorso esplicito seleziona quella precisa libreria.
NEMO_LIBRARY = ''

# Pesi GGUF della diarizzazione, non del riconoscimento del testo.
# Stringa vuota: scarica Nemotron-3-Diarization e cerca nella cache.
# Specificare il percorso se la cache contiene più GGUF compatibili.
NEMO_GGUF = ''

# Configurazione temporale del diarizzatore V3 per registrazioni già disponibili.
# Non sceglie i pesi e non equivale alla modalità full-attention --offline.
PRESET = 'v3-offline'

# Backend delle sole brevi trascrizioni identificative (es. cuda, cuda:1, cpu).
# Non cambia il backend del separatore, definito in SEPARATE_COMMAND.
DEVICE = 'cuda'

# Dispositivo della diarizzazione nativa: 0 = prima GPU, 1 = seconda, -1 = CPU.
# Il numero è un indice di dispositivo, non un livello di qualità o potenza.
GPU = 0

# Tutte le soglie seguenti sono probabilità tra 0 e 1, non percentuali 0..100.
# "Target" indica lo speaker di cui stiamo costruendo la traccia.
# Ogni frame/timeslice è un intervallo temporale della durata fornita dal modello.

# Probabilità minima del target perché un frame conti come sua attività.
# Due o più speaker sopra questa soglia nello stesso frame creano un candidato
# overlap. Aumentare: attività più selettiva e possibili perdite di parlato.
# Diminuire: più attività/overlap rilevati, anche falsi positivi.
# Vale anche per i tratti esclusivi copiabili; non è la soglia dei campioni.
ACTIVE = 0.60

# Probabilità minima del TARGET per prelevare un frame nel campione vocale.
# Aumentare: campioni più selettivi, ma meno audio disponibile.
# Diminuire: più audio candidato, con maggiore rischio di campioni inaffidabili.
# Si applica insieme a CLEAN_OTHER; deve essere almeno pari ad ACTIVE.
CLEAN_TARGET = 0.80

# Probabilità MASSIMA ammessa per CIASCUNO DEGLI ALTRI speaker:
# - nel campione vocale (insieme a target >= CLEAN_TARGET);
# - nei tratti copiati dall'originale (insieme a target >= ACTIVE).
# Non è la probabilità massima ammessa per il target, né la somma degli altri.
# Diminuire: richiede altri speaker più sicuramente assenti; meno tratti puliti.
# Aumentare: accetta più tratti, con maggior rischio di includere altre voci.
# Deve restare inferiore ad ACTIVE.
CLEAN_OTHER = 0.20

# Durata MINIMA, in SECONDI, dell'evento globale con almeno due speaker attivi
# in frame strettamente consecutivi, prima di estenderne i bordi per speaker.
# Non è la durata minima di ogni singolo speaker coinvolto nell'evento.
# Aumentare: scarta più overlap brevi. Diminuire: ne conserva di più, compresi
# eventuali falsi allarmi. Gli eventi scartati non avviano nuove estensioni.
MIN_OVERLAP_SECONDS = 0.20

# Probabilità MINIMA del solo TARGET richiesta nei frame aggiunti prima/dopo
# un overlap già accettato. Qui non si richiede attività alta degli altri.
# Diminuire: consente di recuperare code vocali più deboli, ma anche più rumore.
# Aumentare: margini più selettivi, che possono fermarsi prima.
# L'espansione si ferma al PRIMO frame sotto soglia: non salta i buchi.
# Intervallo ammesso: 0..ACTIVE. Zero accetta anche frame con probabilità zero,
# ma sempre entro il limite temporale OVERLAP_EDGE_MAX_MS.
OVERLAP_EDGE_THRESHOLD = 0.15

# Estensione MASSIMA in MILLISECONDI, separatamente PRIMA e DOPO ciascun
# intervallo originale dello speaker dentro un overlap accettato.
# 175 significa fino a 175 ms prima + 175 ms dopo, non 175 ms totali.
# Aumentare: permette margini più lunghi, soltanto finché la soglia sopra regge.
# Diminuire: limita il recupero dei bordi. Zero disattiva l'estensione.
# Arrotondato per difetto a frame interi: con passo di 10 ms, 175 ms consentono
# 17 frame, ossia 170 ms effettivi per lato (non 175 ms).
# Un limite inferiore a un frame non aggiunge nulla. Mai oltre i bordi del file.
# L'audio SEPARATO dei margini viene conservato nella traccia finale.
OVERLAP_EDGE_MAX_MS = 175

# Bordi INTERNI tra due turni dello STESSO speaker, senza turni di altri
# speaker nella pausa. Non riguarda i bordi esterni della registrazione e non
# richiede una durata massima della pausa: il centro può restare silenzioso.
# Probabilità MINIMA del target nei frame aggiunti da ciascun bordo interno.
# Diminuire: recupera code più deboli, ma anche più rumore/musica dell'originale.
# Aumentare: si ferma prima. Stop al primo frame sotto soglia, senza saltare buchi.
# Nessuna ulteriore soglia sugli altri: vale l'assenza di turni intermedi (ACTIVE).
SAME_SPEAKER_EDGE_THRESHOLD = 0.15

# MILLISECONDI massimi per ciascun bordo interno: fine del primo turno e
# inizio del successivo. 175 permette fino a 175 ms da CIASCUN lato della pausa.
# Aumentare: può recuperare più audio, solo finché regge la soglia precedente.
# Diminuire: conserva meno margine. Zero disattiva questa regola.
# Arrotondato per difetto a frame interi (175 ms -> 170 ms con passo 10 ms).
# Se i margini si incontrano il tratto è continuo; altrimenti resta silenzio
# al centro. Questi margini sono COPIATI (o trattati con Hush se configurato),
# non isolati con VoxLock. Non modificano i campioni vocali né i turni RTTM.
SAME_SPEAKER_EDGE_MAX_MS = 175

# Modalità predefinita, modificabile dalla CLI con --separation split|merge.
# merge: concatena le clip con il loro contesto e chiama VoxLock una volta per
# speaker; usa una mappa in campioni per reinserire solo gli intervalli previsti.
# split: chiama VoxLock separatamente per ciascun intervallo con contesto.
# I tagli della concatenazione cambiano il contesto/stato del modello: tempi
# e qualità vanno confrontati, non si presume che gli output siano identici.
SEPARATION_MODE = 'merge'

# Durata desiderata del CAMPIONE VOCALE, in SECONDI, non del turno da separare.
# Prende prima il tratto pulito più lungo, poi altri, fino a questo totale.
# Aumentare: campione potenzialmente più lungo, se esistono tratti sufficienti.
# Diminuire: campione più corto. Se il materiale è scarso, non inventa/padda audio.
REFERENCE_SECONDS = 4.0

# Durata MINIMA del CAMPIONE VOCALE, in SECONDI, per autorizzare la separazione.
# Aumentare: più speaker senza campione sufficiente, quindi overlap irrisolti.
# Diminuire: permette campioni più brevi, potenzialmente meno rappresentativi.
# Sotto questo limite gli overlap non vengono isolati e restano segnalati.
# Per una configurazione utile, non superare REFERENCE_SECONDS.
MIN_REFERENCE_SECONDS = 1.0

# SECONDI rimossi da CIASCUN BORDO di ogni tratto pulito candidato al campione.
# 0.05 toglie 50 ms all'inizio e 50 ms alla fine; non riguarda le tracce finali.
# Aumentare: campioni più lontani dai cambi turno, ma meno materiale disponibile;
# i tratti lunghi al massimo due volte questo valore vengono esclusi.
# Diminuire: più materiale, inclusi bordi meno sicuri. Zero non rifila i campioni.
REFERENCE_TRIM_SECONDS = 0.05

# SECONDI di audio originale forniti IN PIÙ al separatore su CIASCUN LATO
# dell'intervallo già esteso con OVERLAP_EDGE_*. Questo contesto è poi SCARTATO.
# Aumentare: più contesto per il modello e più lavoro; non allunga direttamente
# il segmento reinserito nella traccia. Diminuire: meno contesto e lavoro.
# Zero fornisce soltanto il segmento esteso. Limitato ai bordi della registrazione.
CONTEXT_SECONDS = 0.50

# Durata, in SECONDI PER LATO, della dissolvenza DENTRO il segmento reinserito,
# ai suoi bordi già estesi. Non cambia durata o posizione temporale del segmento.
# Aumentare: raccordo più graduale, ma attenuazione più lunga di inizio/fine voce.
# Diminuire: attenuazione più breve, con possibile raccordo più brusco.
# Zero disattiva la dissolvenza; per clip corte è limitata a metà della clip.
# Si miscela con la traccia già presente: se lì c'è silenzio, sfuma verso silenzio.
CROSSFADE_SECONDS = 0.02

# True: produce un indizio testuale per riconoscere ciascuno speaker.
# False: salta queste chiamate ASR, risparmiando tempo; le tracce restano prodotte.
IDENTIFY_SPEAKERS = True

# SECONDI di attività conservata nella traccia dello speaker, presi dall'inizio
# e concatenati in ordine cronologico, saltando gli intervalli esclusi.
# Non sono i primi 5 secondi della registrazione né il campione scelto per VoxLock.
# Aumentare: frase identificativa più lunga e più lavoro ASR. Diminuire: indizio
# più corto e meno contesto. Se il parlato è insufficiente, usa ciò che trova.
IDENTIFY_SECONDS = 5.0

# Modello delle sole frasi identificative: nemotron-asr è il piccolo modello
# da 0.6B; nemotron-transcribe è quello da 30B e richiede molte più risorse.
IDENTIFY_MODEL = 'nemotron-asr'

# Codice lingua per le frasi identificative, es. 'it'; vuoto = default del modello.
LANGUAGE = ''

# Comando del separatore: un elemento per ogni argomento, senza shell.
# {input} = clip con margini e contesto; {reference} = campione dello speaker;
# {output} = WAV separato da scrivere. Il launcher usa il proprio ambiente Python.
# --device e --precision qui valgono per VoxLock, indipendentemente da DEVICE/GPU.
# Per provare un altro separatore sostituire questa lista mantenendo i segnaposto.
SEPARATE_COMMAND = [
    '/opt/whisper-worker/python_scripts/voxlock/voxlock_cli.py',
    '--device', 'cuda', '--precision', 'fp32', '--sample', '{reference}',
    '--out', '{output}', '{input}',
]

# Lista vuota: copia i tratti esclusivi senza denoising aggiuntivo.
# Lista non vuota: esegue Hush sui tratti esclusivi prima di inserirli in traccia.
# Aggiunge elaborazione e può cambiare il segnale; non sostituisce VoxLock sugli
# overlap e non modifica i criteri di selezione dei campioni vocali.
# Esempio: ['conda','run','--no-capture-output','-n','whisp-worker','python',
# '/opt/.../hush_process.py','--input-file','{input}','--output-file','{output}',
# '--lib','/opt/.../libweya_nc.so','--model','/opt/.../model.tar.gz'].
HUSH_COMMAND = []
# ----------------------------------------------------------------------
import argparse
import json
import logging
import os
import shutil
import subprocess
import sys
import tempfile
import time
import wave
import numpy as np

# Frequenza comune in CAMPIONI AL SECONDO (Hz), non durata o numero di frame.
# Deve restare a 16000: anche l'adattatore NeMo assume input raw a 16 kHz.
# Cambiarla richiede adattare entrambi gli script; non è una manopola di qualità.
RATE = 16000
LOG = logging.getLogger('diarization')


def run(command, capture=False):
    """Log command and stream diagnostics to terminal and pipeline.log."""
    LOG.info('CMD %s', ' '.join(map(str, command)))
    lines = []
    with subprocess.Popen(list(map(str, command)), stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, text=True, errors='replace') as p:
        for line in p.stdout:
            LOG.info('  %s', line.rstrip())
            lines.append(line)
        if p.wait():
            raise RuntimeError(f'Command failed ({p.returncode}): {command[0]}')
    return ''.join(lines) if capture else None


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2)+'\n')


def spans(mask, step, limit):
    """Convert consecutive true frames to half-open intervals, clipped to audio."""
    changes = np.diff(np.r_[False, mask, False].astype(np.int8))
    return [(a*step, min(b*step, limit)) for a,b in
            zip(np.flatnonzero(changes == 1), np.flatnonzero(changes == -1)) if a*step < limit]


def indices(a, b, length):
    return max(0, min(length, round(a*RATE))), max(0, min(length, round(b*RATE)))


def extend_overlap_edges(core, probabilities, step, threshold, max_ms):
    """Keep every core frame and grow each edge through consecutive target frames.

    The budget is per original edge, rounded down to whole native timeslices.
    Stop at the first probability below threshold; never jump across a gap.
    Union of grown intervals merges touching/overlapping ranges before VoxLock.
    """
    extended = core.copy()
    budget = int(np.floor(max_ms / (1000*step) + 1e-9))
    if not budget or not core.any(): return extended
    changes = np.diff(np.r_[False, core, False].astype(np.int8))
    for start, end in zip(np.flatnonzero(changes == 1), np.flatnonzero(changes == -1)):
        left, right = int(start), int(end)
        while left > max(0, start-budget) and probabilities[left-1] >= threshold:
            left -= 1
        while right < min(len(core), end+budget) and probabilities[right] >= threshold:
            right += 1
        extended[left:right] = True
    return extended


def same_speaker_edges(active, probabilities, speaker, step, threshold, max_ms):
    """Estende solo i bordi affacciati su una pausa tra turni dello stesso speaker.

    La presenza di qualunque frame ACTIVE di un altro speaker nella pausa
    impedisce entrambe le estensioni. Nessun limite alla durata della pausa.
    Si analizzano i turni originali, non quelli già estesi, evitando propagazioni.
    """
    extra = np.zeros(len(active), dtype=bool)
    budget = int(np.floor(max_ms / (1000*step) + 1e-9))
    if not budget: return extra
    changes = np.diff(np.r_[False, active[:,speaker], False].astype(np.int8))
    starts, ends = np.flatnonzero(changes == 1), np.flatnonzero(changes == -1)
    other = np.any(np.delete(active, speaker, axis=1), axis=1)
    for left, right in zip(ends[:-1], starts[1:]):
        if other[left:right].any(): continue
        i = left
        while i < min(right, left+budget) and probabilities[i] >= threshold:
            extra[i] = True
            i += 1
        i = right-1
        while i >= max(left, right-budget) and probabilities[i] >= threshold:
            extra[i] = True
            i -= 1
    return extra


def separate_ranges(audio, track, ranges, reference, work, name, mode):
    """Separa in una chiamata per speaker oppure una per intervallo.

    Ogni clip include il suo contesto originale, anche se duplica quello di
    un'altra clip. In merge si concatenano le clip in ordine cronologico senza
    riempire le pause originali. Gli offset interi indicano esattamente dove
    prelevare il risultato; il contesto viene scartato prima del reinserimento.
    """
    if mode not in ('split', 'merge'): raise ValueError('Invalid separation mode')
    begin_all = time.perf_counter()
    plans, offset = [], 0
    for a,b in ranges:
        start,end = indices(a,b,len(audio))
        lo,hi = indices(max(0,a-CONTEXT_SECONDS),min(len(audio)/RATE,b+CONTEXT_SECONDS),len(audio))
        plans.append({'start':a,'end':b,'source_samples':[start,end],
                      'context_samples':[lo,hi],'joined_samples':[offset,offset+hi-lo]})
        offset += hi-lo
    calls, elapsed = 0, 0.0

    def process(data, suffix):
        nonlocal calls, elapsed
        begin = time.perf_counter()
        result = transform(SEPARATE_COMMAND,data,reference,work,suffix)
        elapsed += time.perf_counter()-begin
        calls += 1
        return result

    merged_input = merged_output = None
    if plans and mode == 'merge':
        # File-backed array: avoid concatenating long audio in RAM.
        merged_input = np.memmap(work/(name+'-joined.f32'),dtype='<f4',mode='w+',shape=(offset,))
        for plan in plans:
            lo,hi = plan['context_samples']; x,y = plan['joined_samples']
            merged_input[x:y] = audio[lo:hi]
        merged_input.flush()
        merged_output = process(merged_input,name+'-merged')
    operations = []
    for n,plan in enumerate(plans):
        start,end = plan['source_samples']; lo,hi = plan['context_samples']
        if mode == 'merge':
            base = plan['joined_samples'][0]
            excerpt = np.array(merged_output[base+start-lo:base+end-lo])
            plan['output_extract_samples'] = [base+start-lo,base+end-lo]
        else:
            data = process(audio[lo:hi],f'{name}-overlap-{n}')
            excerpt = np.array(data[start-lo:end-lo])
            plan['output_extract_samples'] = [start-lo,end-lo]
        if len(excerpt) != end-start: raise RuntimeError('Invalid separator extraction offsets')
        fade = min(round(CROSSFADE_SECONDS*RATE),len(excerpt)//2)
        weight = np.ones(len(excerpt),dtype=np.float32)
        if fade:
            weight[:fade] = np.linspace(0,1,fade)
            weight[-fade:] = np.linspace(1,0,fade)
        track[start:end] = track[start:end]*(1-weight)+excerpt*weight
        operations.append({'start':plan['start'],'end':plan['end'],'method':'separated',
                           'context':[lo/RATE,hi/RATE]})
    stats = {'mode':mode,'calls':calls,'input_seconds':offset/RATE,
             'wall_seconds':time.perf_counter()-begin_all,'transform_wall_seconds':elapsed,'segments':plans}
    LOG.info('%s separation=%s calls=%d input=%.3fs wall=%.3fs (includes conversion/IO)',
             name,mode,calls,offset/RATE,stats['wall_seconds'])
    return operations, stats


def write_wav(path, data):
    """Write PCM16 WAV in chunks, without duplicating long recordings in memory."""
    with wave.open(str(path), 'wb') as w:
        w.setparams((1, 2, RATE, 0, 'NONE', 'not compressed'))
        for start in range(0, len(data), RATE*60):
            block = np.asarray(data[start:start+RATE*60])
            if not np.isfinite(block).all(): raise RuntimeError('Non-finite audio samples')
            w.writeframes((np.clip(block, -1, 1)*32767).astype('<i2').tobytes())


def read_audio(path, raw_path):
    run(['ffmpeg','-nostdin','-hide_banner','-loglevel','error','-y','-i',path,
         '-vn','-ac','1','-ar',RATE,'-f','f32le',raw_path])
    if not raw_path.stat().st_size: raise RuntimeError('Empty decoded audio')
    return np.memmap(raw_path, dtype='<f4', mode='r')


def gather(audio, intervals, seconds):
    """Concatenate up to seconds of actual activity; retain exact source ranges."""
    blocks, provenance, remaining = [], [], round(seconds*RATE)
    for a,b in intervals:
        start,end = indices(a,b,len(audio)); end = min(end,start+remaining)
        if end <= start: continue
        blocks.append(np.array(audio[start:end])); provenance.append([start/RATE,end/RATE])
        remaining -= end-start
        if remaining <= 0: break
    return np.concatenate(blocks) if blocks else np.empty(0,dtype=np.float32), provenance


def discover():
    """Find the native shared library and V3 weights, failing on ambiguity."""
    binary = Path(shutil.which(NEMO) or NEMO).expanduser().resolve()
    root = binary.parent.parent
    if NEMO_LIBRARY: library = Path(NEMO_LIBRARY).expanduser().resolve()
    else:
        candidates = sorted(set(p.resolve() for d in (binary.parent,root/'lib',root/'lib64')
                                for p in d.glob('libnemo_speech_asr_c.so*')))
        if len(candidates) != 1:
            raise RuntimeError('Set NEMO_LIBRARY to libnemo_speech_asr_c.so from the CUDA archive/build.')
        library = candidates[0]
    if not library.is_file(): raise RuntimeError(f'Native library not found: {library}')
    if NEMO_GGUF: model = Path(NEMO_GGUF).expanduser().resolve()
    else:
        run([NEMO,'pull','nemotron-3-diarization'])
        cache = Path(os.environ.get('NEMO_SPEECH_MODEL_DIR') or
                     str(Path(os.environ.get('XDG_CACHE_HOME',Path.home()/'.cache'))/'nemo-speech/models'))
        candidates = [p for p in cache.rglob('*.gguf') if 'nemotron' in str(p).lower() and 'diar' in str(p).lower()]
        if len(candidates) != 1:
            raise RuntimeError('Set NEMO_GGUF to the desired Nemotron-3-Diarization GGUF (discovery ambiguous or empty).')
        model = candidates[0]
    if not model.is_file(): raise RuntimeError(f'Model not found: {model}')
    return library, model


def transform(command, data, reference, work, name):
    """Execute a separator/denoiser, requiring identical output sample count.

    No guessed trimming or padding: a mismatched model output needs investigation.
    """
    inp, out = work/(name+'-in.wav'), work/(name+'-out.wav')
    temp = work/(name+'-pcm16.wav')
    write_wav(temp,data)
    run(['ffmpeg','-nostdin','-hide_banner','-loglevel','error','-y','-i',temp,'-c:a','pcm_f32le',inp])
    tokens = [t.format(input=str(inp),output=str(out),reference=str(reference)) for t in command]
    run(tokens)
    processed = read_audio(out,work/(name+'-out.f32'))
    if len(processed) != len(data):
        raise RuntimeError(f'{name}: output length {len(processed)} differs from input {len(data)}')
    return processed


def pipeline(source, dest, supplied=None, separation=SEPARATION_MODE):
    """Normalize, diarize, classify intervals, extract references and render tracks."""
    pipeline_begin = time.perf_counter()
    if separation not in ('split','merge'): raise ValueError('Invalid separation mode')
    work = dest/'work'; work.mkdir(); (dest/'references').mkdir(); (dest/'introductions').mkdir()
    audio = read_audio(source,work/'source.f32'); length = len(audio); duration = length/RATE
    probability_path = dest/'probabilities.npz'
    if supplied:
        shutil.copyfile(supplied,probability_path)
        LOG.warning('Reusing supplied probabilities: verify they belong to this exact audio.')
    else:
        library, model = discover()
        run([sys.executable,Path(__file__).with_name('nemo_probabilities.py'),
             '--library',library,'--model',model,'--pcm',work/'source.f32',
             '--output',probability_path,'--gpu',GPU,'--preset',PRESET])
    with np.load(probability_path, allow_pickle=False) as archive:
        p = archive['probabilities']; step = float(archive['seconds_per_frame'])
    if p.ndim != 2 or p.shape[1] < 1 or not 0 < step <= .1 or not np.isfinite(p).all() or np.any((p<0)|(p>1)):
        raise RuntimeError('Invalid probability matrix/cadence')
    if abs(len(p)*step-duration) > max(.25,2*step):
        raise RuntimeError('Probability duration does not match normalized audio')
    active = p >= ACTIVE
    overlap_raw = np.sum(active,axis=1) >= 2
    overlap = np.zeros(len(p),dtype=bool)
    overlap_intervals = []
    for a,b in spans(overlap_raw,step,duration):
        if b-a+1e-9 >= MIN_OVERLAP_SECONDS:
            overlap[round(a/step):min(len(p),round(b/step))] = True
            overlap_intervals.append({'start':a,'end':b})
    reports, turns = [], []
    rttm = []
    for speaker in range(p.shape[1]):
        activity = active[:,speaker]
        if not activity.any(): continue
        sid = speaker+1; name = f'speaker_{sid:02d}'
        others = np.max(np.delete(p,speaker,axis=1),axis=1) if p.shape[1]>1 else np.zeros(len(p))
        exclusive = activity & (others <= CLEAN_OTHER)
        clean = (p[:,speaker]>=CLEAN_TARGET) & (others<=CLEAN_OTHER)
        same_edges = same_speaker_edges(active,p[:,speaker],speaker,step,
                                       SAME_SPEAKER_EDGE_THRESHOLD,SAME_SPEAKER_EDGE_MAX_MS)
        copy_mask = exclusive | same_edges
        exclusive_ranges = spans(copy_mask,step,duration)
        all_ranges = spans(activity,step,duration)
        overlap_core = activity & overlap
        core_ranges = spans(overlap_core,step,duration)
        separation_mask = extend_overlap_edges(overlap_core, p[:,speaker], step,
                                              OVERLAP_EDGE_THRESHOLD, OVERLAP_EDGE_MAX_MS)
        separation_ranges = spans(separation_mask,step,duration)
        candidates = [(a+REFERENCE_TRIM_SECONDS,b-REFERENCE_TRIM_SECONDS)
                      for a,b in spans(clean,step,duration) if b-a>2*REFERENCE_TRIM_SECONDS]
        candidates.sort(key=lambda t: t[1]-t[0], reverse=True)
        reference, provenance = gather(audio,candidates,REFERENCE_SECONDS)
        refpath = dest/'references'/(name+'.wav')
        if separation_ranges and len(reference): write_wav(refpath,reference)
        LOG.info('%s: %d turns, %d overlaps -> %d extended ranges, reference %.2f s',
                 name,len(all_ranges),len(core_ranges),len(separation_ranges),len(reference)/RATE)
        track = np.memmap(work/(name+'.f32'), dtype='<f4',mode='w+',shape=(length,)); track[:] = 0
        operations=[]
        for n,(a,b) in enumerate(exclusive_ranges):
            start,end = indices(a,b,length)
            if end<=start: continue
            data=audio[start:end]
            if HUSH_COMMAND: data=transform(HUSH_COMMAND,data,'',work,f'{name}-clean-{n}')
            track[start:end]=data
            operations.append({'start':a,'end':b,'method':'hush' if HUSH_COMMAND else 'original'})
        unresolved=[]
        separation_stats={'mode':separation,'calls':0,'input_seconds':0.0,'wall_seconds':0.0,'transform_wall_seconds':0.0,'segments':[]}
        if len(reference)<MIN_REFERENCE_SECONDS*RATE:
            unresolved=[{'start':a,'end':b,'reason':'insufficient_clean_reference'} for a,b in separation_ranges]
        else:
            separated_operations,separation_stats=separate_ranges(
                audio,track,separation_ranges,refpath,work,name,separation)
            operations.extend(separated_operations)
        # Accepted margins contain separated audio too. Other uncertain activity
        # remains silent; rejected short overlaps never seed their own extension.
        resolved = copy_mask | (separation_mask if len(reference)>=MIN_REFERENCE_SECONDS*RATE else False)
        uncertain = spans(activity & ~resolved,step,duration)
        report={'speaker':sid,'file':name+'.wav','activity':all_ranges,'reference':provenance,
                'reference_seconds':len(reference)/RATE,'overlaps':core_ranges,
                'separation_ranges':separation_ranges,
                'same_speaker_margins':spans(same_edges,step,duration),
                'separation':separation_stats,
                'unresolved':unresolved,'uncertain_silenced':uncertain,'operations':operations}
        write_wav(dest/(name+'.wav'),track)
        intro, intro_ranges=gather(track,spans(resolved,step,duration),IDENTIFY_SECONDS)
        report['introduction_source']=intro_ranges
        report['introduction_from_extracted_track']=True
        if IDENTIFY_SPEAKERS and len(intro):
            clip=dest/'introductions'/(name+'.wav'); text=dest/'introductions'/(name+'.txt')
            write_wav(clip,intro)
            try:
                cmd=[NEMO,'transcribe',clip,'--model',IDENTIFY_MODEL,'--device',DEVICE,'--format','text','--output',text]
                if LANGUAGE: cmd+=['--language',LANGUAGE]
                run(cmd); report['starts_saying']=text.read_text().strip()
            except Exception as e:
                report['introduction_error']=str(e); LOG.warning('Caption unavailable: %s',e)
        del track
        reports.append(report)
        for a,b in all_ranges:
            turns.append({'start':a,'end':b,'speaker':sid})
            rttm.append((a,f'SPEAKER recording 1 {a:.3f} {b-a:.3f} <NA> <NA> speaker_{sid} <NA> <NA>'))
    (dest/'diarization.rttm').write_text(''.join(line+'\n' for _,line in sorted(rttm)))
    write_json(dest/'diarization.json',{'segments':sorted(turns,key=lambda t:t['start'])})
    write_json(dest/'overlaps.json',overlap_intervals)
    settings={k:v for k,v in globals().items() if k.isupper() and isinstance(v,(str,int,float,bool,list))}
    write_json(dest/'processing.json',{'source':str(source),'duration':duration,'sample_rate':RATE,
               'sample_count':length,'frame_step':step,'parameters':settings,'separation_mode':separation,
               'total_wall_seconds':time.perf_counter()-pipeline_begin,
               'separation_wall_seconds':sum(r['separation']['wall_seconds'] for r in reports),
               'separation_calls':sum(r['separation']['calls'] for r in reports),'speakers':reports})
    lines=['DIARIZZAZIONE SPERIMENTALE',f'Originale: {source.name}',f'Durata: {duration:.3f} secondi.',
           'Audio mono PCM16 a 16000 Hz, con durata e posizione temporale comuni.',
           'Tratti esclusivi copiati dall’originale; sovrapposizioni isolate con campione vocale.',
           'Bordi interni estesi tra turni dello stesso speaker senza turni intermedi di altri.',
           f'Modalità separazione: {separation}. Tempi e mappa dei segmenti in processing.json.',
           'I tratti incerti o non separabili sono silenziati e descritti in processing.json.',
           'Le soglie sono sperimentali: verificare ascoltando anche l’originale.',
           '', 'TRASCRIZIONE: usare WhisperX o un altro ASR con VAD abilitato.',
           'Evitare Whisper standard senza VAD: i lunghi silenzi possono causare allucinazioni.',
           'Conservare i timestamp originali; se si tagliano le clip, riapplicarne gli offset.',
           '', 'SPEAKER (le frasi sono indizi automatici, non identificazioni certe):']
    for r in reports:
        lines.append(f"Speaker {r['speaker']}: {r.get('starts_saying','frase iniziale non disponibile')}")
        if r['uncertain_silenced']: lines.append('  Attenzione: alcuni intervalli di attività sono stati silenziati.')
    (dest/'README.txt').write_text('\n'.join(lines)+'\n')
    shutil.rmtree(work)
    LOG.info('Complete: %d speakers, %d overlaps',len(reports),len(overlap_intervals))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('audio',type=Path); parser.add_argument('destination',type=Path)
    parser.add_argument('-f','--force',action='store_true',help='Replace an existing output directory after success')
    parser.add_argument('--probabilities',type=Path,help='Reuse a probabilities.npz from the same audio')
    parser.add_argument('--separation',choices=('split','merge'),default=SEPARATION_MODE,
                        help='merge: one separator call per speaker (default); split: one per interval')
    args=parser.parse_args(); source=args.audio.expanduser().resolve()
    dest=args.destination.expanduser().absolute()
    if not source.is_file(): parser.error('Input audio not found')
    if dest.is_symlink(): parser.error('Output must not be a symlink')
    dest=dest.resolve()
    if dest in (Path('/'),Path.home()) or dest==Path.cwd() or dest in Path.cwd().parents or dest==source or dest in source.parents:
        parser.error('Unsafe output directory (contains input, working directory or home)')
    if args.probabilities and (dest==args.probabilities.resolve() or dest in args.probabilities.resolve().parents):
        parser.error('Probability input must be outside the output directory')
    if dest.exists() and (not args.force or not dest.is_dir()): parser.error('Output exists: choose another directory or use -f')
    if not 0<=CLEAN_OTHER<ACTIVE<=CLEAN_TARGET<=1: parser.error('Invalid probability thresholds')
    if not np.isfinite(OVERLAP_EDGE_THRESHOLD) or not 0<=OVERLAP_EDGE_THRESHOLD<=ACTIVE:
        parser.error('OVERLAP_EDGE_THRESHOLD must be between 0 and ACTIVE')
    if not np.isfinite(OVERLAP_EDGE_MAX_MS) or OVERLAP_EDGE_MAX_MS<0:
        parser.error('OVERLAP_EDGE_MAX_MS must be finite and nonnegative')
    if not np.isfinite(SAME_SPEAKER_EDGE_THRESHOLD) or not 0<=SAME_SPEAKER_EDGE_THRESHOLD<=ACTIVE:
        parser.error('SAME_SPEAKER_EDGE_THRESHOLD must be between 0 and ACTIVE')
    if not np.isfinite(SAME_SPEAKER_EDGE_MAX_MS) or SAME_SPEAKER_EDGE_MAX_MS<0:
        parser.error('SAME_SPEAKER_EDGE_MAX_MS must be finite and nonnegative')
    dest.parent.mkdir(parents=True,exist_ok=True)
    stage=Path(tempfile.mkdtemp(prefix=dest.name+'.in-progress-',dir=dest.parent))
    logging.basicConfig(level=logging.INFO,format='%(asctime)s %(levelname)s %(message)s',
                        handlers=[logging.StreamHandler(),logging.FileHandler(stage/'pipeline.log')])
    try:
        pipeline(source,stage,args.probabilities,args.separation)
        if dest.exists():
            backup=Path(tempfile.mkdtemp(prefix=dest.name+'.old-',dir=dest.parent)); backup.rmdir()
            dest.rename(backup)
            try: stage.rename(dest)
            except BaseException: backup.rename(dest); raise
            shutil.rmtree(backup)
        else: stage.rename(dest)
        LOG.info('Results: %s',dest)
    except Exception:
        LOG.exception('Failed; intermediate files and logs retained at %s',stage)
        return 1
    return 0


if __name__=='__main__':
    sys.exit(main())



