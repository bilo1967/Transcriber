#!/usr/bin/env python3
"""Experimental standalone diarization and reference-guided speaker extraction."""
# ---------------- Parameters to edit on the workstation ----------------
from pathlib import Path
NEMO = str(Path.home() / 'nemo-speech/bin/nemo-speech')
# Release archives usually carry the native library alongside bin/ or in lib/.
NEMO_LIBRARY = ''                 # Empty: discover relative to NEMO.
NEMO_GGUF = ''                    # Empty: pull and discover the V3 GGUF in cache.
PRESET = 'v3-offline'
DEVICE = 'cuda'
GPU = 0                          # -1 for CPU native diarization.
ACTIVE = 0.60                    # Activity threshold, independently per speaker.
CLEAN_TARGET = 0.80              # Reference: target must exceed this value.
CLEAN_OTHER = 0.20               # Reference/copy: every other speaker below this.
MIN_OVERLAP_SECONDS = 0.20        # Strictly consecutive multi-speaker frames.
OVERLAP_EDGE_THRESHOLD = 0.30     # Target probability accepted at overlap edges.
OVERLAP_EDGE_MAX_MS = 150         # Maximum extension per side; 0 disables it.
REFERENCE_SECONDS = 4.0
MIN_REFERENCE_SECONDS = 1.0       # Below this, do not attempt extraction.
REFERENCE_TRIM_SECONDS = 0.10     # Avoid uncertain edges of clean clips.
CONTEXT_SECONDS = 0.50           # Extra separator context outside retained edges.
CROSSFADE_SECONDS = 0.01          # Fade at extended edges, preserving timing.
IDENTIFY_SPEAKERS = True
IDENTIFY_SECONDS = 5.0
IDENTIFY_MODEL = 'nemotron-asr'   # Small 0.6B ASR; never nemotron-transcribe.
LANGUAGE = ''                    # E.g. 'it'; empty = model default.
# Tokens are executed directly, never through a shell. Replace this list for
# another separator. The launcher must run in its own installed environment.
SEPARATE_COMMAND = [
    '/opt/whisper-worker/python_scripts/voxlock/voxlock_cli.py',
    '--device', 'cuda', '--precision', 'fp32', '--sample', '{reference}',
    '--out', '{output}', '{input}',
]
# Optional Hush on exclusive clips. Set e.g. ['conda','run','--no-capture-output',
# '-n','whisp-worker','python','/opt/.../hush_process.py','--input-file','{input}',
# '--output-file','{output}','--lib','/opt/.../libweya_nc.so','--model','/opt/.../model.tar.gz'].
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
import wave
import numpy as np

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


def pipeline(source, dest, supplied=None):
    """Normalize, diarize, classify intervals, extract references and render tracks."""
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
        exclusive_ranges = spans(exclusive,step,duration)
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
        for n,(a,b) in enumerate(separation_ranges):
            if len(reference)<MIN_REFERENCE_SECONDS*RATE:
                unresolved.append({'start':a,'end':b,'reason':'insufficient_clean_reference'}); continue
            lo,hi=indices(max(0,a-CONTEXT_SECONDS),min(duration,b+CONTEXT_SECONDS),length)
            data=transform(SEPARATE_COMMAND,audio[lo:hi],refpath,work,f'{name}-overlap-{n}')
            start,end=indices(a,b,length); excerpt=np.array(data[start-lo:end-lo])
            fade=min(round(CROSSFADE_SECONDS*RATE),len(excerpt)//2)
            weight=np.ones(len(excerpt),dtype=np.float32)
            if fade: weight[:fade]=np.linspace(0,1,fade); weight[-fade:]=np.linspace(1,0,fade)
            track[start:end]=track[start:end]*(1-weight)+excerpt*weight
            operations.append({'start':a,'end':b,'method':'separated','context':[lo/RATE,hi/RATE]})
        # Accepted margins contain separated audio too. Other uncertain activity
        # remains silent; rejected short overlaps never seed their own extension.
        resolved = exclusive | (separation_mask if len(reference)>=MIN_REFERENCE_SECONDS*RATE else False)
        uncertain = spans(activity & ~resolved,step,duration)
        report={'speaker':sid,'file':name+'.wav','activity':all_ranges,'reference':provenance,
                'reference_seconds':len(reference)/RATE,'overlaps':core_ranges,
                'separation_ranges':separation_ranges,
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
               'sample_count':length,'frame_step':step,'parameters':settings,'speakers':reports})
    lines=['DIARIZZAZIONE SPERIMENTALE',f'Originale: {source.name}',f'Durata: {duration:.3f} secondi.',
           'Audio mono PCM16 a 16000 Hz, con durata e posizione temporale comuni.',
           'Tratti esclusivi copiati dall’originale; sovrapposizioni isolate con campione vocale.',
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
    dest.parent.mkdir(parents=True,exist_ok=True)
    stage=Path(tempfile.mkdtemp(prefix=dest.name+'.in-progress-',dir=dest.parent))
    logging.basicConfig(level=logging.INFO,format='%(asctime)s %(levelname)s %(message)s',
                        handlers=[logging.StreamHandler(),logging.FileHandler(stage/'pipeline.log')])
    try:
        pipeline(source,stage,args.probabilities)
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


