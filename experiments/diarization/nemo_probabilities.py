#!/usr/bin/env python3
"""Read NeMo's native C ABI in a child process, freeing GPU memory on exit.

ABI: NVIDIA/NeMo-Speech.cpp include/nemo_speech/diar.h. No Python NeMo needed.
Read probabilities periodically: long streams discard their oldest raw frames.
"""
import argparse
import ctypes as C
import logging
from pathlib import Path
import numpy as np


class Config(C.Structure):
    _fields_ = [('size', C.c_size_t), ('model_path', C.c_char_p),
                ('gpu', C.c_int32), ('preset', C.c_char_p)] + [
        (name, C.c_int32) for name in ('chunk_frames', 'right_context_frames',
        'left_context_frames', 'fifo_frames', 'spkcache_frames', 'update_period_frames')]


def extract(library, model_path, pcm, destination, gpu=0, preset='v3-offline'):
    """Use a single continuous stream, retaining speaker identities across chunks."""
    lib = C.CDLL(str(Path(library).resolve()))
    ptr = C.c_void_p
    signatures = {
        'create': ([C.POINTER(Config), C.POINTER(ptr)], C.c_int),
        'destroy': ([ptr], None), 'num_speakers': ([ptr], C.c_int32),
        'seconds_per_frame': ([ptr], C.c_double),
        'stream_open': ([ptr, C.POINTER(ptr)], C.c_int),
        'stream_push_f32': ([ptr, C.POINTER(C.c_float), C.c_size_t, C.c_int32], C.c_int),
        'stream_finish': ([ptr], C.c_int), 'stream_close': ([ptr], None),
        'frame_count': ([ptr], C.c_int64), 'frame_probs_start': ([ptr], C.c_int64),
        'frame_probs': ([ptr, C.POINTER(C.c_float), C.c_size_t], C.c_int),
    }
    for name, (args, ret) in signatures.items():
        fn = getattr(lib, 'nemo_speech_diar_' + name)
        fn.argtypes, fn.restype = args, ret
    lib.nemo_speech_asr_last_error.restype = C.c_char_p
    lib.nemo_speech_asr_last_error.argtypes = []

    def check(code):
        if code:
            raise RuntimeError((lib.nemo_speech_asr_last_error() or b'NeMo error').decode())

    model, stream = ptr(), ptr()
    config = Config(C.sizeof(Config), str(Path(model_path).resolve()).encode(),
                    gpu, preset.encode(), 0, 0, -1, 0, 0, 0)
    samples = np.memmap(pcm, dtype='<f4', mode='r')
    try:
        check(lib.nemo_speech_diar_create(C.byref(config), C.byref(model)))
        count = lib.nemo_speech_diar_num_speakers(model)
        step = lib.nemo_speech_diar_seconds_per_frame(model)
        if count != 8 or not 0 < step <= .08:
            raise RuntimeError('Expected an eight-speaker V3 model with valid native cadence')
        capacity = int(np.ceil(len(samples) / 16000 / step)) + 4096
        probabilities = np.empty((capacity, count), dtype=np.float32)
        check(lib.nemo_speech_diar_stream_open(model, C.byref(stream)))
        copied = 0

        def snapshot():
            nonlocal copied
            start = lib.nemo_speech_diar_frame_probs_start(stream)
            end = lib.nemo_speech_diar_frame_count(stream)
            if start > copied or end > capacity or start < 0 or end < start:
                raise RuntimeError('Incomplete probability coverage or invalid native frame count')
            if end > start:
                block = np.empty((end-start, count), dtype=np.float32)
                check(lib.nemo_speech_diar_frame_probs(stream,
                      block.ctypes.data_as(C.POINTER(C.c_float)), block.size))
                probabilities[start:end] = block
            copied = end

        # 10-second pushes cannot skip the native ~20-minute retention horizon.
        for offset in range(0, len(samples), 160000):
            block = np.array(samples[offset:offset+160000], dtype=np.float32)
            check(lib.nemo_speech_diar_stream_push_f32(stream,
                  block.ctypes.data_as(C.POINTER(C.c_float)), len(block), 16000))
            snapshot()
            if offset % 960000 == 0:
                logging.info('NeMo: %.0f / %.0f seconds', min(offset/16000+10, len(samples)/16000), len(samples)/16000)
        check(lib.nemo_speech_diar_stream_finish(stream))
        snapshot()
        p = probabilities[:copied]
        if not len(p) or not np.isfinite(p).all() or np.any((p < 0) | (p > 1)):
            raise RuntimeError('Missing or invalid native probabilities')
        np.savez_compressed(destination, probabilities=p, seconds_per_frame=step)
        logging.info('Saved %s frames, cadence %.3f s', copied, step)
    finally:
        if stream: lib.nemo_speech_diar_stream_close(stream)
        if model: lib.nemo_speech_diar_destroy(model)


if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(message)s')
    a = argparse.ArgumentParser(description=__doc__)
    for key in ('library', 'model', 'pcm', 'output'): a.add_argument('--'+key, required=True)
    a.add_argument('--gpu', type=int, default=0)
    a.add_argument('--preset', default='v3-offline')
    args = a.parse_args()
    extract(args.library, args.model, args.pcm, args.output, args.gpu, args.preset)
