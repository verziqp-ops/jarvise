"""Local fast-path normalization and validated, non-executing model intents."""
import json
import re

LEAD=r'(?:джарвіс|джарвис|jarvis|freefall|фріфолл?|слухай|чуєш|дивись|дивися|давай|ну|тіп|тіпа|типу|короче|будь ласка|можеш|можна|пожалуйста|можешь)'
SITE=r'(?:гугл[еаі]?|google|ютуб[еі]?|ютюб|youtube|телеграм|telegram|discord|діскорд|дискорд|спотіфай|spotify)'
OPEN=r'(?:відкрий|відкрац|відкрай|відкраї|відкри|відкрій|відкрити|открой|откри|открыть|open|запусти|зайди|перейди)'
NEGATIVE=r'(?:не|ніколи|никогда|не треба|не потрібно|do not|don.t)'
def normalize(text):
    raw=text.strip()
    s=re.sub(r'^(?:'+LEAD+r'[, ]+)+','',raw,flags=re.I)
    if re.match(r'^'+NEGATIVE+r'\s',s,re.I):return s
    match=re.fullmatch(OPEN+r'\s+(?:(?:мені|мне|там|в|у|на|до)\s+)*('+SITE+r')[ .,!?]*',s,re.I)
    if match:
        site=match[1].lower()
        site=re.sub(r'^гугл[еаі]$','гугл',site)
        site=re.sub(r'^ютуб[еі]$','ютуб',site)
        return 'відкрий '+site
    if '?' in raw:return raw
    m=re.fullmatch(r'(?:найди|знайди|пошукай|поищи|покажи)\s+(?:(?:мені|мне|там)\s+)*(?:фотку|фоточку|фото|картинку|зображення)\s+(.+)',s,re.I)
    if m:return 'знайди фото '+m[1]
    m=re.fullmatch(r'(?:зроби|сделай)\s+(?:(?:звук|гучність|громкость)\s+)?(?:трохи|трошки|чуть|потроху)?\s*(тихіше|гучніше|тише|громче)[ .!]*',s,re.I)
    if m:return m[1].lower()
    m=re.fullmatch(r'(?:тикни|ткни|клацни|клікни|кликни|нажми|натисни)\s+(?:на\s+)?(.+)',s,re.I)
    if m and m[1].lower() not in ('тут','here','здесь'):return 'натисни '+m[1]
    return s or raw

def validate_intent(raw):
    """A model never supplies input coordinates, commands, approval or scope."""
    try:
        data=json.loads(raw)
        if not isinstance(data,dict) or set(data)!={'kind'}:return 'clarify'
        return data['kind'] if data['kind'] in ('task','answer','clarify') else 'clarify'
    except (ValueError,TypeError):return 'clarify'
