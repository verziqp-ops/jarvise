"""Routing only: no hard-coded task sequences or direct program launches."""
import re

def task_kind(text,actions):
    s=text.strip().casefold()
    # Questions and explicit pointing remain read-only.
    if re.match(r'^(?:як|чому|чи|скільки|how|why|как|почему)\b',s):return 'answer'
    if actions:
        if len(actions)==1 and actions[0][0] in ('point','screen'):return actions[0][0]
        return 'task'
    # Natural task phrases not covered by the legacy shortcut grammar.
    if re.match(r'^(?:відсортуй|посортуй|розсортуй|розклади|перемісти|перетягни|організуй|відкрий|відкри|открой|поклади|розмісти|зроби|сделай|перемести|зверни|згорни|сверни|розгорни|закрий|закрой|мінімізуй|переключи|перемкни|arrange|sort|move|open|minimize)\b',s):return 'task'
    return None

def path_points(start,end,steps=12):
    return [tuple(round(a+(b-a)*i/steps) for a,b in zip(start,end)) for i in range(1,steps+1)]
