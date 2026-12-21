"""Check published Windows previews. Never download or execute an update."""
import json
import re
import urllib.request

VERSION='0.3.0'
REPO='verziqp-ops/jarvise'
API='https://api.github.com/repos/'+REPO+'/releases?per_page=30'
TAG=re.compile(r'freefall-windows-(\d+)\.(\d+)\.(\d+)$')
def version(value):
    m=re.fullmatch(r'(\d+)\.(\d+)\.(\d+)',value)
    if not m:raise ValueError('version')
    return tuple(map(int,m.groups()))

def newest(rows,current=VERSION):
    if not isinstance(rows,list):raise ValueError('release response')
    candidates=[]
    for row in rows:
        if not isinstance(row,dict) or row.get('draft'):continue
        tag=row.get('tag_name','')
        m=TAG.fullmatch(tag) if isinstance(tag,str) else None
        if not m:continue
        assets={a.get('name') for a in row.get('assets',[]) if isinstance(a,dict)}
        if not {'Freefall.exe','SHA256.txt'}<=assets:continue
        candidates.append((tuple(map(int,m.groups())),tag))
    if not candidates:return None
    v,tag=max(candidates)
    return dict(version='.'.join(map(str,v)),newer=v>version(current),
                url='https://github.com/'+REPO+'/releases/tag/'+tag)

def check():
    req=urllib.request.Request(API,headers={'Accept':'application/vnd.github+json','User-Agent':'Jarvis-Windows-update-check'})
    with urllib.request.urlopen(req,timeout=8) as response:
        if not response.geturl().startswith('https://api.github.com/repos/'+REPO+'/releases'):raise ValueError('unexpected update endpoint')
        body=response.read(2_000_001)
        if len(body)>2_000_000:raise ValueError('release response too large')
    return newest(json.loads(body))
