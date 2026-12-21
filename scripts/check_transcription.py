"""Transcribe an existing recording without a microphone or browser action."""
import argparse
import gc
import json
from pathlib import Path
import sys
from time import perf_counter
import wave

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))


def main(argv=None,model_factory=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('recording',type=Path)
    parser.add_argument('--models',nargs='+',choices=['tiny','base','small'],default=['base'])
    parser.add_argument('--device',choices=['cuda','cpu'],default='cuda')
    args=parser.parse_args(argv)
    recording=args.recording.resolve()
    if not recording.is_file(): parser.error('Recording not found: '+str(recording))
    with wave.open(str(recording),'rb') as reader:
        metadata={'channels':reader.getnchannels(),'sample_rate':reader.getframerate(),'seconds':round(reader.getnframes()/reader.getframerate(),2)}
    print('Recording:',json.dumps(metadata),flush=True)
    if args.device=='cuda':
        from core.speech import _configure_cuda_dlls
        _configure_cuda_dlls()
    if model_factory is None:
        from faster_whisper import WhisperModel
        model_factory=WhisperModel
    for name in args.models:
        print('Loading '+name+'; an uncached model needs an internet download.',flush=True)
        model=model_factory(name,device=args.device,compute_type='float16' if args.device=='cuda' else 'int8')
        started=perf_counter()
        segments,info=model.transcribe(str(recording),language='en',task='transcribe',beam_size=5,vad_filter=False,condition_on_previous_text=False)
        output=[]
        for segment in segments:
            output.append({'start':round(segment.start,2),'end':round(segment.end,2),'text':segment.text.strip(),'avg_logprob':round(segment.avg_logprob,3),'no_speech_prob':round(segment.no_speech_prob,3)})
        print(json.dumps({'model':name,'device':args.device,'language':info.language,'transcription_seconds':round(perf_counter()-started,2),'text':' '.join(item['text'] for item in output),'segments':output},ensure_ascii=False),flush=True)
        del model
        gc.collect()


if __name__=='__main__':
    main()
