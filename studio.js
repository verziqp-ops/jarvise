let sound=null,sequence=0,screenData='',micStream,context,looping=false
function cut(){sequence++;sound?.pause();window.speechSynthesis?.cancel()}
async function speak(text){
 cut();let n=sequence
 try{let mode=cfg.tts||'recordings'
 let data=await api('speech',{text,mode,language:cfg.reply,profile:cfg.p,key:mode==='openai'?$('key').value:''})
 if(n!==sequence)return
 if(!data){if(cfg.outputDevice?.id)throw Error('Голоси браузера використовують вихід Windows. Для вибраного пристрою обери Piper, VoiceLab або OpenAI.');return systemSpeak(text)}
 sound=new Audio('data:audio/'+(data.startsWith('UklG')?'wav':'mpeg')+';base64,'+data);if(mode==='piper'&&cfg.p>0){sound.preservesPitch=false;sound.playbackRate=[1,1.02,1.1,.94][cfg.p]}sound.volume=cfg.volume??1;const player=sound;await audioDevices.route(player);if(n===sequence)await player.play()
 }catch(e){fail(e)}
}
function encode(blob){return new Promise((ok,no)=>{let f=new FileReader();f.onload=()=>ok(f.result.split(',')[1]);f.onerror=no;f.readAsDataURL(blob)})}
$('clipAdd').onclick=async()=>{try{let file=$('clip').files[0];if(!file||file.size>6*1024*1024)throw Error('Вибери WAV або MP3 до 6 МБ')
let text=$('match').value.trim();if(!text)throw Error('Вкажи фразу')
if(!confirm('Зберегти запис для «'+text+'»? Попередній запис цієї фрази буде замінено.'))return
await api('clip',{text,profile:cfg.p,media:await encode(file)});$('clipInfo').textContent='Збережено';speak(text)}catch(e){fail(e)}}
$('clipRemove').onclick=async()=>{if(confirm('Видалити запис для цієї фрази?'))try{await api('removeClip',{text:$('match').value.trim(),profile:cfg.p});$('clipInfo').textContent='Видалено'}catch(e){fail(e)}}
$('clipTest').onclick=()=>speak($('match').value.trim())
$('tts').onchange=()=>{if($('tts').value==='openai'&&!confirm('Озвучені тексти надсилатимуться OpenAI навіть у локальному режимі. API платний. Увімкнути?')){$('tts').value=cfg.tts;return}cfg.tts=$('tts').value;save()}
$('pair').onclick=async()=>{try{let x=JSON.parse(await api('pair'));let code=qrcode(0,'M');window.shared=Array.from(crypto.getRandomValues(new Uint8Array(32)),n=>n.toString(16).padStart(2,'0')).join('');code.addData(x.link+'.'+window.shared);code.make();$('qr').innerHTML=code.createImgTag(5,24);$('connection').textContent=x.host+' · відскануй за 2 хвилини'}catch(e){fail(e)}}
$('disconnect').onclick=async()=>{await api('disconnect');$('qr').replaceChildren();$('connection').textContent='Пульт вимкнено'}
$('capture').onclick=async()=>{
 let stream
 try{stream=await navigator.mediaDevices.getDisplayMedia({video:true,audio:false});let v=document.createElement('video');v.srcObject=stream;v.muted=true;await v.play();await new Promise(ok=>setTimeout(ok,250));let c=document.createElement('canvas');c.width=Math.min(v.videoWidth,1600);c.height=c.width*v.videoHeight/v.videoWidth;c.getContext('2d').drawImage(v,0,0,c.width,c.height);$('shot').src=c.toDataURL('image/jpeg',.84);screenData=$('shot').src.split(',')[1];$('remove').hidden=false;$('q').value='Поясни, що на цьому знімку.'}catch(e){fail(e)}finally{stream?.getTracks().forEach(t=>t.stop())}}
