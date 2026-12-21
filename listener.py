"""Local control plane: never infer consent from free-form dialogue."""
import re
from live_actions import is_stop

APPROVE={'підтверджую','подтверждаю','підтвердити','подтвердить','confirm'}
STATUS={'статус','що робиш','що ти робиш','як справи із завданням','як завдання','що з завданням','чи готово','ти ще працюєш','що зараз робиш','що ти зараз робиш','що зараз відбувається','как задача','что делаешь','что ты делаешь','ты еще работаешь','готово ли','status','what are you doing','are you done'}
REPLACE=re.compile(r'^(?:(?:ні|нє|нет|no)[, ]+)?(?:заміни завдання|зміни завдання|замість цього|нове завдання|краще зроби|не це[,]? а|замени задачу|измени задачу|вместо этого|лучше сделай|replace task)\s*[:,]?\s+(.+)$',re.I)
AMEND=re.compile(r'^(?:(?:і|а|ну)[, ]+)?(?:додай до завдання|додай ще|ще додай|уточнення|доповни завдання|також зроби|добавь к задаче|добавь ещё|уточнение|also add)\s*[:,]?\s+(.+)$',re.I)

def route(text,active=False,pending=False):
    raw=text.strip()
    normalized=' '.join(raw.lower().strip(' .,!?').split())
    if is_stop(raw):return 'stop',''
    if normalized in ('пауза','призупини','на паузу','приостанови','pause'):return 'pause',''
    if normalized in ('продовжуй','продовжи','продолжай','возобнови','resume'):return 'resume',''
    if normalized in APPROVE:return ('approve' if pending else 'no_pending'),''
    if normalized in STATUS:return 'status',''
    if normalized in ('попереднє завдання','що було минулого разу','що було попереднім завданням','прошлая задача','предыдущая задача','last task'):return 'recall',''
    if normalized in ('привіт','привет','hello','дякую','спасибо','thanks'):return 'greeting',normalized
    match=REPLACE.fullmatch(raw)
    if match:return 'replace',match[1].strip()
    match=AMEND.fullmatch(raw)
    if match and active:return 'amend',match[1].strip()
    if active:return 'busy',raw
    return 'task',raw

def release_idle(now,last,active,retired,seconds=90):
    return not active and not retired and now-last>=seconds
