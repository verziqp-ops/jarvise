"""Routing only: no hard-coded task sequences or direct program launches."""
import re

# Recognize the intent, not a Windows shortcut or execution sequence.
_WINDOW_VERB=r'(?:згорни|зверни|сверни|згорнути|звернути|мінімізуй|минимизируй|розгорни|разверни|minimize|maximize)'
_ALL_WINDOWS=r'(?:(?:всі|усі|все|all)\s+(?:вікна|окна|windows)|(?:вікна|окна|windows)\s+(?:всі|усі|все|all))'

def whole_desktop_goal(text):
    s=' '.join(text.casefold().strip(' .,!?').split())
    return bool(re.fullmatch(_WINDOW_VERB+r'\s+(?:(?:мені|мне)\s+)?'+_ALL_WINDOWS,s) or re.fullmatch(r'(?:покажи|відкрий|show)\s+(?:робочий стіл|рабочий стол|desktop)',s))

def task_kind(text,actions):
    s=text.strip().casefold()
    # Questions and explicit pointing remain read-only.
    if re.match(r'^(?:як|чому|чи|скільки|how|why|как|почему)\b',s):return 'answer'
    if re.match(r'^(?:не|ніколи|никогда|do not|don.t)\b',s):return None
    if whole_desktop_goal(s) or re.match(r'^'+_WINDOW_VERB+r'\b',s):return 'task'
    if actions:
        if len(actions)==1 and actions[0][0] in ('point','screen'):return actions[0][0]
        return 'task'
    # Natural task phrases not covered by the legacy shortcut grammar.
    if re.match(r'^(?:відсортуй|посортуй|розсортуй|розклади|перемісти|перетягни|організуй|відкрий|відкри|открой|поклади|розмісти|зроби|сделай|перемести|зверни|згорни|сверни|розгорни|закрий|закрой|мінімізуй|переключи|перемкни|arrange|sort|move|open|minimize)\b',s):return 'task'
    return None

def path_points(start,end,steps=12):
    return [tuple(round(a+(b-a)*i/steps) for a,b in zip(start,end)) for i in range(1,steps+1)]
