"""Bounded hybrid retrieval: local shortlist, then optional model selection by ID.
No model output becomes a memory record or a computer command.
"""
import json
import re
import unicodedata

MAX_CANDIDATES=24
MAX_CANDIDATE_CHARS=3200
MAX_SELECTED=4

def tokens(text):
    return set(re.findall(r'[^\W_]+',unicodedata.normalize('NFKC',text).casefold()))

def grams(words):
    return {w[i:i+3] for w in words if len(w)>=3 for i in range(len(w)-2)}

def relevance(query,text):
    q=tokens(query)
    t=tokens(text)
    if not q or not t:return 0.0
    qg,tg=grams(q),grams(t)
    return 3*len(q&t)/len(q)+len(qg&tg)/max(1,len(qg))

def shortlist(query,rows):
    """Rows are newest first. Keep lexical hits and a small recency/coverage pool."""
    unique=[]
    seen=set()
    for row in rows:
        key=(row['kind'],row['text'].casefold(),row.get('status',''))
        if key in seen:continue
        seen.add(key)
        unique.append(row)
    scores=[relevance(query,row['text']) for row in unique]
    ranked=sorted(range(len(unique)),key=lambda i:(-scores[i],i))
    # Positive lexical hits first, but also include nonmatching recent and older
    # records, so the model can recognize paraphrases and cross-language matches.
    order=[i for i in ranked if scores[i]>0][:12]
    order+=list(range(min(6,len(unique))))
    if unique:
        order += [round(j*(len(unique)-1)/7) for j in range(8)]
    order+=ranked
    picked=[]
    used=set()
    for i in order:
        if i in used:continue
        used.add(i)
        row=dict(unique[i],id=len(picked)+1)
        trial=[*picked,row]
        if len(json.dumps(trial,ensure_ascii=False,separators=(',',':')))>MAX_CANDIDATE_CHARS:continue
        picked.append(row)
        if len(picked)>=MAX_CANDIDATES:break
    return picked

def select(raw,candidates):
    """Resolve only known IDs back to original records, not model-written text."""
    try:
        data=json.loads(raw)
        ids=data.get('memory_ids',[])
        if not isinstance(ids,list) or len(ids)>MAX_SELECTED or any(type(i) is not int for i in ids) or len(set(ids))!=len(ids):return []
        by_id={row['id']:row for row in candidates}
        if any(i not in by_id for i in ids):return []
        return [{k:v for k,v in by_id[i].items() if k!='id'} for i in ids]
    except (ValueError,TypeError,AttributeError,KeyError):
        return []

def valid_ids(ids):
    return isinstance(ids,list) and len(ids)<=MAX_SELECTED and all(type(i) is int and 1<=i<=MAX_CANDIDATES for i in ids) and len(set(ids))==len(ids)
