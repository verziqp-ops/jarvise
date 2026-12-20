"""Voice review is separate from intent parsing and never executes input."""
import re
from freefall.audio.vad import EnergyVAD
from listener import route

HANGOVER_MS=550
def new_vad():
    # Upstream replay measured word truncation below 500 ms.
    return EnergyVAD(hangover_ms=HANGOVER_MS,max_utterance_s=16)

def needs_review(raw,normalized,enabled,active=False,pending=False):
    kind,_=route(normalized,active,pending)
    if kind in ('stop','status','approve','no_pending','recall','greeting'):return False
    if enabled:return True
    # An explicit open verb with a missing/nonsensical destination should
    # never become a visual task that guesses which site to open.
    s=' '.join(normalized.lower().strip(' .,!?').split())
    return bool(re.fullmatch(r'(?:відкрий|открой|open|зайди|перейди|запусти)(?:\s+(?:на|в|у|до|мені|мне|там|сюди|туда|щось|что-то))*',s))
