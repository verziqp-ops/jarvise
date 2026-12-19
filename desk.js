Object.assign(actions,{
 desktop:"Робочий стіл|рабочий стол|show desktop",minimize:"Згорни вікно|сверни окно|minimize",maximize:"Розгорни вікно|разверни окно|maximize",snapLeft:"Вікно ліворуч|окно слева|snap left",snapRight:"Вікно праворуч|окно справа|snap right",switch:"Перемкни вікно|переключи окно|switch window",tasks:"Всі вікна|все окна|task view",emoji:"Емодзі|эмодзи|emoji",access:"Доступність|доступность|accessibility",keyboard:"Екранна клавіатура|экранная клавиатура|on screen keyboard",project:"Проєктор|проектор|projector",zoomIn:"Збільш екран|увеличь экран|zoom in",zoomOut:"Зменш екран|уменьши экран|zoom out",zoomOff:"Вимкни лупу|выключи лупу|close magnifier",actionCenter:"Швидкі налаштування|быстрые настройки|quick settings",notifications:"Сповіщення|уведомления|notifications",voiceType:"Диктування|диктовка|dictation",clipboard:"Буфер обміну|буфер обмена|clipboard",color:"Кольорові фільтри|цветовые фильтры|color filters",gameBar:"Ігрова панель|игровая панель|game bar",searchPC:"Пошук Windows|поиск windows|windows search",
 network:"Мережа|сеть|network",wifi:"Wi-Fi|вайфай|wifi",bt:"Bluetooth|блютуз",volume:"Мікшер гучності|микшер громкости|volume mixer",audio:"Налаштування звуку|настройки звука|sound settings",display:"Екран|экран|display",wall:"Шпалери|обои|wallpaper",theme:"Теми Windows|темы windows|windows themes",power:"Живлення|питание|power",devices:"Пристрої Windows|устройства windows|devices",storage:"Сховище|хранилище|storage",screenTime:"Частота екрана|частота экрана|refresh rate",watch:"Годинник|часы|clock",camera:"Камера|камеру|camera",calendar:"Google Calendar|календар|календарь|calendar",mail:"Gmail|пошта|почта",translator:"Google Translate|перекладач|переводчик",github:"GitHub|гітхаб|гитхаб",maps:"Google Maps|карти|карты",spotify:"Spotify|спотіфай|спотифай|спотіфі|спотифей|споті фай|споти фай|спотіфая",weather:"Погода|погоду|weather",chatgpt:"ChatGPT|чат джипіті|чат гпт",tele:"Telegram|телеграм",docs:"Google Docs|гугл документи",ytmusic:"YouTube Music|ютуб мьюзик|ютуб музика",drive:"Google Drive|гугл диск",wait1:"Чекати секунду|жди секунду|wait one second",wait3:"Чекати 3 секунди|жди 3 секунды|wait 3 seconds",wait5:"Чекати 5 секунд|жди 5 секунд|wait 5 seconds"})
const locale=()=>({uk:'uk-UA',ru:'ru-RU',en:'en-US'}[cfg.reply]||'uk-UA')
function phrase(k){
 const p=cfg.p
 const lines={
 hello:{uk:profiles.map(x=>x[2]),ru:['Системы готовы. Жду команду.','Сыграем? Погоди… Кто там стучит?','Мяу! Хи-хи, начинаем?','Слушай внимательно. Сначала дело, потом перерыв.'],en:['Systems ready. Awaiting instructions.','Shall we play? Wait… Who’s knocking?','Meow! Ready to go?','Listen carefully. First things first. Then a break.']},
 done:{uk:profiles.map(x=>x[3]),ru:['Готово.','Ой, уже готово. Быстро, правда?','Мур-р, готово!','Готово. Дальше по плану.'],en:['Done.','Already done! Quick, right?','Meow! All done!','Done. On to the next task.']},
 unknown:{uk:'Уточни, яку програму відкрити або яку дію виконати.',ru:'Уточни, что открыть или какое действие выполнить.',en:'Which app or action did you mean?'},
 review:{uk:'Перевір запропоновані дії.',ru:'Проверь предложенные действия.',en:'Review these actions.'},
 empty:{uk:'Нотаток ще немає.',ru:'Заметок пока нет.',en:'No notes yet.'},
 timer:{uk:'Час вийшов!',ru:'Время вышло!',en:'Time is up!'}}
 let v=lines[k][cfg.reply]||lines[k].uk;return Array.isArray(v)?v[p]:v
}
const names={calc:['Калькулятор','Калькулятор','Calculator'],notepad:['Блокнот','Блокнот','Notepad'],files:['Провідник','Проводник','Explorer'],taskmgr:['Диспетчер завдань','Диспетчер задач','Task Manager'],up:['Гучніше','Громче','Volume up'],down:['Тихіше','Тише','Volume down'],play:['Пуск / пауза','Пуск / пауза','Play / pause'],mute:['Звук','Звук','Mute'],next:['Наступний трек','Следующий трек','Next track'],prev:['Попередній трек','Предыдущий трек','Previous track'],settings:['Параметри','Настройки','Settings'],shot:['Знімок екрана','Снимок экрана','Screenshot']}
function actionName(id){let all=actions[id].split('|');let i=['uk','ru','en'].indexOf(cfg.reply);return names[id]?.[i]||(/^[A-Z]/.test(all[0])?all[0]:all[i]||all[0])}
const meanings={spotify:'spotify|спотіфай|спотифай|споті фай|споти фай',
 youtube:'ютуб|ютюб|ютьюб|you tube|youtube',discord:'діскорд|дискорд|діскорт|discord',calc:'калькулятор|calculator|кальк',google:'гугл|google',files:'провідник|проводник|file explorer|мої файли|мои файлы',notepad:'блокнот|notepad|текстовий редактор',settings:'параметри|настройки|налаштування|settings',taskmgr:'диспетчер завдань|диспетчер задач|task manager',shot:'скріншот|скриншот|знімок екрана|снимок экрана|screenshot',up:'гучніше|погромче|громче|голосніше|louder|volume up|turn it up|додай звук|прибавь звук|збільш звук',down:'потише|тихіше|тише|quieter|volume down|turn it down|зменш гучність|зменши гучність|зменши звук|зменш звук|убавь звук|зроби тихіше',next:'наступний трек|наступну пісню|следующая песня|следующий трек|next song|skip song',prev:'попередній трек|предыдущий трек|previous song',play:'паузу|пауза|pause music|resume music|музику на паузу'}
