import json, os, subprocess, tempfile, wave
from pathlib import Path
root=Path(__file__).resolve().parents[1]
# Build a C ABI test double from the shipped header, preserving exact signatures.
header=(root/'include/nemo_speech/diar.h').read_text()
import re
functions=re.findall(r'NEMO_SPEECH_ASR_API\s+([^;]+);',header)
code='#include <cstdio>\n#include <cstdlib>\n#include "nemo_speech/diar.h"\nextern "C" {\nconst char* nemo_speech_asr_last_error(){return "mock error";}\n'
for sig in functions:
    name=re.search(r'(nemo_speech_diar_\w+)\(',sig).group(1)
    if name.endswith('_create'): body='if(const char* record=std::getenv("TEST_MODEL_PATH")){FILE* f=std::fopen(record,"w"); if(f){std::fputs(cfg->model_path,f); std::fclose(f);}} *out=(nemo_speech_diar_model*)1; return (nemo_speech_asr_status)0;'
    elif name.endswith('_offline_f32') or name.endswith('_stream_open'): body='*out=(nemo_speech_diar_stream*)1; return (nemo_speech_asr_status)0;'
    elif name.endswith('_num_speakers'): body='return 8;'
    elif name.endswith('_seconds_per_frame'): body='return .01;'
    elif name.endswith('_frame_count'): body='return 100;'
    elif name.endswith('_frame_probs_start'): body='return 0;'
    elif name.endswith('_frame_probs'): body='for(int f=0;f<100;f++) for(int c=0;c<8;c++) out[f*8+c]=(c==0 || (c==2 && f>=50))?.9f:.1f; return (nemo_speech_asr_status)0;'
    elif sig.strip().startswith('void'): body=''
    else: body='return (nemo_speech_asr_status)0;'
    code+=sig+'{'+body+'}\n'
code+='}\n'
with tempfile.TemporaryDirectory() as d:
    d=Path(d); (d/'fake.cpp').write_text(code)
    subprocess.run(['c++','-shared','-fPIC','-I'+str(root/'include'),str(d/'fake.cpp'),'-o',str(d/'fake.so')],check=True)
    audio=d/'audio with spaces.wav'
    with wave.open(str(audio),'wb') as w:
        w.setparams((1,2,16000,0,'NONE','not compressed')); w.writeframes(b'\0\0'*16000)
    weights=d/'explicit.gguf'; weights.touch()
    base=[str(root/'nemo-diarize'),'--library',str(d/'fake.so')]
    cmd=base+['--model',str(weights)]
    for mode in ['offline','chunked']:
        p=subprocess.run(cmd+['--mode',mode,str(audio)],check=True,capture_output=True,text=True)
        data=json.loads(p.stdout)
        assert len(data['frames'])==100
        assert data['frames'][0]['detected_channels']==[0]
        assert data['frames'][50]['detected_channels']==[0,2]
        assert data['channels'][2]['first_detected_time']==.5
        assert data['channels'][1]['first_detected_time'] is None
    dest=d/'result.json'
    p=subprocess.run(cmd+['-o',str(dest),str(audio)],check=True,capture_output=True)
    assert not p.stdout and json.loads(dest.read_text())['frame_count']==100
    for opts in [['--detect-threshold','nan'],['--gpu','2x'],['--preset','streaming'],['-o',str(audio)]]:
        p=subprocess.run(cmd+opts+[str(audio)],capture_output=True)
        assert p.returncode and not p.stdout
    # Isolated cache roots: no dependence on the developer's actual model cache.
    env={**os.environ, 'HOME':str(d/'home'), 'XDG_CACHE_HOME':str(d/'xdg'),
         'NEMO_SPEECH_MODEL_DIR':str(d/'custom'), 'TEST_MODEL_PATH':str(d/'selected.txt')}
    def cached(root, revision, name='Nemotron-3-Diarization'):
        path=root/'nvidia'/name/revision/(name+'.q8_0.gguf')
        path.parent.mkdir(parents=True,exist_ok=True); path.touch(); return path
    def run_auto(options=(), expected=None, ok=True):
        p=subprocess.run(base+list(options)+[str(audio)],capture_output=True,text=True,env=env)
        assert (p.returncode==0)==ok, p.stderr
        if expected: assert (d/'selected.txt').read_text()==str(expected), p.stderr
        if ok: assert 'Model:' not in p.stderr and '.gguf' not in p.stderr, p.stderr
        if ok: json.loads(p.stdout)
        else: assert not p.stdout
        return p
    run_auto(ok=False)
    default=cached(Path(env['HOME'])/'.cache/nemo-speech/models','revision-a')
    run_auto(expected=default)
    xdg=cached(Path(env['XDG_CACHE_HOME'])/'nemo-speech/models','revision-b')
    run_auto(expected=xdg)
    custom=cached(Path(env['NEMO_SPEECH_MODEL_DIR']),'revision-c')
    run_auto(expected=custom)
    run_auto(['--model',str(weights)],expected=weights)
    run_auto(['--model',str(d/'missing.gguf')],ok=False)
    second=cached(Path(env['NEMO_SPEECH_MODEL_DIR']),'revision-d')
    assert 'Multiple cached' in run_auto(ok=False).stderr
    run_auto(['--model',str(weights)],expected=weights)
    second.unlink()
    # V2 discovery selects its own repository, never the V3 model.
    v2=cached(Path(env['NEMO_SPEECH_MODEL_DIR']),'revision-v2','diar_streaming_sortformer_4spk-v2')
    run_auto(['--preset','v2-offline'],expected=v2,ok=False)  # mock is V3 only
    local=Path(env['HOME'])/'local.gguf'; local.touch()
    run_auto(['--model','~/local.gguf'],expected=local)
    # Preserve the cache spelling even when the directory is a symbolic link.
    moved=d/'physical-cache'; Path(env['NEMO_SPEECH_MODEL_DIR']).rename(moved)
    Path(env['NEMO_SPEECH_MODEL_DIR']).symlink_to(moved, target_is_directory=True)
    run_auto(expected=custom)
    # The wrong C++ library should fail clearly before attempting ffmpeg.
    (d/'wrong.cpp').write_text('extern "C" void unrelated() {}')
    subprocess.run(['c++','-shared','-fPIC',str(d/'wrong.cpp'),'-o',str(d/'wrong.so')],check=True)
    p=subprocess.run([str(root/'nemo-diarize'),'--library',str(d/'wrong.so'),
                      '--model',str(weights),str(audio)],capture_output=True,text=True)
    assert p.returncode and 'libnemo_speech_asr_c.so' in p.stderr
    assert 'Decoding' not in p.stderr and not p.stdout
print('PASS: cached defaults, env precedence, explicit override, missing/ambiguous models; offline/chunked, JSON, detection, stdout/file, invalid options and input protection')
