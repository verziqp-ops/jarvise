"""Compare already-installed ASR models on explicitly supplied private WAV files.
Run locally with the Jarvis development Python environment. No upload, capture,
downloads, training, or desktop actions. Close Jarvis before running.
"""
import argparse
import json
import math
import statistics
import sys
import threading
import time
import wave
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from evaluate import normalize,distance

def pcm_file(path):
    with wave.open(str(path),'rb') as wav:
        if (wav.getnchannels(),wav.getsampwidth(),wav.getframerate(),wav.getcomptype())!=(1,2,16000,'NONE'):
            raise ValueError('expected 16 kHz mono PCM16 WAV')
        n=wav.getnframes()
        if not 3200<=n<=60*16000:raise ValueError('duration must be 0.2–60 seconds')
        return wav.readframes(n)

def summarize(rows):
    errors=sum(r['errors'] for r in rows)
    words=sum(r['words'] for r in rows)
    times=sorted(r['seconds'] for r in rows)
    return dict(cases=len(rows),WER=errors/words if words else None,failures=sum(r['failed'] for r in rows),
                p50_seconds=statistics.median(times) if times else None,
                p95_seconds=times[math.ceil(.95*len(times))-1] if times else None,
                mean_rtf=statistics.mean(r['rtf'] for r in rows) if rows else None)

def run(args):
    import brain
    brain.BIN=args.runtime.resolve()
    brain.HOME=args.home.resolve()
    if not (brain.BIN/'speech'/'whisper-cli.exe').is_file():raise ValueError('runtime must contain speech/whisper-cli.exe')
    (brain.HOME/'Temp').mkdir(parents=True,exist_ok=True)
    records=json.loads(args.manifest.read_text('utf8'))
    if not isinstance(records,list) or not 1<=len(records)<=200:raise ValueError('1–200 consented recordings required')
    cases=[]
    for row in records:
        path=(args.manifest.parent/row['wav']).resolve()
        reference=row['reference']
        if not isinstance(reference,str) or not normalize(reference):raise ValueError('reference required')
        if row.get('language','auto') not in ('auto','uk','ru','en'):raise ValueError('invalid language')
        cases.append((pcm_file(path),reference,row.get('language','auto')))
    results={}
    for name in args.models:
        turbo=name=='turbo'
        if turbo and not brain.ready(brain.TURBO):
            results[name]={'status':'not_installed'}
            continue
        if not brain.speech_model(turbo).is_file():
            results[name]={'status':'not_installed'}
            continue
        brain.start_speech(turbo,args.device)
        try:
            # First real inference is measured separately as cold/warmup.
            pcm,_,language=cases[0]
            start=time.monotonic()
            try:brain.transcribe(pcm,language,turbo,threading.Event(),args.device)
            except (OSError,RuntimeError,ValueError):pass
            cold=time.monotonic()-start
            rows=[]
            for pcm,ref,language in cases:
                start=time.monotonic()
                try:recognized=brain.transcribe(pcm,language,turbo,threading.Event(),args.device)
                except (OSError,RuntimeError,ValueError):recognized=''
                elapsed=time.monotonic()-start
                actual=normalize(recognized)
                expected=normalize(ref)
                rows.append(dict(errors=distance(expected,actual),words=len(expected),seconds=elapsed,
                                 rtf=elapsed/(len(pcm)/32000),failed=not bool(actual),
                                 backend=brain.speech_status()))
            results[name]={'status':'measured','initial_seconds':cold,**summarize(rows),
                           'backends':sorted(set(r['backend'] for r in rows))}
        finally:brain.stop_speech()
    # Aggregate data only: no personal recordings, transcripts or file paths.
    print(json.dumps(results,ensure_ascii=False,indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--manifest',required=True,type=Path)
    p.add_argument('--runtime',required=True,type=Path,help='extracted runtime folder containing speech/')
    p.add_argument('--home',type=Path,default=Path(r'E:\Freefall'))
    p.add_argument('--models',nargs='+',choices=['small','turbo'],default=['small','turbo'])
    p.add_argument('--device',choices=['auto','cpu'],default='auto')
    run(p.parse_args())
