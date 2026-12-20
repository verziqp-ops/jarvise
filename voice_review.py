"""Voice review is separate from intent parsing and never executes input."""
import re
from freefall.audio.vad import EnergyVAD
from listener import route

HANGOVER_MS=550
def new_vad():
    # Upstream replay measured word truncation below 500 ms.
    return AdaptiveVoice(hangover_ms=HANGOVER_MS,max_utterance_s=60)

def needs_review(raw,normalized,enabled,active=False,pending=False):
    kind,_=route(normalized,active,pending)
    if kind in ('pause','resume','stop','status','approve','no_pending','recall','greeting'):return False
    if enabled:return True
    # An explicit open verb with a missing/nonsensical destination should
    # never become a visual task that guesses which site to open.
    s=' '.join(normalized.lower().strip(' .,!?').split())
    return bool(re.fullmatch(r'(?:відкрий|открой|open|зайди|перейди|запусти)(?:\s+(?:на|в|у|до|мені|мне|там|сюди|туда|щось|что-то))*',s))

class AdaptiveVoice(EnergyVAD):
    """Allow thinking pauses in longer sentences while keeping short commands responsive."""
    def feed(self,pcm,*,emit_speech=True):
        length=len(self._buf)
        self.hangover_ms=1000 if length>=160000 else 760 if length>=64000 else 550
        return super().feed(pcm,emit_speech=emit_speech)

def parse_terms(source):
    from context_memory import SENSITIVE
    terms={}
    for line in source.splitlines():
        if not line.strip():continue
        key,sep,value=line.partition('=')
        key,value=key.strip().casefold(),value.strip()
        if (not sep or not re.fullmatch(r"[\w’' -]{1,60}",key) or
            not re.fullmatch(r"[\w’' .+#-]{1,60}",value) or SENSITIVE.search(line)
            or re.findall(r'\d+',key)!=re.findall(r'\d+',value) or key in terms or len(terms)>=128):
            raise ValueError('invalid vocabulary')
        terms[key]=value
    return terms

def corrected(text,terms):
    """One pass over complete terms. Protect quoted literals, URLs, paths and filenames."""
    if not terms:return text
    names='|'.join(map(re.escape,sorted(terms,key=len,reverse=True)))
    pattern=r'(".*?"|«.*?»|\S*[:/\\]\S+|\S+\.\w+)|(?<!\w)(?:'+names+r')(?!\w)'
    return re.sub(pattern,lambda m:m[0] if m[1] else terms.get(m[0].casefold(),m[0]),text,flags=re.I)

def read_only_request(text):
    words=' '.join(text.casefold().strip(' .,!?').split())
    return bool(re.match(r"^(?:(?:будь ласка|пожалуйста|please)[, ]+)?(?:не|ніколи не|никогда не|do not|don't|don’t|never)\s",words))

def information_only(text):
    """Only positively identified screen-independent questions bypass vision."""
    return bool(re.match(r'^(?:скільки буде|сколько будет|what is the meaning of|що таке|что такое|поясни термін|объясни термин|define)\s',text.strip(),re.I)
                and not re.search(r'екран|экран|screen|вікн|окн|window|тут|здесь|here|зображен|картин',text,re.I))
