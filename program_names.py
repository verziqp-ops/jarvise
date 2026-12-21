"""Read shortcut labels only. Never resolve or run shortcuts."""
import os
import re
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path

@lru_cache(maxsize=1)
def labels():
    if os.name!='nt':return ()
    names=set()
    for key in ('ProgramData','APPDATA'):
        base=os.getenv(key,'')
        if not base or not re.match(r'^[a-zA-Z]:\\',base):continue
        root=Path(base)/'Microsoft/Windows/Start Menu/Programs'
        for folder,dirs,files in os.walk(root):
            if len(Path(folder).relative_to(root).parts)>=3:dirs.clear()
            for file in files:
                if file.lower().endswith('.lnk') and re.fullmatch(r'[\w .+-]{3,44}',file[:-4]):
                    names.add(file[:-4])
                    if len(names)>=512:return tuple(sorted(names))
    return tuple(sorted(names))

def relevant(task):
    words=set(re.findall(r'(?<![\w./\\])[\w+-]{5,32}(?![\w./\\])',task.casefold()))
    if not words:return []
    scores=[]
    for name in labels():
        for part in name.casefold().split():
            if len(part)<5:continue
            for word in words:
                if abs(len(word)-len(part))>1 or word[0]!=part[0]:continue
                if re.findall(r'\d+',part)!=re.findall(r'\d+',word):continue
                score=SequenceMatcher(None,word,part).ratio()
                if score>=.84:scores.append((-score,name))
    return list(dict.fromkeys(name for _,name in sorted(scores)))[:3]