$('remove').onclick=()=>{screenData='';$('shot').removeAttribute('src');$('remove').hidden=true}
function wav(samples){
 let b=new ArrayBuffer(44+samples.length*2),d=new DataView(b)
 for(let [i,t] of [[0,'RIFF'],[8,'WAVEfmt '],[36,'data']])for(let j=0;j<t.length;j++)d.setUint8(+i+j,t.charCodeAt(j))
 for(let [i,t] of [[4,b.byteLength-8],[16,16],[24,16000],[28,32000],[40,b.byteLength-44]])d.setUint32(i,t,true)
 for(let [i,t] of [[20,1],[22,1],[32,2],[34,16]])d.setUint16(i,t,true)
 for(let i=0;i<samples.length;i++)d.setInt16(44+i*2,Math.max(-1,Math.min(1,samples[i]))*32767,true)
 return new Blob([b],{type:'audio/wav'})
}
let dictate=false,lastAudio=null,eraseTimer;function halt(){dictate=false;looping=false;document.body.style.setProperty('--level',0);$('inputLevel').value=$('meter').value=0;$('wave').classList.remove('live');micStream?.getTracks().forEach(t=>t.stop());if(context&&context.state!=='closed')context.close();$('wake').textContent='Слухати «Джарвіс»';$('status').textContent='Мікрофон вимкнено'}
$('wake').onclick=async()=>{
 if(looping){dictate=false;return halt()}
 try{
 micStream=await audioDevices.openMic()
 context=new AudioContext({sampleRate:16000});if(context.sampleRate!==16000)throw Error('Не підтримується частота 16 кГц')
 let node=context.createScriptProcessor(2048,1,1),src=context.createMediaStreamSource(micStream)
 let buf=[],silence=0,on=false,processing=false,armed=0,session=context,noise=.002
 looping=true;$('wave').classList.add('live');$('wake').textContent='Вимкнути мікрофон';$('status').textContent=dictate?'Слухаю одну фразу…':'Слухаю локально · Whisper'
 node.onaudioprocess=async e=>{
 if(!looping||session!==context||processing||busy||sound&&!sound.paused||window.speechSynthesis?.speaking)return
 let a=e.inputBuffer.getChannelData(0),power=Math.sqrt(a.reduce((s,x)=>s+x*x,0)/a.length)
 if(!on&&power<.02)noise=noise*.94+power*.06; $('meter').value=$('inputLevel').value=Math.min(1,power*9);document.body.style.setProperty('--level',Math.min(1,power*9));if(power>Math.max(cfg.floor??.006,Math.min(.034,noise*2.7))){on=true;silence=0}else silence++
 buf.push(...a);if(!on){if(buf.length>4096)buf.splice(0,2048);return}
 if(silence<7&&buf.length<400000)return
 processing=true;let recording=wav(buf);buf=[];on=false;silence=0
 try{
 $('status').textContent='Розпізнаю…';let text=await api('transcribe',{mode:cfg.lang,quality:cfg.quality,text:cfg.lexicon,media:await encode(recording)})
 if(!looping||session!==context)return
 let hit=wakeMatch(text)
 if(!hit&&Date.now()>armed&&!dictate){$('status').textContent='Слухаю · скажи «Джарвіс»';return}
 lastAudio=recording;$('retryAudio').hidden=false;clearTimeout(eraseTimer);eraseTimer=setTimeout(()=>{lastAudio=null;$('retryAudio').hidden=true},45000)
 let cmd=hit?text.slice(hit[0].length):text
 if(cmd){const heard=$('heard');heard.hidden=false;heard.textContent='Почув · '+text}
 if(!cmd){armed=Date.now()+7000;$('status').textContent='Слухаю команду · 7 с';return}
 armed=0;if(dictate){dictate=false;halt()};cmd=correctTerms(cmd);$('q').value=cmd
 if(cfg.autoRun&&!screenData&&!$('agent').checked&&cfg.mode!=='cloud'){if(!busy)$('q').value='';await run(cmd)}
 else $('status').textContent='Перевір команду й натисни «Надіслати»'
 }catch(e){halt();fail(e)}finally{processing=false}}
 src.connect(node);node.connect(context.destination)
 }catch(e){halt();fail(e)}
}
function reminders(){
 $('events').replaceChildren();for(let item of cfg.events){let p=document.createElement('p');p.textContent=new Date(item.time).toLocaleString('uk-UA')+' · '+item.title;$('events').append(p);btn('events','Скасувати',()=>{cfg.events=cfg.events.filter(e=>e!==item);save();reminders()})}
}
$('schedule').onclick=()=>{let time=Date.parse($('when').value),title=$('event').value.trim();if(!(time>Date.now())||!title)return fail('Вкажи майбутній час і текст');cfg.events.push({time,title});save();reminders();if(window.Notification&&Notification.permission==='default')Notification.requestPermission()}
setInterval(()=>{let due=cfg.events.filter(e=>e.time<=Date.now());if(!due.length)return;cfg.events=cfg.events.filter(e=>e.time>Date.now());save();reminders();for(let item of due){log('Нагадування',item.title);$('status').textContent=item.title;if(cfg.speak)speak(item.title);if(window.Notification&&Notification.permission==='granted')new Notification('Джарвіс',{body:item.title})}},1000)
$('export').onclick=()=>{let a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify({commands:cfg.macros},null,2)],{type:'application/json'}));a.download='commands.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)}
$('pack').onchange=async()=>{try{let file=$('pack').files[0];if(file.size>60000)throw Error('Ліміт 60 КБ');let pack=JSON.parse(await file.text()).commands
for(let [k,v] of Object.entries(pack))if(!k||norm(k)!==k||k in Object.prototype||find(k)||!Array.isArray(v)||!v.length||v.length>10||!v.every(x=>typeof x==='string'&&Object.hasOwn(actions,x)))throw Error('Неприпустима команда')
if(confirm('Додати або замінити команди? '+Object.keys(pack).join(', '))){Object.assign(cfg.macros,pack);draw();save()}}catch(e){fail(e)}}
let plan=[],runID=0,recording=false,captured=[]
function labels(items){return items.map(id=>actions[id].split('|')[0]).join(' → ')}
function review(items){
 if(!Array.isArray(items)||!items.length||items.length>10||!items.every(id=>typeof id==='string'&&Object.hasOwn(actions,id)))throw Error('ШІ не зміг скласти сценарій із доступних дій.')
 plan=items.slice();$('proposal').hidden=false;$('plan').textContent=labels(plan)
}
$('cancelPlan').onclick=()=>{plan=[];$('proposal').hidden=true}
$('savePlan').onclick=()=>{$('steps').value=plan.map(id=>actions[id].split('|')[0]).join(', ');$('cancelPlan').click();page(2);$('phrase').focus()}
$('runPlan').onclick=()=>{let text=plan.map(id=>actions[id].split('|')[0]).join(', ');$('cancelPlan').click();if(text)run(text)}
$('record').onclick=()=>{recording=!recording;if(recording)captured=[];$('record').textContent=recording?'Завершити запис':'Записати дії зі списку';$('recordHint').textContent=recording?'Натискай кнопки нижче. Дії не виконуються.':''}
function useAction(label){if(!recording)return run(label);captured.push(label);$('steps').value=captured.join(', ');if(captured.length>=10)$('record').click()}
$('agent').onchange=()=>{$('cancelPlan').click();$('q').placeholder=$('agent').checked?'Опиши потрібний сценарій…':'Напиши команду або запитання…'}
$('stop').onclick=()=>{runID++;cut();rec?.abort();$('cancelPlan').click()}
$('theme').onchange=()=>{cfg.theme=$('theme').value;theme();save()}
function theme(){$('theme').value=cfg.theme||'dark';document.body.classList.toggle('light',cfg.theme==='light')}

