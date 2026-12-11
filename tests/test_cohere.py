import csv
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('cohere', ROOT / 'worker/python_scripts/cohere_process.py')
cohere = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cohere)


class CohereTests(unittest.TestCase):
    def test_exports(self):
        data = {'text': 'Ciao; mondo. Ancora!', 'words': [['Ciao;', .1, .4], ['mondo.', .4, .9], ['Ancora!', 2, 2.5]], 'audio_s': 3}
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / 'result.zip'
            cohere.package_result(data, output)
            with zipfile.ZipFile(output) as archive:
                self.assertEqual(len(archive.namelist()), 5)
                self.assertEqual(json.loads(archive.read('transcript.json')), data)
                self.assertEqual(archive.read('transcript.txt').decode(), data['text'] + '\n')
                self.assertIn('00:00:00,100 --> 00:00:00,900', archive.read('transcript.srt').decode())
                self.assertTrue(archive.read('transcript.vtt').startswith(b'WEBVTT\n'))
                rows = list(csv.reader(io.StringIO(archive.read('words.csv').decode()), delimiter=';'))
                self.assertEqual(rows[1], ['Ciao;', '100', '400'])

    def test_invalid_timestamps(self):
        for words in [[['x', -1, 0]], [['x', 1, .5]], [['x', True, 2]], [['x', float('nan'), 2]], [['x', 2, 3], ['y', 1, 2]]]:
            with self.assertRaises(ValueError):
                cohere.parse_result({'text': 'x', 'words': words})

    def test_silence(self):
        self.assertEqual(cohere.subtitle_cues(cohere.parse_result({'text': '', 'words': []})), [])

    def test_long_subtitles(self):
        cues = cohere.subtitle_cues([('parola', n * .5, n * .5 + .4) for n in range(100)])
        self.assertGreater(len(cues), 5)
        for start, end, text in cues:
            self.assertLessEqual(end - start, 6)
            self.assertLessEqual(len(text.splitlines()), 2)

    def test_launcher(self):
        with tempfile.TemporaryDirectory() as folder:
            binary = Path(folder) / 'mock-cohere'
            binary.write_text('''#!/usr/bin/env python3
import json,sys
assert '--timestamps' in sys.argv
assert sys.argv[sys.argv.index('--transcript-mode')+1]=='clean'
print(json.dumps({'text':'test','words':[['test',0,1]]}))
''')
            binary.chmod(0o700)
            output = Path(folder) / 'result.zip'
            env = dict(os.environ, COHERE_BINARY=str(binary), COHERE_MODEL_ROOT=folder)
            subprocess.run([str(ROOT / 'worker/scripts/cohere_process.sh'), 'input.wav', folder, str(output), json.dumps({'model': 'cohere-transcribe-2.0-nano', 'transcript_mode': 'clean'})], env=env, check=True)
            self.assertTrue(zipfile.is_zipfile(output))
            result = subprocess.run([str(ROOT / 'worker/scripts/cohere_process.sh'), 'input.wav', folder, str(output), '{"model":"../../etc/passwd"}'], env=env, capture_output=True)
            self.assertNotEqual(result.returncode, 0)


if __name__ == '__main__':
    unittest.main()
