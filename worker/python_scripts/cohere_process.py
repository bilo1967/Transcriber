#!/usr/bin/env python3
"""Run cohere-asr.c and export its word timestamps without changing the raw JSON."""
import csv
import io
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import textwrap
import zipfile

MODELS = {'cohere-transcribe-2.0', 'cohere-transcribe-2.0-nano'}


def parse_result(data):
    if not isinstance(data, dict) or not isinstance(data.get('text'), str) or not isinstance(data.get('words'), list):
        raise ValueError('Cohere output must contain text and word timestamps')
    words = []
    previous = -1
    for word in data['words']:
        if not isinstance(word, list) or len(word) != 3 or not isinstance(word[0], str):
            raise ValueError('Invalid word triple')
        label, start, end = word
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in (start, end)):
            raise ValueError('Invalid word timestamp')
        if start < 0 or end < start or start < previous:
            raise ValueError('Unordered word timestamp')
        previous = start
        if label.strip():
            words.append((label.strip(), start, end))
    return words


def subtitle_cues(words, compact=False):
    cues, current = [], []
    joiner = '' if compact else ' '
    for word in words:
        if current and (word[1] - current[-1][2] > .8 or word[2] - current[0][1] > 6 or
                        len(joiner.join(w[0] for w in current + [word])) > 84):
            cues.append(current)
            current = []
        current.append(word)
        if word[0].endswith(('.', '?', '!', '。', '？', '！')):
            cues.append(current)
            current = []
    if current:
        cues.append(current)
    result = []
    previous_end = 0
    for cue in cues:
        start = max(previous_end, cue[0][1])
        end = max(start + .001, max(w[2] for w in cue))
        result.append((start, end, '\n'.join(textwrap.wrap(joiner.join(w[0] for w in cue), width=42))))
        previous_end = end
    return result


def timestamp(seconds, separator):
    ms = round(seconds * 1000)
    hours, ms = divmod(ms, 3600000)
    minutes, ms = divmod(ms, 60000)
    seconds, ms = divmod(ms, 1000)
    return f'{hours:02}:{minutes:02}:{seconds:02}{separator}{ms:03}'


def package_result(data, output, language=''):
    words = parse_result(data)
    cues = subtitle_cues(words, language.lower() in {'ja', 'zh', 'japanese', 'chinese'})
    srt, vtt = [], ['WEBVTT\n']
    for i, (start, end, text) in enumerate(cues, 1):
        srt.append(f'{i}\n{timestamp(start, ",")} --> {timestamp(end, ",")}\n{text}\n')
        vtt.append(f'{timestamp(start, ".")} --> {timestamp(end, ".")}\n{text}\n')
    table = io.StringIO(newline='')
    writer = csv.writer(table, delimiter=';')
    writer.writerow(['word', 'start_ms', 'end_ms'])
    writer.writerows((word, round(start * 1000), round(end * 1000)) for word, start, end in words)
    temporary = str(output) + '.tmp'
    try:
        with zipfile.ZipFile(temporary, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr('transcript.json', json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + '\n')
            archive.writestr('transcript.txt', data['text'] + '\n')
            archive.writestr('transcript.srt', '\n'.join(srt))
            archive.writestr('transcript.vtt', '\n'.join(vtt))
            archive.writestr('words.csv', table.getvalue())
        os.replace(temporary, output)
    finally:
        Path(temporary).unlink(missing_ok=True)


def main(argv):
    if len(argv) != 4:
        raise ValueError('Usage: INPUT WORKDIR OUTPUT OPTIONS_JSON')
    source, workdir, output, raw = argv
    options = json.loads(raw)
    model = options.get('model', 'cohere-transcribe-2.0')
    mode = options.get('transcript_mode', 'verbatim')
    if model not in MODELS or mode not in {'verbatim', 'clean'}:
        raise ValueError('Unsupported Cohere model or transcript mode')
    binary = os.environ.get('COHERE_BINARY', '/opt/whisper-worker/bin/cohere_asr_cuda')
    model_root = Path(os.environ.get('COHERE_MODEL_ROOT', '/opt/whisper-worker/models'))
    command = [binary, '-d', str(model_root / model), '-i', source, '--timestamps', '--transcript-mode', mode]
    language = options.get('language', '')
    if language:
        command += ['--language', language]
    if 'parallel_chunks' in options:
        parallel = options['parallel_chunks']
        if isinstance(parallel, bool) or not isinstance(parallel, int) or not 1 <= parallel <= 64:
            raise ValueError('Invalid parallel_chunks')
        command += ['-P', str(parallel)]
    result = Path(workdir) / 'cohere-raw.json'
    with result.open('wb') as stdout:
        subprocess.run(command, stdout=stdout, check=True)
    if result.stat().st_size > 64 * 1024 * 1024:
        raise ValueError('Cohere JSON output exceeds 64 MiB')
    with result.open(encoding='utf-8') as stream:
        data = json.load(stream)
    package_result(data, output, language)


if __name__ == '__main__':
    try:
        main(sys.argv[1:])
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        print(f'Cohere: {error}', file=sys.stderr)
        sys.exit(1)
