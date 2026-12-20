"""Offline, read-only benchmark against a manually started local llama-server.
Does not control the desktop or download model weights.
"""
import argparse
import math
import base64
import json
import os
import re
import statistics
import time
import urllib.request
from pathlib import Path

def run(root,port,split="eval"):
    if not 1024<=port<=65535:raise ValueError('invalid loopback port')
    token=os.environ.get('JARVIS_LOCAL_TOKEN','')
    http=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    rows=json.loads((root/(split+'-metrics.json')).read_text('utf8'))
    valid=correct=0
    elapsed=[]
    for row in rows:
        image=(root/row['image']).read_bytes()
        messages=[{'role':'system','content':'Interpret colloquial Ukrainian/Russian. Choose ONE visible next action. Return JSON only: click with point [x,y] on 0..1000 and target name; or say with text when no action or no target. Never guess.'},
            {'role':'user','content':[{'type':'text','text':row['goal']},{'type':'image_url','image_url':{'url':'data:image/png;base64,'+base64.b64encode(image).decode()}}]}]
        body=dict(model='local',messages=messages,temperature=0,max_tokens=160,response_format={'type':'json_object'})
        req=urllib.request.Request(f'http://127.0.0.1:{port}/v1/chat/completions',json.dumps(body).encode(),{'Authorization':'Bearer '+token,'Content-Type':'application/json'})
        start=time.monotonic()
        try:
            with http.open(req,timeout=90) as res:d=json.loads(json.load(res)['choices'][0]['message']['content'])
            expected=row['expected']
            if not isinstance(d,dict):continue
            if d.get('action')=='say' and set(d)=={'action','text'} and isinstance(d['text'],str) and d['text'].strip():
                valid+=1
                correct+=expected['action']=='say'
            elif d.get('action')=='click' and set(d)=={'action','point','target'} and isinstance(d['target'],str):
                p=d['point']
                if not isinstance(p,list) or len(p)!=2 or any(type(x) is not int or not 0<=x<=1000 for x in p):continue
                valid+=1
                if expected['action']=='click':
                    x,y=[v*n/1000 for v,n in zip(p,row['size'])]
                    l,t,r,b=row['rect']
                    correct+=l<=x<=r and t<=y<=b and d['target'].casefold()==expected['target'].casefold()
        except (ValueError,KeyError,TypeError,OSError):pass
        finally:elapsed.append(time.monotonic()-start)
    print(json.dumps({'cases':len(rows),'valid_format':valid,'correct':correct,'p95_seconds':sorted(elapsed)[math.ceil(.95*len(elapsed))-1] if elapsed else None,'median_seconds':statistics.median(elapsed) if elapsed else None},indent=2))
def normalize(text):
    return re.findall(r"\w+",text.casefold())
def distance(a,b):
    prev=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        cur=[i]
        for j,y in enumerate(b,1):
            cur.append(min(prev[j]+1,cur[-1]+1,prev[j-1]+(x!=y)))
        prev=cur
    return prev[-1]
def speech_score(path):
    # Explicitly supplied reference and decoded text only; no audio capture,
    # network, or personal recordings bundled with the project.
    rows=json.loads(path.read_text('utf8'))
    errors=words=0
    durations=[]
    for row in rows:
        ref=normalize(row['reference'])
        errors+=distance(ref,normalize(row['recognized']))
        words+=len(ref)
        if isinstance(row.get('seconds'),(int,float)):durations.append(row['seconds'])
    print(json.dumps({'cases':len(rows),'WER':errors/words if words else None,'p95_seconds':sorted(durations)[math.ceil(.95*len(durations))-1] if durations else None,'median_seconds':statistics.median(durations) if durations else None},indent=2))
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--split',choices=['eval','test'],default='eval')
    p.add_argument('--data',type=Path)
    p.add_argument('--port',type=int,default=8080)
    p.add_argument('--speech-results',type=Path)
    args=p.parse_args()
    if args.speech_results:speech_score(args.speech_results)
    elif args.data:run(args.data,args.port,args.split)
    else:p.error('specify --data or --speech-results')