function natural(text){
 let value=norm(text).replace(/[,.!?]/g,' ').replace(/\s+/g,' ').trim()
 if(!value||find(value)||/(^| )(не|нет|ні|not|never|dont|як|как|почему|чому|why|what|how|що|что|без|закрий|закрой|close|знайди|найди|search|видали|удали|delete|або|или|or)( |$)|n't|n’t/.test(value))return ''
 const chunks=value.split(/ (?:і потім|а потім|а затем|и потом|и затем|а потом|and then|і|и|та|and|then|потім|затем) /)
 let results=[]
 for(const c of chunks){
 let k=find(c)
 if(!k){
 const polite=c.replace(/^(?:будь ласка |можеш |можно |можешь |could you |please |пожалуйста |давай |открой |открыть |відкрити |відкрий |включи |запусти |увімкни |open |launch |show |me |the |мені |мне )+/,'').replace(/ (please|будь ласка|пожалуйста)$/,'')
 k=find(polite)
 }
 if(!k){
 let hits=Object.keys(meanings).filter(id=>meanings[id].split('|').some(a=>(' '+c+' ').includes(' '+a+' ')))
 if(hits.length!==1)return ''
 k=hits[0]
 let left=' '+c+' '
 for(let a of meanings[k].split('|').sort((a,b)=>b.length-a.length))left=left.replace(' '+a+' ',' ')
 left=left.replace(/будь ласка|будь ласочка|на комп’ютері|на комп'ютері|на компе|on my computer|could you|would you|can you|для мене|для меня|мог бы ты|for me|дай мені|зроби мені/g,' ')
 if(left.trim().split(/\s+/).some(w=>w&&!/^(ну|ей|ти|ты|давай|будеш|можеш|можешь|можна|можно|мені|мне|там|пожалуйста|відкрий|відкрити|открыть|запустить|запустити|включить|відкриєш|вруби|открой|откроешь|запусти|запустити|покажи|включи|увімкни|зайди|перейди|на|у|в|для|зараз|сейчас|швидко|зроби|сделай|трохи|чуть|немного|музику|музыку|звук|постав|поставь|please|open|go|to|the|start|launch|run|show|me|turn|it|a|bit|make|music|play|now)$/.test(w)))return ''
 }
 results.push(actions[k].split('|')[0])
 }
 return results.join(', ')
}
$('ref').accept='audio/*,.mp3,.m4a,.wav'
async function referenceWav(file){
 let data=await file.arrayBuffer(),ctx=new (window.AudioContext||window.webkitAudioContext)(),buf=await ctx.decodeAudioData(data)
 let rate=22050,len=Math.ceil(buf.duration*rate),out=ctx.createBuffer(1,len,rate),ch=out.getChannelData(0)
 for(let i=0;i<len;i++){let p=i*buf.sampleRate/rate,a=Math.floor(p),b=Math.min(a+1,buf.length-1),v=0;for(let c=0;c<buf.numberOfChannels;c++){let x=buf.getChannelData(c);v+=x[a]*(1-(p-a))+x[b]*(p-a)}ch[i]=v/buf.numberOfChannels}
 let wav=new ArrayBuffer(44+len*2),v=new DataView(wav);let w=(o,s)=>{for(let i=0;i<s.length;i++)v.setUint8(o+i,s.charCodeAt(i))};w(0,'RIFF');v.setUint32(4,36+len*2,true);w(8,'WAVE');w(12,'fmt ');v.setUint32(16,16,true);v.setUint16(20,1,true);v.setUint16(22,1,true);v.setUint32(24,rate,true);v.setUint32(28,rate*2,true);v.setUint16(32,2,true);v.setUint16(34,16,true);w(36,'data');v.setUint32(40,len*2,true);for(let i=0;i<len;i++)v.setInt16(44+i*2,Math.max(-1,Math.min(1,ch[i]))*32767,true);await ctx.close();return new Blob([wav],{type:'audio/wav'})
}
$('saveRef').onclick=async()=>{try{let f=$('ref').files[0];if(!f||f.size>12582912)throw Error('Аудіо до 12 МБ');if(!confirm('Зберегти зразок для '+profiles[cfg.p][0]+' замість попереднього?'))return;let wav=await referenceWav(f);await api('reference',{text:'ref',profile:cfg.p,media:await encode(wav)});$('clipInfo').textContent='Голос збережено';$('ref').value=''}catch(e){fail(e)}}
function dashboard(){
 const filter=document.createElement('input');filter.placeholder='Знайти дію…';filter.style.margin='0 0 12px';$('actions').before(filter);filter.oninput=()=>{let q=filter.value.toLowerCase();Array.from($('actions').children).forEach((b,i)=>b.hidden=!Object.values(actions)[i].toLowerCase().includes(q))}
 if(cfg.checkStart)checkUpdates(false)
 const home=document.querySelector('section'),hero=home.querySelector('.hero')
 const grid=document.createElement('div');grid.className='widgets';home.prepend(grid)
 grid.innerHTML='<div class="tile" data-id="clock"><small>СЬОГОДНІ</small><strong id="now"></strong><span id="today"></span></div><div class="tile" data-id="todo"><small>НАЙБЛИЖЧЕ</small><strong id="nextTime"></strong><span id="nextTitle"></span></div><div class="tile" data-id="control"><small>КЕРУВАННЯ</small><div id="switches"></div></div>'
 hero.dataset.id='voice';grid.prepend(hero)
 let moving;for(let el of grid.children){el.draggable=true;el.ondragstart=()=>moving=el;el.ondragover=e=>e.preventDefault();el.ondrop=e=>{e.preventDefault();if(moving){grid.insertBefore(moving,el);cfg.layout=Array.from(grid.children,i=>i.dataset.id);save();moving=null}}}
 for(let id of cfg.layout||[]){let child=Array.from(grid.children).find(e=>e.dataset.id===id);if(child)grid.append(child)}
 const repaint=()=>{let now=new Date(),event=cfg.events.slice().sort((a,b)=>a.time-b.time)[0];$('now').textContent=now.toLocaleTimeString(locale(),{hour:'2-digit',minute:'2-digit',hour12:false});$('today').textContent=now.toLocaleDateString(locale(),{weekday:'short',month:'short',day:'numeric'});$('nextTime').textContent=event?new Date(event.time).toLocaleTimeString(locale(),{hour:'2-digit',minute:'2-digit'}):'—';$('nextTitle').textContent=event?event.title:'Немає нагадувань'}
 repaint();setInterval(repaint,10000)
 btn('switches',cfg.speak?'Звук увімкнено':'Звук вимкнено',function(){cfg.speak=!cfg.speak;$('speak').checked=cfg.speak;this.textContent=cfg.speak?'Звук увімкнено':'Звук вимкнено';if(!cfg.speak)cut();save()})
 btn('switches','Профіль голосу',()=>page(1))
 $('reply').addEventListener('change',()=>{draw();repaint()})
 $('autoRun').addEventListener('change',()=>{if(cfg.autoRun&&cfg.mode==='cloud')fail('Автонадсилання передає запити до хмари після активації.')})
}
async function checkUpdates(manual){
 try{let v=await api('update');$('updateNote').textContent=v?'Доступна '+v:'Новіших випусків немає'
 if(v)$('updateNote').onclick=async()=>{if(!confirm('Завантажити '+v+' з GitHub та замінити Jarvis.exe після перевірки SHA256?'))return
 try{let tag=await api('update',{text:v});if(tag){$('updateNote').textContent=tag+' готова. Перезапусти застосунок.';$('updateNote').onclick=null}}catch(e){fail(e)}}
 }catch(e){if(manual)fail(e)}
}
$('updates').onclick=()=>checkUpdates(true)
function isNegative(s){return /(^| )(не|нет|ні|not|never|dont|don't|don’t|без|нехай не)( |$)/i.test(s)}
function localText(uk,ru,en){return cfg.reply==='ru'?ru:cfg.reply==='en'?en:uk}
async function intent(raw){
 let s=norm(raw)
 if(['план на сьогодні','план на сегодня','план дня','ранкове зведення','утренняя сводка','daily briefing','my day'].includes(s))return dailyBrief()
 const task=raw.trim().match(/^(?:додай справу|додай завдання|добавь задачу|add (?:a )?task)[: ,]+(.+)/i)
 if(task&&task[1].trim())return addEntry('task',task[1])
 if(['стоп слухання','припини слухати','перестань слушать','stop listening'].includes(s)){shutOff();return phrase('done')}
 if(['тихий режим','без голосу','тихий режим увімкни','silent mode','вимкни тихий режим','выключи тихий режим','turn off silent mode'].includes(s)){
  $('speak').checked=/^(вимкни|выключи|turn off)/.test(s);$('speak').dispatchEvent(new Event('change'));return phrase('done')
 }
 if(!s||isNegative(s)||/^(як |how |що |что |what |как |почему |why |чому )/.test(s))return
 if(/(?:поясни|розбери|проаналізуй|опиши|що на екрані|explain|analy[sz]e)\s+(?:помилку|екран|це|what|the screen|error)?/i.test(raw)){
  if(typeof captureScreen!=='function')return localText('Знімок екрана недоступний','Снимок экрана недоступен','Screen capture is unavailable')
  await captureScreen();
  if(screenData)return answer('Поясни, що видно на екрані та як виправити помилку.',true)
  return localText('Не вдалося отримати знімок екрана','Не удалось получить снимок экрана','I could not capture the screen')
 }
 let fileQuery=raw.trim().match(/^(?:знайди|пошукай|найди|поищи|find|search for)\s+(?:файл|файли|файл\s+з|file|files)?\s*(.+)$/i)
 if(fileQuery&&fileQuery[1]&&!/^(на |в |in |on )?(гугл|google|ютуб|youtube)/i.test(fileQuery[1])){
  let found=[];try{found=JSON.parse(await api('findFile',{text:fileQuery[1].trim()}))}catch{}
  if(!found.length)return localText('Файлів не знайдено','Файлы не найдены','No matching files found')
  return localText('Знайшов файли: '+found.slice(0,5).join(', '),'Нашёл файлы: '+found.slice(0,5).join(', '),'I found: '+found.slice(0,5).join(', '))
 }
 if(/^(скажи |подскажи |скажи мені |please )?(яка зараз година|сколько времени|сколько сейчас времени|which time|what time is it|який час|котра зараз година|который час)$/.test(s))return new Date().toLocaleTimeString(locale())
 if(/^(сьогоднішня дата|дата|сегодняшняя дата|today.s date|date)$/.test(s))return new Date().toLocaleDateString(locale(),{dateStyle:'full'})
 let m=s.match(/^(?:знайди|пошукай|найди|поищи|погугли|search for|search|find) (?:на |в |in |on )?(?:(ютубі|ютубе|youtube|google|гуглі|гугле) )?(.+)/)
 if(m){await api('search',{mode:/ютуб|youtube/.test(m[1])?'video':'web',text:m[2]});return phrase('done')}
 m=raw.match(/^(?:створи документ|создай документ|write document) (.+)/is)
 if(m)return phrase('done')+' '+await api('noteFile',{text:m[1]})
 m=raw.match(/^(?:запомни|remember|запиши нотатку|запиши заметку) (.+)/is)
 if(m){cfg.notes.push(m[1]);cfg.notes=cfg.notes.slice(-100);save();draw();return phrase('done')}
 if(['мои заметки','my notes','мої нотатки'].includes(s))return cfg.notes.join(' • ')||phrase('empty')
 const units={'одну':1,'один':1,'дві':2,'два':2,'две':2,'три':3,'чотири':4,'четыре':4,'п’ять':5,"п'ять":5,'пять':5,'десять':10,one:1,two:2,three:3,four:4,five:5,ten:10}
 m=s.split(' ').map(w=>Object.hasOwn(units,w)?units[w]:w).join(' ').match(/^(?:поставь? |включи |set (?:a )?)?(?:таймер|timer) (?:на |for )?(\d+) (час|годин|хв|мин|сек|hour|min|sec)/)
 if(m){let n=Number(m[1])*(/час|годин|hour/.test(m[2])?3600:/мин|хв|min/.test(m[2])?60:1);if(n>0&&n<=86400)return answer('таймер на '+n+' секунд',true)}
 if(/^(?:відкрий|открой|запусти|open|launch|start|покажи|увімкни|включи) /i.test(raw)){
 const needle=s.replace(/^(launch|start|покажи|включи) /,'')
 if(find(s)||natural(s))return
 let candidates=(await api('apps').then(JSON.parse)).filter(n=>n.toLowerCase()===needle)
 if(candidates.length===1){if(confirm(localText('Відкрити ','Открыть ','Open ')+candidates[0]+'?')){await api('launch',{text:candidates[0]});return phrase('done')}return '×'}
 }
}
function scheduleMacros(){
 let prefix=document.createElement('div');prefix.className='box'
 prefix.innerHTML='<h2>Автозапуск сценарію</h2><label>Сценарій<select id="targetMacro"></select></label><label>Подія<select id="trigger"><option value="time">Щодня у вибраний час</option><option value="online">З’явилась мережа</option><option value="offline">Зникла мережа</option><option value="start">Запуск застосунку</option></select></label><input type="time" id="timeAt"><button id="scheduleIt">Додати</button><div id="rules"></div>'
 $('custom').parentElement.after(prefix)
 cfg.rules??=[]
 function render(){
 $('targetMacro').replaceChildren(...Object.keys(cfg.macros).map(k=>new Option(k,k)));$('rules').replaceChildren()
 cfg.rules.forEach((r,i)=>btn('rules',r.k+' · '+(r.time||r.ev)+' ×',()=>{cfg.rules.splice(i,1);save();render()}))}
 new MutationObserver(render).observe($('custom'),{childList:true})
 $('scheduleIt').onclick=()=>{let k=$('targetMacro').value,ev=$('trigger').value,time=ev==='time'?$('timeAt').value:null;if(!k||ev==='time'&&!time)return fail('Вибери сценарій і час');if(confirm(labels(cfg.macros[k])+' · Автозапуск без підтвердження?')){cfg.rules.push({k,ev,time,steps:JSON.stringify(cfg.macros[k])});save();render()}}
 function event(ev){let d=new Date(),now=d.toTimeString().slice(0,5);for(let r of cfg.rules)if(ev===r.ev&&(ev!=='time'||r.time===now&&r.day!==d.toDateString())&&r.steps===JSON.stringify(cfg.macros[r.k])&&!busy&&!screenData&&!$('agent').checked){r.day=d.toDateString();save();run(r.k)}}
 render();event('start');window.addEventListener('online',()=>event('online'));window.addEventListener('offline',()=>event('offline'));setInterval(()=>event('time'),10000)
}
function suggest(s){
 if(!s||isNegative(s)||/[?]/.test(s)||/(що|что|как |чому |how |what |why |закр|close|знайди|найд|search|\bor |або|или )/.test(s))return null
 let words=s.toLowerCase().replace(/[^a-zа-яіїєґё0-9 ]/giu,' ').split(/\s+/).filter(Boolean)
 if(words.length>9)return null
 let keys=Object.keys(meanings).filter(k=>meanings[k].split('|').some(w=>w.length>=5&&(' '+words.join(' ')+' ').includes(' '+w+' ')))
 return keys.length===1?keys:null
}
function correctTerms(t){return t.replace(/(?:ютуб|ютюб|ютьюб|you tube)(?![а-яії])/gi,'YouTube').replace(/д[іи]скорд(?![а-яії])/gi,'Discord').replace(/гугл(?![а-яії])/gi,'Google')}

async function boot(){
 const dialog=$('startup')
 dialog.oncancel=e=>e.preventDefault()
 try{
  for(;;){
   let n=Number(await api('boot'))
   if(n===100){dialog.close();return}
   if(!dialog.open)dialog.showModal()
   if(n>0){$('loading').value=n;$('startupNote').textContent='Розпаковую в JarvisData поруч із програмою · '+n+'%'}
   await new Promise(resolve=>setTimeout(resolve,220))
  }
 }catch(e){
  $('loading').hidden=true
  $('startupNote').textContent=e.message+' Перевір вільне місце й доступ до папки. Закрий програму та спробуй ще раз.'
  if(!dialog.open)dialog.showModal()
  throw e
 }
}
function workspace(){
 setupDaily()
 const home=document.querySelector('section'),grid=home.querySelector('.widgets')
 const icons=[
 'M3 10 12 3 21 10V21H15V14H9V21H3Z',
 'M3 10V14M7 6V18M12 3V21M17 7V17M21 10V14',
 'M5 7 10 12 5 17M13 17H20',
 'M3 7H9M13 7H21M3 17H13M17 17H21M9 4V10H13V4ZM13 14V20H17V14Z',
 'M11 17H3V4H17V7M6 21H11M8 17V21M15 10H22V21H15ZM18 18H19',
 'M4 17H20L18 14V10A6 6 0 0 0 6 10V14ZM10 20Q12 22 14 20M12 2V4',
 'M11 4H4V20H11M9 12H21M17 8L21 12L17 16']
 function icon(path){return '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="'+path+'"/></svg>'}
 document.querySelectorAll('aside button').forEach((b,i)=>{
  let label=b.textContent;b.title=label;b.setAttribute('aria-label',label)
  b.innerHTML=icon(icons[i])+'<span></span>';b.lastChild.textContent=label
 })
 $('collapse').innerHTML=icon('M3 4H21V20H3ZM9 4V20')
 function fold(){
  document.body.classList.toggle('fold',!!cfg.fold)
  $('collapse').title=cfg.fold?'Розгорнути меню':'Згорнути меню'
  $('collapse').setAttribute('aria-label',$('collapse').title)
 }
 fold();$('collapse').onclick=()=>{cfg.fold=!cfg.fold;fold();save()}
 home.prepend($('tabs'),$('picker'))
 buildConsole(grid)
 const panels={history:'Історія',voice:'Голос',clock:'Годинник',todo:'Нагадування',control:'Керування',quick:'Швидкі дії'}
 cfg.hiddenWidgets??=['clock','todo','quick']
 function widgets(){
  for(let w of [...grid.children,$('quick')])w.hidden=cfg.hiddenWidgets.includes(w.dataset.id||w.id)
  grid.hidden=Array.from(grid.children).every(w=>w.hidden)
 }
 for(let [id,label] of Object.entries(panels)){
  let el=document.createElement('label'),input=document.createElement('input')
  input.type='checkbox';input.checked=!cfg.hiddenWidgets.includes(id)
  input.onchange=()=>{cfg.hiddenWidgets=cfg.hiddenWidgets.filter(k=>k!==id);if(!input.checked)cfg.hiddenWidgets.push(id);widgets();$('liveStatus').hidden=!cfg.hiddenWidgets.includes('voice');save()}
  el.append(input,' '+label);$('picker').append(el)
 }
 $('edit').onclick=()=>{$('picker').hidden=!$('picker').hidden}
 const tabs=Array.from($('tabs').querySelectorAll('button')).slice(0,4)
 function tab(n){
  tabs.forEach((b,i)=>{b.classList.toggle('current',i===n);b.setAttribute('aria-pressed',i===n)})
  home.classList.toggle('chat',n===2);home.classList.toggle('overview',n===0)
  $('board').hidden=n!==1
  $('daily').hidden=n!==3
  if(n===3)renderDaily()
  $('edit').hidden=n!==0
  $('picker').hidden=true
  grid.hidden=$('quick').hidden=n!==0
  if(n===0)widgets()
  if($('liveStatus'))$('liveStatus').hidden=n===0&&!cfg.hiddenWidgets.includes('voice')
  $('more').hidden=n===2
  $('historyHeading').firstChild.textContent=n===2?'Діалог':'Останні репліки'
  $('clear').hidden=n!==2
  $('historyHeading').hidden=n===0;$('log').hidden=n===0
  if(n===2)$('q').focus()
 }
 tabs.forEach((b,i)=>b.onclick=()=>tab(i))
 $('more').onclick=()=>tab(2)
 $('capture').parentNode.append($('agent').parentNode)
 const bar=$('mode').parentNode
 bar.classList.add('tools')
 $('historyHeading').append($('clear'))
 bar.append($('mode'),$('timer'),$('stop'),$('wake'),$('capture'),$('retryAudio'),$('remove'))
 const volume=document.createElement('label')
 volume.className='row volume'
 volume.innerHTML='Голос <input aria-label="Гучність голосу" type="range" min="0" max="100"><output></output>'
 const slider=volume.querySelector('input')
 slider.value=Math.round((cfg.volume??1)*100)
 slider.oninput=()=>{cfg.volume=slider.value/100;volume.lastChild.textContent=slider.value+'%';if(sound)sound.volume=cfg.volume}
 slider.onchange=save;slider.oninput()
 $('switches').after(volume)
 $('speak').addEventListener('change',()=>{$('switches').firstChild.textContent=cfg.speak?'Звук увімкнено':'Звук вимкнено';if(!cfg.speak)cut()})
 const status=document.createElement('small');status.id='liveStatus';status.role='status'
 $('tabs').querySelector('.grow').after(status)
 const sync=()=>{status.textContent=$('status').textContent;status.hidden=home.classList.contains('overview')&&!cfg.hiddenWidgets.includes('voice');status.classList.toggle('listening',looping)}
 new MutationObserver(sync).observe($('status'),{childList:true});sync()
 cfg.pins??=['calc','notepad','files','play']
 function renderPins(){
  const options=new Map(Object.keys(actions).map(k=>[k,actionName(k)]))
  for(const macro of Object.keys(cfg.macros))options.set('@'+macro,macro)
  $('choice').replaceChildren(...Array.from(options,([k,v])=>new Option(v,k)))
  $('pins').replaceChildren()
  for(const key of cfg.pins){
   if(!options.has(key))continue
   const row=document.createElement('div');row.className='row'
   let name=options.get(key)
   let b=btn('pins',name,()=>{if(!$('agent').checked&&!screenData)run(key.startsWith('@')?key.slice(1):actions[key].split('|')[0]);else fail('Спочатку зніми вкладення або вимкни створення сценарію.')})
   b.className='grow'
   let rm=btn('pins','×',()=>{cfg.pins=cfg.pins.filter(k=>k!==key);renderPins();save()})
   rm.setAttribute('aria-label','Відкріпити '+name)
   row.append(b,rm);$('pins').append(row)
  }
 }
 $('pin').onclick=()=>{let k=$('choice').value;if(k&&!cfg.pins.includes(k)){cfg.pins.push(k);renderPins();save()}}
 new MutationObserver(renderPins).observe($('custom'),{childList:true})
 renderPins();tab(0)
 const calibration=document.createElement('div')
 calibration.className='row'
 calibration.innerHTML='<button id="calibrate">Виміряти шум</button><button id="autoNoise">Автоматично</button><small id="noiseInfo"></small>'
 $('audioInfo').after(calibration)
 const noiseInfo=()=>{$('noiseInfo').textContent=cfg.floor?'Поріг · '+Math.round(20*Math.log10(cfg.floor))+' дБ':'Автоматична чутливість'}
 noiseInfo()
 $('autoNoise').onclick=()=>{delete cfg.floor;noiseInfo();save()}
 $('calibrate').onclick=async()=>{
  if(looping)return fail('Спочатку зупини прослуховування.')
  let stream,ctx
  try{
   $('calibrate').disabled=$('autoNoise').disabled=true
   cut();stream=await audioDevices.openMic();ctx=new AudioContext();await ctx.resume()
   let node=ctx.createAnalyser(),samples=new Float32Array(node.fftSize),levels=[]
   ctx.createMediaStreamSource(stream).connect(node)
   $('noiseInfo').textContent='Зачекай 3 секунди в тиші…'
   for(let i=0;i<30;i++){
    await new Promise(r=>setTimeout(r,100));node.getFloatTimeDomainData(samples)
    levels.push(Math.sqrt(samples.reduce((s,x)=>s+x*x,0)/samples.length))
   }
   let floor=levels.sort((a,b)=>a-b)[23]
   if(!floor)throw Error('Мікрофон не отримує сигналу.')
   cfg.floor=Math.max(.003,Math.min(.06,floor*2.8));save()
  }catch(e){fail(e)}finally{
   stream?.getTracks().forEach(t=>t.stop());ctx?.close()
   $('calibrate').disabled=$('autoNoise').disabled=false;noiseInfo()
  }
 }
}

function dayKey(offset=0){
 const d=new Date()
 d.setDate(d.getDate()+offset)
 return [d.getFullYear(),d.getMonth()+1,d.getDate()].join('-')
}
function todayAgenda(){
 const today=new Date().toDateString()
 return cfg.events.filter(e=>new Date(e.time).toDateString()===today).sort((a,b)=>a.time-b.time)
}
function dailyBrief(){
 const tasks=cfg.tasks.filter(t=>!t.done),events=todayAgenda()
 const pending=cfg.habits.filter(h=>!h.days.includes(dayKey()))
 const lines=[new Date().toLocaleDateString(locale(),{weekday:'long',day:'numeric',month:'long'})]
 if(!tasks.length&&!events.length&&!pending.length)lines.push(localText('На сьогодні все виконано','На сегодня всё выполнено','All clear for today'))
 if(events.length)lines.push(localText('Далі о ','Дальше в ','Next at ')+new Date(events[0].time).toLocaleTimeString(locale(),{hour:'2-digit',minute:'2-digit'})+' '+events[0].title)
 if(tasks.length)lines.push(localText('Залишилося справ','Осталось дел','Tasks remaining')+' — '+tasks.length+'. '+tasks.slice(0,3).map(t=>t.name).join(', '))
 if(pending.length)lines.push(localText('Звички','Привычки','Habits')+' — '+pending.slice(0,3).map(h=>h.name).join(', '))
 return lines.join('. ')+'.'
}
function addEntry(type,value){
 let list=cfg[type+'s'],name=value.trim()
 if(!name||name.length>300||list.length>=100)throw Error('Введи до 300 символів. У списку може бути до 100 записів.')
 list.push(type==='task'?{name,done:false}:type==='habit'?{name,days:[]}:name)
 save();draw();return phrase('done')
}
function renderDaily(){
 $('briefText').textContent=dailyBrief()
 $('agenda').replaceChildren()
 for(const e of todayAgenda()){
  const line=document.createElement('p')
  line.textContent=new Date(e.time).toLocaleTimeString(locale(),{hour:'2-digit',minute:'2-digit'})+'   '+e.title
  $('agenda').append(line)
 }
 for(let type of ['task','habit','note']){
  const list=cfg[type+'s'],target=type+'List'
  $(target).replaceChildren()
  list.forEach((item,index)=>{
   const row=document.createElement('div'),label=document.createElement('label')
   row.className='row entry';label.className='grow'
   if(type==='note')label.textContent=item
   else{
    const check=document.createElement('input')
    check.type='checkbox'
    check.checked=type==='task'?item.done:item.days.includes(dayKey())
    check.onchange=()=>{
     if(type==='task')item.done=check.checked
     else item.days=check.checked?[...item.days,dayKey()].slice(-366):item.days.filter(d=>d!==dayKey())
     save();renderDaily()
    }
    label.append(check,' '+item.name)
    if(type==='habit'){
     let start=check.checked?0:1,n=0
     const days=new Set(item.days)
     while(days.has(dayKey(-start-n)))n++
     let streak=document.createElement('small');streak.textContent='  ·  Днів поспіль — '+n
     label.append(streak)
    }
   }
   const rm=btn(target,'×',()=>{if(confirm('Видалити цей запис?')){list.splice(index,1);save();draw()}})
   rm.setAttribute('aria-label','Видалити запис')
   row.append(label,rm);$(target).append(row)
  })
 }
}
function setupDaily(){
 cfg.tasks??=[];cfg.habits??=[]
 for(const kind of ['note','task','habit']){
  $(kind+'Form').onsubmit=e=>{
   e.preventDefault()
   try{let input=$(kind+'Name');addEntry(kind,input.value);input.value='';$('err').textContent=''}catch(e){fail(e)}
  }
 }
 $('brief').onclick=()=>speak(dailyBrief().slice(0,1200))
 let last=dayKey()
 setInterval(()=>{if(last!==dayKey()){last=dayKey();renderDaily()}},15000)
 new MutationObserver(renderDaily).observe($('events'),{childList:true})
}

const recent=[]
let historyFilter='all'
function paintHistory(){
 const list=$('recent')
 if(!list)return
 list.replaceChildren()
 for(let item of recent.filter(r=>historyFilter==='all'||r.kind===historyFilter)){
  const line=document.createElement('div'),title=document.createElement('div'),detail=document.createElement('p'),time=document.createElement('time')
  line.className='past '+item.kind;time.textContent=item.time
  title.textContent=item.title;detail.textContent=item.result
  detail.title=item.result;title.title=item.title
  line.append(time,title,detail);list.append(line)
 }
 if(!list.childElementCount){
  let empty=document.createElement('p')
  empty.textContent=historyFilter==='error'?'Помилок немає':'Поки немає записів.'
  list.append(empty)
 }
}
function addHistory(title,result='Виконую…',kind='command'){
 const item={title,result,kind,time:new Date().toLocaleTimeString('uk-UA',{hour:'2-digit',minute:'2-digit'})}
 recent.unshift(item);recent.splice(50);paintHistory();$('recent').scrollTop=0
 return item
}
function finishHistory(item,result,error){
 item.result=result;if(error)item.kind='error';paintHistory()
}
function buildConsole(grid){
 const history=document.createElement('div')
 history.className='tile';history.dataset.id='history'
 history.innerHTML='<div class="row head"><h2 class="grow">Історія команд</h2><div id="filters"></div></div><div id="recent" role="log"></div>'
 grid.prepend(history)
 for(let [id,name] of Object.entries({all:'Усі',command:'Команди',error:'Помилки',system:'Система'})){
  let b=btn('filters',name,()=>{
   historyFilter=id;for(let el of $('filters').children)el.classList.toggle('selected',el===b)
   paintHistory()
  })
  b.classList.toggle('selected',id==='all')
 }
 addHistory('Джарвіс готовий',phrase('hello'),'system')
 const box=$('switches').parentElement
 box.querySelector('small').outerHTML='<h2>Панель керування</h2>'
 $('switches').hidden=true
 const controls=document.createElement('div')
 controls.id='consoleControls'
 controls.innerHTML='<label>Режим звертання<input type="checkbox" id="prefixMode"></label><label>Тихий режим<input type="checkbox" id="silentMode"></label><label>Анімація голосу<input type="checkbox" id="moveOrb"></label><label>Слухати після запуску<input type="checkbox" id="startAlways"></label>'
 $('switches').before(controls)
 $('silentMode').checked=!cfg.speak
 $('silentMode').onchange=()=>{$('speak').checked=!$('silentMode').checked;$('speak').dispatchEvent(new Event('change'))}
 $('speak').addEventListener('change',()=>{$('silentMode').checked=!cfg.speak})
 $('moveOrb').checked=cfg.motion!==false
 document.body.classList.toggle('still',cfg.motion===false)
 $('moveOrb').onchange=()=>{cfg.motion=$('moveOrb').checked;document.body.classList.toggle('still',!cfg.motion);save()}
 $('startAlways').onchange=()=>{$('autoListen').checked=$('startAlways').checked;$('autoListen').onchange()}
 const hero=grid.querySelector('.hero')
 const orb=document.createElement('div');orb.className='orb';orb.innerHTML='<i></i><i></i><i></i><i></i><i></i>'
 hero.prepend(orb)
 const voice=document.createElement('button');voice.id='changeVoice';voice.onclick=()=>page(1)
 hero.append(voice);voice.append($('who'))
 voice.title='Змінити профіль голосу'
 $('edit').title='Приховати або показати віджети'
 const name=document.createElement('span');name.className='wordmark';name.textContent='Джарвіс'
 $('title').before(name)
 const menu=document.querySelector('aside')
 menu.querySelector('b').innerHTML='<i><svg viewBox="0 0 32 32" fill="none" stroke="currentColor" stroke-width="3.3" stroke-linecap="round"><path d="M8 15v4m5-10v14m6-17v20m5-14v8"/></svg></i>'
 const buttons=menu.querySelectorAll('button')
 ;[0,2,1,5,4,3].forEach((k,i)=>buttons[k].style.order=i)
 menu.querySelector('.grow').style.order=7;$('quit').style.order=9
 const micSettings=document.createElement('button')
 micSettings.id='tune';micSettings.textContent='Мій голос';micSettings.onclick=()=>{page(3);$('listenSettings').scrollIntoView()}
 $('tabs').append(micSettings)
}
