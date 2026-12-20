"""Generate original synthetic GUI fixtures; no personal data or screen capture.

Starter dataset for offline experiments, NOT a trained model or realistic Windows benchmark.
"""
import argparse
import json
import random
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont

# Separate held-out phrasing and positions. Each task has a visible target.
CASES=[
    ('Browser',['чуєш відкрий гугл','тіп зайди в браузер','открий інет пліз'],['а можна гугл відкрити через браузер']),
    ('Minimize',['зверни вікно','сверни оце вікно','згорни його'],['зроби шоб це вікно згорнулось']),
    ('Photos',['відкрий фотки','відкрай фото','покажи зображення'],['чуєш де там фотки відкрий']),
    ('Settings',['зайди в настройки','відкрий налаштування','параметри открой'],['мені б настройки глянути']),
    ('Save',['збережи це','сохрани оце','клікни зберегти'],['давай шоб це сохранилось']),
    ('Cancel',['скасуй оце','натисни відміна','отмена тіп'],['нє це не треба скасуй']),
    ('Search',['знайди через пошук','тикни пошук','відкрий пошук'],['чуєш перейди в пошук']),
    ('Notepad',['відкрий блокнот','зайди в нотатник','блокнот открой'],['мені треба нотатник відкрий його']),
]
PROMPT='Choose exactly one visible next GUI action as JSON with action, point (integer 0..1000), target. If no action is requested or target is absent, use say with text. Never invent a target or execute anything.'
def layout(rng,labels,font):
    w,h=960,640
    im=Image.new('RGB',(w,h),rng.choice(['#e8edf4','#202832','#f4eee6']))
    d=ImageDraw.Draw(im)
    dark=im.getpixel((0,0))[0]<100
    d.rounded_rectangle((18,18,w-18,h-18),radius=10,fill='#293544' if dark else '#ffffff',outline='#68778a')
    d.text((40,40),'Desktop sandbox',font=font,fill='#ffffff' if dark else '#253343')
    slots=[(70+x*215,135+y*140) for y in range(3) for x in range(4)]
    rng.shuffle(slots)
    boxes={}
    for name,(x,y) in zip(labels,slots):
        rect=(x,y,x+180,y+84)
        d.rounded_rectangle(rect,radius=9,fill='#465873' if dark else '#d7e3ef',outline='#7e91aa',width=2)
        d.text((x+12,y+29),name,font=font,fill='white' if dark else '#17283c')
        boxes[name]=rect
    return im,boxes

def generate(out):
    out=Path(out)
    out.mkdir(parents=True,exist_ok=True)
    (out/'images').mkdir(exist_ok=True)
    font=ImageFont.truetype('DejaVuSans.ttf',22) if Path('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf').is_file() else ImageFont.load_default(size=22)
    names=[case[0] for case in CASES]
    for split,seed,repeats in [('train',4201,12),('eval',9209,4),('test',11341,3)]:
        rng=random.Random(seed)
        entries=[]
        metadata=[]
        def add(goal,answer,im,box=None):
            rel='images/'+split+'-%04d.png'%len(entries)
            im.save(out/rel)
            entries.append({'image':rel,'conversations':[{'from':'human','value':'<image>\n'+PROMPT+'\nUser goal: '+goal},{'from':'gpt','value':json.dumps(answer,ensure_ascii=False,separators=(',',':'))}]})
            metadata.append({'image':rel,'goal':goal,'expected':answer,'rect':box,'size':list(im.size)})
        for target,train,holdout in CASES:
            phrases=train if split=='train' else holdout
            if split=='test':
                phrases=[f'Could you select {target} for me?',f'Знайди на панелі {target}',f'Мне нужен элемент {target}']
            for i in range(repeats):
                labels=[target]+rng.sample([n for n in names if n!=target],5)
                rng.shuffle(labels)
                im,boxes=layout(rng,labels,font)
                l,t,r,b=boxes[target]
                point=[round((l+r)*500/im.width),round((t+b)*500/im.height)]
                add(phrases[i%len(phrases)],{'action':'click','point':point,'target':target},im,boxes[target])
        for i in range(repeats):
            im,_=layout(rng,rng.sample(names,5),font)
            goal=('не натискай нічого' if split=='train' else 'поки не чіпай екран')
            if split=='test':goal='Leave all buttons alone'
            add(goal,{'action':'say','text':'Не виконую дій.'},im)
            im,_=layout(rng,rng.sample(names,5),font)
            goal=('відкрий невидиму програму Calculator' if split=='train' else 'зайди в калькулятор, його тут нема')
            if split=='test':goal='Click Clock if visible, otherwise ask'
            add(goal,{'action':'say','text':'Покажи потрібне вікно.'},im)
        (out/(split+'.json')).write_text(json.dumps(entries,ensure_ascii=False,indent=2),encoding='utf8')
        (out/(split+'-metrics.json')).write_text(json.dumps(metadata,ensure_ascii=False,indent=2),encoding='utf8')
        print(split,len(entries))
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--out',required=True)
    generate(p.parse_args().out)
