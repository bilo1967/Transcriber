"""Exercise the PHP upload endpoint over HTTP, including real ZipArchive uploads."""
import io
import json
from pathlib import Path
import shutil
import socket
import sqlite3
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
import uuid
import wave
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def main():
    with tempfile.TemporaryDirectory() as temporary:
        folder = Path(temporary)
        web = folder / 'web'
        web.mkdir()
        for name in ('lib', 'config'):
            shutil.copytree(ROOT / 'webroot' / name, web / name)
        (web / 'api').mkdir()
        shutil.copy(ROOT / 'webroot/api/upload.php', web / 'api/upload.php')
        (web / 'lib/common.php').write_text('<?php\n')
        data = folder / 'data'
        data.mkdir()
        sessions = folder / 'sessions'
        sessions.mkdir()
        (web / 'config.inc.php').write_text('''<?php
$CONFIG = ['DATA_DIR' => getenv('TEST_DATA')];
function getDB() { return new SQLite3(getenv('TEST_DATA') . '/test.db'); }
function verifyCsrfToken() { if (($_SERVER['HTTP_X_CSRF_TOKEN'] ?? '') !== 'token') { http_response_code(403); exit; } }
''')
        db = sqlite3.connect(data / 'test.db')
        db.execute('CREATE TABLE tasks (id TEXT, user_id TEXT, task_type TEXT, task_options TEXT, filename TEXT, original_name TEXT, status TEXT, created_at INTEGER, duration REAL, file_size INTEGER)')
        db.commit()
        import os
        env = dict(os.environ, TEST_DATA=str(data))
        subprocess.run(['php', '-d', f'session.save_path={sessions}', '-r', "session_id('testsession');session_start();$_SESSION['user']='tester';session_write_close();"], check=True, env=env)
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
        server = subprocess.Popen(['php', '-d', f'session.save_path={sessions}', '-S', f'127.0.0.1:{port}', '-t', str(web)], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            for _ in range(100):
                try:
                    with socket.create_connection(('127.0.0.1', port), timeout=.2):
                        break
                except OSError:
                    time.sleep(.05)
            audio = io.BytesIO()
            with wave.open(audio, 'wb') as wav:
                wav.setnchannels(1)
                wav.setsampwidth(2)
                wav.setframerate(16000)
                wav.writeframes(bytes(32000))

            def upload(options, model='cohere-transcribe-2.0', reference=False, task='transcription'):
                boundary = 'boundary' + uuid.uuid4().hex
                body = bytearray()
                fields = {'task_type': task, 'task_options': json.dumps(options), 'original_name': 'original.mp4'}
                if model is not None:
                    fields['transcription_model_id'] = model
                for name, value in fields.items():
                    body.extend(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode())
                for name in (['file', 'voice_reference'] if reference else ['file']):
                    body.extend(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"; filename="input.wav"\r\nContent-Type: audio/wav\r\n\r\n'.encode())
                    body.extend(audio.getvalue())
                    body.extend(b'\r\n')
                body.extend(f'--{boundary}--\r\n'.encode())
                request = urllib.request.Request(f'http://127.0.0.1:{port}/api/upload.php', data=body, headers={'Cookie': 'PHPSESSID=testsession', 'X-CSRF-Token': 'token', 'Content-Type': f'multipart/form-data; boundary={boundary}'})
                try:
                    response = urllib.request.urlopen(request)
                except urllib.error.HTTPError as error:
                    response = error
                return response.status, json.loads(response.read())

            status, response = upload({'language': 'es', 'transcript_mode': 'clean'})
            assert status == 200, (status, response)
            row = db.execute('SELECT task_type,task_options,filename FROM tasks WHERE id=?', (response['task_id'],)).fetchone()
            assert row[0] == 'cohere' and json.loads(row[1])['language'] == 'Spanish'
            bundle = Path(row[2])
            with zipfile.ZipFile(bundle) as archive:
                manifest = json.loads(archive.read('manifest.json'))
                assert manifest['inputs'][0]['original_name'] == 'original.mp4'
                assert manifest['inputs'][0]['path'] == 'inputs/source.wav'
            fixture = ROOT / 'tests/fixtures/php-bundle.zip'
            fixture.parent.mkdir(exist_ok=True)
            shutil.copy(bundle, fixture)
            count = len(list(data.rglob('*.zip')))
            for options, reference in [({'unknown': True}, False), ({'parallel_chunks': '4'}, False), ({'language': 'ru'}, False), ({}, True)]:
                status, response = upload(options, reference=reference)
                assert status == 400, (options, status, response)
                assert len(list(data.rglob('*.zip'))) == count
            status, response = upload({'model': 'voxlock'}, model=None, reference=True, task='demucs')
            assert status == 200, (status, response)
            row = db.execute('SELECT filename FROM tasks WHERE id=?', (response['task_id'],)).fetchone()
            with zipfile.ZipFile(row[0]) as archive:
                manifest = json.loads(archive.read('manifest.json'))
                assert [entry['role'] for entry in manifest['inputs']] == ['source', 'voice_reference']
            count = len(list(data.rglob('*.zip')))
            db.execute('DROP TABLE tasks')
            db.commit()
            status, response = upload({})
            assert status == 500, (status, response)
            assert len(list(data.rglob('*.zip'))) == count, 'Archive left after DB failure'
            db.close()
            print('PHP HTTP uploads: ZIP/manifest, Cohere, VoxLock, validation and DB cleanup OK')
        finally:
            server.terminate()
            server.wait(timeout=10)


if __name__ == '__main__':
    main()