$('retryAudio').onclick=async()=>{let blob=lastAudio;if(!blob||!confirm('Передати останню репліку та словник назв OpenAI для повторного розпізнавання? Це платний API.'))return
try{let text=await api('retryTranscript',{media:await encode(blob),text:cfg.lexicon,key:$('key').value});$('q').value=text.slice(wakeMatch(text)?.[0].length||0);$('q').focus()}catch(e){fail(e)}}

// WebView2 may issue new device IDs on a new localhost port.
// Only a unique matching label can restore a saved device across origins.
const audioDevices=(()=>{
 const media=navigator.mediaDevices
 const canRoute=typeof HTMLMediaElement.prototype.setSinkId==='function'
 const kinds={inputDevice:'audioinput',outputDevice:'audiooutput'}
 let devices=[],revision=0
 const info=msg=>{$('audioInfo').textContent=msg}
 const closeStream=s=>s?.getTracks().forEach(t=>t.stop())
 function resolve(key){
  const pref=cfg[key]
  if(!pref?.id)return ''
  const list=devices.filter(d=>d.kind===kinds[key])
  const exact=list.find(d=>d.deviceId===pref.id)
  if(exact)return exact.deviceId
  const byName=list.filter(d=>pref.label&&d.label===pref.label)
  return byName.length===1?byName[0].deviceId:null
 }
 async function refresh(){
  if(!media?.enumerateDevices){info('Немає доступу до аудіопристроїв у WebView2.');return}
  const ticket=++revision
  const list=await media.enumerateDevices()
  if(ticket!==revision)return
  devices=list.filter(d=>d.deviceId&&d.deviceId!=='default')
  const messages=[]
  for(const key of Object.keys(kinds)){
   const select=$(key),mic=key==='inputDevice'
   const selected=resolve(key)
   select.replaceChildren(new Option('Як у Windows',''))
   const filtered=devices.filter(d=>d.kind===kinds[key])
   filtered.forEach((d,i)=>select.add(new Option(d.label||((mic?'Мікрофон ':'Вихід ')+(i+1)),d.deviceId)))
   if(selected===null){
    const missing=new Option((cfg[key].label||'Пристрій')+' · недоступний','missing')
    missing.disabled=true;select.add(missing)
    messages.push(mic?'Обраний мікрофон недоступний. Запис зупинено.':'Вихід недоступний. Озвучення призупинено.')
    if(mic&&looping){dictate=false;halt()}
    if(!mic)cut()
   }
   select.value=selected??'missing'
   if(!mic&&!canRoute){select.disabled=true;messages.push('Ця версія WebView2 підтримує тільки вихід Windows.')}
  }
  if(!devices.some(d=>d.label))messages.push('Натисни «Знайти пристрої» та дозволь доступ до мікрофона.')
  info(messages.join(' ')||'Вибір зберігається автоматично.')
 }
 async function openMic(){
  const options={echoCancellation:true,noiseSuppression:true}
  if(cfg.inputDevice?.id){
   await refresh()
   if(resolve('inputDevice')===null&&!devices.some(d=>d.kind==='audioinput'&&d.label)){
    const probe=await media.getUserMedia({audio:true})
    try{await refresh()}finally{closeStream(probe)}
   }
   const id=resolve('inputDevice')
   if(!id)throw Error('Вибери доступний мікрофон у налаштуваннях.')
   options.deviceId={exact:id}
  }
  const stream=await media.getUserMedia({audio:options})
  stream.getAudioTracks()[0]?.addEventListener('ended',()=>{
   if(stream===micStream){dictate=false;halt();info('Мікрофон відключено. Вибери пристрій і ввімкни слухання знову.')}
  })
  refresh().catch(fail)
  return stream
 }
 async function route(player){
  if(!cfg.outputDevice?.id)return
  if(!canRoute)throw Error('Обери «Як у Windows» або онови WebView2.')
  await refresh()
  const id=resolve('outputDevice')
  if(!id)throw Error('Обраний аудіовихід недоступний. Перевір налаштування.')
  try{await player.setSinkId(id)}catch{throw Error('Не вдалося вибрати вихід. Дозволь доступ через «Знайти пристрої».')}
 }
 function install(){
  for(const key of Object.keys(kinds)){
   $(key).onchange=async()=>{
    const id=$(key).value
    const d=devices.find(d=>d.deviceId===id&&d.kind===kinds[key])
    if(id&&!d)return
    cfg[key]=d?{id,label:d.label}:null;save()
    if(key==='inputDevice'&&looping){
     const single=dictate;halt();dictate=single;await $('wake').onclick()
    }
    if(key==='outputDevice')cut()
    await refresh().catch(fail)
   }
  }
  $('refreshAudio').onclick=async()=>{
   let stream
   try{stream=await media.getUserMedia({audio:true});await refresh()}
   catch{info('Дозволь мікрофон у параметрах конфіденційності Windows і повтори пошук.')}
   finally{closeStream(stream)}
  }
  $('testOutput').onclick=async()=>{
   cut();const n=sequence
   const samples=Float32Array.from({length:9600},(_,i)=>.14*Math.sin(2*Math.PI*(i<4800?440:660)*i/16000)*Math.sin(Math.PI*(i%4800)/4800))
   const url=URL.createObjectURL(wav(samples)),player=new Audio(url)
   sound=player
   try{await route(player);if(n===sequence){await player.play();info('Тестовий сигнал на вибраному виході.')}}
   catch(e){info(e.message)}
   finally{setTimeout(()=>URL.revokeObjectURL(url),2000)}
  }
  media?.addEventListener?.('devicechange',()=>refresh().catch(fail))
  refresh().catch(fail)
 }
 return {install,route,openMic}
})()
