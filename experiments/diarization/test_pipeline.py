"""Synthetic integration tests; no GPU or downloaded models required."""
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import wave
import numpy as np
import diarize as d
from nemo_probabilities import extract


class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.original = {name:getattr(d,name) for name in
                         ('SEPARATE_COMMAND','IDENTIFY_SPEAKERS','HUSH_COMMAND','MIN_REFERENCE_SECONDS','NEMO',
                          'OVERLAP_EDGE_THRESHOLD','OVERLAP_EDGE_MAX_MS')}
        d.IDENTIFY_SPEAKERS=False; d.HUSH_COMMAND=[]
        d.OVERLAP_EDGE_THRESHOLD=.30; d.OVERLAP_EDGE_MAX_MS=150
        # A controlled separator attenuates the mixture; it is not a quality test.
        separator=self.root/'separator.py'
        separator.write_text('import sys,subprocess\nsubprocess.run(["ffmpeg","-nostdin","-loglevel","error","-y","-i",sys.argv[1],"-af","volume=0.25",sys.argv[2]],check=True)\n')
        d.SEPARATE_COMMAND=[sys.executable,str(separator),'{input}','{output}','{reference}']
        self.audio=self.root/'source with spaces.wav'
        self.samples=np.full(8*d.RATE,.4,dtype=np.float32)
        d.write_wav(self.audio,self.samples)
        p=np.zeros((800,2),dtype=np.float32)
        p[:300,0]=.95; p[400:700,1]=.95
        p[200:250,1]=.95          # 0.5-second overlap.
        p[500:510,0]=.95          # 0.1-second overlap, rejected.
        p[700:720,0]=.7; p[700:720,1]=.4  # Uncertain, not clean.
        self.prob=self.root/'input.npz'
        np.savez_compressed(self.prob,probabilities=p,seconds_per_frame=.01)

    def tearDown(self):
        for k,v in self.original.items(): setattr(d,k,v)
        self.tmp.cleanup()

    def pipeline(self):
        out=self.root/'result'; out.mkdir()
        d.pipeline(self.audio,out,self.prob)
        return out

    def read(self,path):
        with wave.open(str(path),'rb') as w:
            self.assertEqual(w.getframerate(),d.RATE)
            self.assertEqual(w.getnchannels(),1)
            return np.frombuffer(w.readframes(w.getnframes()),dtype='<i2')/32767

    def test_overlap_reference_timing_and_silence(self):
        out=self.pipeline()
        a=self.read(out/'speaker_01.wav'); b=self.read(out/'speaker_02.wav')
        self.assertEqual(len(a),len(self.samples)); self.assertEqual(len(b),len(a))
        self.assertAlmostEqual(a[1000],.4,places=3)
        self.assertAlmostEqual(a[round(2.2*d.RATE)],.1,places=3)
        self.assertEqual(a[round(5.05*d.RATE)],0)  # Rejected short overlap.
        self.assertEqual(a[round(7.1*d.RATE)],0)   # Uncertain speaker attribution.
        self.assertEqual(b[1000],0)
        self.assertEqual(json.loads((out/'overlaps.json').read_text()),[{'start':2.,'end':2.5}])
        report=json.loads((out/'processing.json').read_text())
        self.assertEqual(report['sample_count'],len(a))
        self.assertTrue(report['speakers'][0]['uncertain_silenced'])
        self.assertTrue((out/'README.txt').is_file()); self.assertFalse((out/'work').exists())
        self.assertLessEqual(report['speakers'][0]['reference_seconds'],d.REFERENCE_SECONDS)

    def test_insufficient_reference_is_reported(self):
        d.MIN_REFERENCE_SECONDS=10
        out=self.pipeline(); data=json.loads((out/'processing.json').read_text())
        self.assertTrue(data['speakers'][0]['unresolved'])
        self.assertEqual(self.read(out/'speaker_01.wav')[round(2.2*d.RATE)],0)

    def test_extended_margins_are_separated_and_keep_original_timing(self):
        with np.load(self.prob) as archive: p=archive['probabilities'].copy()
        p[195:200,1]=.4; p[250:255,1]=.4  # Low-confidence margins, not active cores.
        p[194,1]=.29; p[255,1]=.29        # Stop rather than jump over a low frame.
        p[193,1]=.4; p[256,1]=.4
        np.savez_compressed(self.prob,probabilities=p,seconds_per_frame=.01)
        out=self.pipeline(); track=self.read(out/'speaker_02.wav')
        report=json.loads((out/'processing.json').read_text())
        speaker=report['speakers'][1]
        self.assertEqual(speaker['overlaps'],[[2.,2.5]])
        np.testing.assert_allclose(speaker['separation_ranges'],[[1.95,2.55]])
        separated=[op for op in speaker['operations'] if op['method']=='separated']
        self.assertEqual(len(separated),1)
        np.testing.assert_allclose(separated[0]['context'],[1.45,3.05])
        self.assertEqual(len(track),len(self.samples))
        for t in (1.97,2.,2.2,2.5,2.53):
            self.assertAlmostEqual(track[round(t*d.RATE)],.1,places=3)
        self.assertEqual(track[round(1.94*d.RATE)],0)
        self.assertEqual(track[round(2.56*d.RATE)],0)
        self.assertLess(track[round(1.95*d.RATE)],track[round(1.97*d.RATE)])
        np.testing.assert_allclose(speaker['introduction_source'][0],[1.95,2.55])
        self.assertEqual(json.loads((out/'overlaps.json').read_text()),[{'start':2.,'end':2.5}])
        self.assertEqual(report['parameters']['OVERLAP_EDGE_MAX_MS'],150)

    def test_wrong_separator_length_fails(self):
        d.SEPARATE_COMMAND=['ffmpeg','-nostdin','-loglevel','error','-y','-i','{input}','-t','0.1','{output}']
        with self.assertRaisesRegex(RuntimeError,'output length'):
            self.pipeline()

    def test_force_failure_keeps_previous_results(self):
        out=self.root/'previous'; out.mkdir(); (out/'sentinel').write_text('keep')
        bad=self.root/'bad.npz'; np.savez(bad,probabilities=np.zeros((1,2)),seconds_per_frame=.01)
        result=subprocess.run([sys.executable,d.__file__,'-f','--probabilities',str(bad),str(self.audio),str(out)],capture_output=True)
        self.assertNotEqual(result.returncode,0)
        self.assertEqual((out/'sentinel').read_text(),'keep')

    def test_force_success_and_no_force_refusal(self):
        out=self.root/'previous'; out.mkdir(); (out/'sentinel').write_text('old')
        silent=self.root/'silent.npz';np.savez(silent,probabilities=np.zeros((800,2)),seconds_per_frame=.01)
        cmd=[sys.executable,d.__file__,'--probabilities',str(silent),str(self.audio),str(out)]
        self.assertNotEqual(subprocess.run(cmd,capture_output=True).returncode,0)
        completed=subprocess.run(cmd[:2]+['-f']+cmd[2:],capture_output=True)
        self.assertEqual(completed.returncode,0,completed.stderr.decode())
        self.assertFalse((out/'sentinel').exists());self.assertTrue((out/'README.txt').exists())

    def test_small_asr_caption(self):
        fake=self.root/'nemo-asr'
        fake.write_text("#!/usr/bin/env python3\nimport sys\nfrom pathlib import Path\nassert sys.argv[sys.argv.index('--model')+1]=='nemotron-asr'\nPath(sys.argv[sys.argv.index('--output')+1]).write_text('Buongiorno a tutti')\n")
        fake.chmod(0o755);d.NEMO=str(fake);d.IDENTIFY_SPEAKERS=True
        out=self.pipeline()
        report=json.loads((out/'processing.json').read_text())
        self.assertEqual(report['speakers'][0]['starts_saying'],'Buongiorno a tutti')
        intro=self.read(out/'introductions/speaker_01.wav')
        self.assertLessEqual(len(intro),5*d.RATE)
        self.assertIn('Buongiorno a tutti',(out/'README.txt').read_text())

    def test_consecutive_frames_only(self):
        self.assertEqual(d.spans(np.array([1,1,0,1],bool),.1,1),[(0.,.2),(.30000000000000004,.4)])

    def test_edge_growth_budget_barriers_and_disabled_extension(self):
        core=np.zeros(12,dtype=bool); core[4:7]=True
        probabilities=np.full(12,.4)
        # 25 ms at 10 ms cadence permits only two complete frames per side.
        grown=d.extend_overlap_edges(core,probabilities,.01,.3,25)
        np.testing.assert_array_equal(np.flatnonzero(grown),np.arange(2,9))
        for budget in (0,9):
            np.testing.assert_array_equal(d.extend_overlap_edges(core,probabilities,.01,.3,budget),core)
        probabilities[3]=.29; probabilities[8]=.29
        grown=d.extend_overlap_edges(core,probabilities,.01,.3,150)
        np.testing.assert_array_equal(np.flatnonzero(grown),np.arange(4,8))
        np.testing.assert_array_equal(core,np.isin(np.arange(12),[4,5,6]))  # No mutation.
        # Core is retained even if its probabilities would fail the edge threshold.
        probabilities[:]=0
        np.testing.assert_array_equal(d.extend_overlap_edges(core,probabilities,.01,.3,150),core)

    def test_edge_growth_merges_touching_ranges_and_clips_at_file_edges(self):
        core=np.zeros(16,dtype=bool); core[3:5]=True; core[9:11]=True
        grown=d.extend_overlap_edges(core,np.full(16,.3),.01,.3,20)
        self.assertEqual(d.spans(grown,.01,1),[(.01,.13)])
        core[:]=False; core[:2]=True; core[-2:]=True
        grown=d.extend_overlap_edges(core,np.full(16,.3),.01,.3,150)
        self.assertTrue(grown.all())
        self.assertFalse(d.extend_overlap_edges(np.zeros(16,bool),np.ones(16),.01,.3,150).any())

    def test_same_speaker_margins_are_copied_and_reported(self):
        p=np.zeros((800,2),dtype=np.float32)
        p[:200,0]=.95;p[400:600,0]=.95
        p[200:400,0]=.3;p[200:400,1]=.4  # Other is not ACTIVE, despite > CLEAN_OTHER.
        np.savez_compressed(self.prob,probabilities=p,seconds_per_frame=.01)
        out=self.pipeline();track=self.read(out/'speaker_01.wav')
        self.assertAlmostEqual(track[round(2.05*d.RATE)],.4,places=3)
        self.assertAlmostEqual(track[round(3.95*d.RATE)],.4,places=3)
        self.assertEqual(track[round(3.*d.RATE)],0)
        report=json.loads((out/'processing.json').read_text())
        np.testing.assert_allclose(report['speakers'][0]['same_speaker_margins'],[[2.,2.17],[3.83,4.]])
        self.assertEqual(report['separation_calls'],0)

    def test_same_speaker_edges_long_pause_barriers_and_other_turns(self):
        active=np.zeros((100,2),bool); active[10:20,0]=True; active[80:90,0]=True
        probabilities=np.full(100,.2)
        edges=d.same_speaker_edges(active,probabilities,0,.01,.15,175)
        expected=np.r_[np.arange(20,37),np.arange(63,80)]
        np.testing.assert_array_equal(np.flatnonzero(edges),expected)
        self.assertFalse(edges[50])  # Long pause retains a silent center.
        self.assertFalse(edges[:10].any());self.assertFalse(edges[90:].any())
        probabilities[22]=.1;probabilities[77]=.1
        edges=d.same_speaker_edges(active,probabilities,0,.01,.15,175)
        np.testing.assert_array_equal(np.flatnonzero(edges),[20,21,78,79])
        active[50,1]=True  # Even a distant other-speaker turn blocks this rule.
        self.assertFalse(d.same_speaker_edges(active,probabilities,0,.01,.15,175).any())
        self.assertFalse(d.same_speaker_edges(active,probabilities,0,.01,.15,0).any())

    def test_same_speaker_edges_meet_and_no_probability_threshold_for_others(self):
        active=np.zeros((30,2),bool);active[:10,0]=True;active[20:,0]=True
        # No other ACTIVE frames; the helper does not impose CLEAN_OTHER.
        edges=d.same_speaker_edges(active,np.full(30,.2),0,.01,.15,100)
        self.assertTrue(edges[10:20].all())
        self.assertFalse(edges[:10].any());self.assertFalse(edges[20:].any())

    def test_merge_and_split_mapping_with_clipped_and_duplicate_contexts(self):
        from unittest.mock import patch
        audio=np.arange(1000,dtype=np.float32)/10000
        ranges=[(0.,.01),(.02,.03),(.05,1000/d.RATE)]
        tracks=[]
        for mode,expected_calls in [('split',3),('merge',1)]:
            track=np.zeros(1000,dtype=np.float32)
            with patch.object(d,'CROSSFADE_SECONDS',0), patch.object(d,'transform',side_effect=lambda cmd,data,*args:np.array(data)) as fake:
                operations,stats=d.separate_ranges(audio,track,ranges,'ref',self.root,'speaker-'+mode,mode)
            self.assertEqual(fake.call_count,expected_calls)
            self.assertEqual(stats['calls'],expected_calls)
            self.assertEqual(len(stats['segments']),3)
            for plan in stats['segments']:
                a,b=plan['source_samples'];x,y=plan['output_extract_samples']
                self.assertEqual(b-a,y-x)
                np.testing.assert_array_equal(track[a:b],audio[a:b])
            tracks.append(track)
        np.testing.assert_array_equal(*tracks)
        self.assertEqual(tracks[0][round(.015*d.RATE)],0)

    def test_two_overlaps_pipeline_calls_and_original_alignment(self):
        with np.load(self.prob) as archive:p=archive['probabilities'].copy()
        p[450:480,0]=.95
        np.savez_compressed(self.prob,probabilities=p,seconds_per_frame=.01)
        tracks=[]
        for mode,count in [('split',2),('merge',1)]:
            out=self.root/mode;out.mkdir();d.pipeline(self.audio,out,self.prob,mode)
            report=json.loads((out/'processing.json').read_text())
            self.assertEqual(report['separation_mode'],mode)
            self.assertEqual(report['separation_calls'],2*count)
            self.assertGreaterEqual(report['separation_wall_seconds'],0)
            self.assertEqual(report['speakers'][0]['separation']['calls'],count)
            tracks.append(self.read(out/'speaker_01.wav'))
        np.testing.assert_array_equal(*tracks)  # Controlled stateless separator only.

    @unittest.skipUnless(shutil.which('cc'),'C compiler needed for native ABI transport test')
    def test_native_stream_retains_compacted_frames(self):
        # Simulate a 20-second retention horizon, revised tail and 8 speakers.
        # The Python adapter must snapshot continuously, not only after finish.
        c=self.root/'native.c';lib=self.root/'native.so'
        c.write_text(r'''
#include <stddef.h>
#include <stdint.h>
#include <string.h>
struct config {size_t size; const char *path; int32_t gpu; const char *preset; int32_t chunk,right,left,fifo,cache,update;};
static int64_t frames;
const char *nemo_speech_asr_last_error(void){return "fake ABI error";}
int nemo_speech_diar_create(struct config *c, void **m){if(c->size!=sizeof(*c)||strcmp(c->preset,"v3-offline")||c->left!=-1)return 1;*m=(void*)1;return 0;}
void nemo_speech_diar_destroy(void*m){}
int32_t nemo_speech_diar_num_speakers(void*m){return 8;}
double nemo_speech_diar_seconds_per_frame(void*m){return .01;}
int nemo_speech_diar_stream_open(void*m,void**s){frames=0;*s=(void*)2;return 0;}
int nemo_speech_diar_stream_push_f32(void*s,float*a,size_t n,int32_t rate){frames+=n/160;return 0;}
int nemo_speech_diar_stream_finish(void*s){return 0;}
void nemo_speech_diar_stream_close(void*s){}
int64_t nemo_speech_diar_frame_count(void*s){return frames;}
int64_t nemo_speech_diar_frame_probs_start(void*s){return frames>2000?frames-2000:0;}
int nemo_speech_diar_frame_probs(void*s,float*out,size_t cap){int64_t start=nemo_speech_diar_frame_probs_start(s);if(cap<(frames-start)*8)return 1;for(int64_t i=start;i<frames;i++)for(int j=0;j<8;j++)out[(i-start)*8+j]=(i%100)/100.f;return 0;}
''')
        subprocess.run(['cc','-shared','-fPIC',str(c),'-o',str(lib)],check=True)
        pcm=self.root/'long.f32';np.zeros(45*d.RATE,dtype='<f4').tofile(pcm)
        destination=self.root/'native.npz'
        extract(lib,'dummy.gguf',pcm,destination,-1)
        with np.load(destination) as archive:
            p=archive['probabilities'];self.assertEqual(p.shape,(4500,8))
            np.testing.assert_allclose(p[:,0],np.arange(4500)%100/100,atol=1e-6)


if __name__=='__main__': unittest.main()


