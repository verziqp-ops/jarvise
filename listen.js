// Microphone state, spoken prefixes and speaker enrolment. Send audio only to
// the local recognition endpoint. Calibration never enters the command router.
let voiceEpoch=0,armingUntil=0,opening=false,training=null,pressKey=false
let worker,serial=0,dictate=false,lastAudio=null,eraseTimer,syntheticSpeech=false
const pending=new Map()
const statusText=t=>{$('status').textContent=t}
const defaultWords='Джарвіс, Джарвис, Jarvis'
function words(){return (cfg.wakeWords||defaultWords).split(',').map(w=>w.trim()).filter(Boolean)}
function wakeMatch(text){
 const aliases=words()
 if(aliases.some(a=>/^(?:джарв[іи]с|jarvis)$/i.test(a)))aliases.push('джарвес','джарвіз','джарвиз','джар віс','джар вис','джарвiс','джарвіc')
 const rx=aliases.sort((a,b)=>b.length-a.length).map(s=>s.replace(/[.*+?^$()|[\]\\]/g,'\\$&').replace(/\s+/g,'\\s+')).join('|')
 return text.match(new RegExp('^\\s*(?:(?:гей|эй|hey)[, ]+)?(?:'+rx+')(?=$|[\\s,:.!?–—-])[\\s,:.!?–—-]*','iu'))
}
function idleLabel(){
 if(!looping)return 'Мікрофон вимкнено'
 if(dictate)return pressKey?'Слухаю, поки тримаєш F9':'Слухаю одну фразу…'
 return cfg.prefix?'Слухаю · «'+words()[0]+'»':'Слухаю без звертання'
}
function syncMic(){
 $('wake').textContent=looping||opening?'Зупинити слухання':'Слухати «'+words()[0]+'»'
 $('micSwitch').classList.toggle('listening',looping)
 $('micSwitch').setAttribute('aria-pressed',String(looping))
 $('micSwitch').title=$('wake').textContent
 $('micSwitch').setAttribute('aria-label',$('wake').textContent)
 $('mic').textContent=looping?'Вимкнути мікрофон':'Одна фраза'
 $('autoListen').checked=!!cfg.autoListen
 $('startAlways').checked=!!cfg.autoListen
 $('prefixMode').checked=cfg.prefix
 $('levelState').textContent=looping?'Мікрофон активний':'Мікрофон вимкнено'
 statusText(idleLabel())
}
function halt(){
 voiceEpoch++;opening=false;looping=false;dictate=false;pressKey=false;armingUntil=0
 document.body.style.setProperty('--level',0)
 $('inputLevel').value=$('meter').value=0;$('wave').classList.remove('live')
 micStream?.getTracks().forEach(t=>t.stop());micStream=null
 if(context&&context.state!=='closed')context.close()
 syncMic()
}
function shutOff(){
 cfg.autoListen=false;halt();save()
}
function forgetWorker(){
 worker?.terminate();worker=null
 for(const p of pending.values())p.reject(Error('Зупинено'))
 pending.clear()
}
function embedding(samples){
 if(!worker){
  worker=new Worker('/speaker.js')
  worker.onmessage=({data:{id,vector,error}})=>{
   let job=pending.get(id);pending.delete(id)
   if(job)error?job.reject(Error(error)):job.resolve(vector)
  }
  worker.onerror=()=>forgetWorker()
 }
 const id=++serial
 return new Promise((resolve,reject)=>{pending.set(id,{resolve,reject});worker.postMessage({id,audio:samples})})
}
function center(vectors){
 const c=vectors[0].map((_,i)=>vectors.reduce((sum,v)=>sum+v[i],0))
 const n=Math.hypot(...c)
 return c.map(x=>x/n)
}
function similarity(a,b){return a.reduce((s,x,i)=>s+x*b[i],0)}
const readLines=()=>[
 words()[0]+localText(', відкрий калькулятор, будь ласка.',', открой калькулятор, пожалуйста.',', open the calculator please.'),
 localText('Відкрий Spotify і потім відкрий Google.','Открой Spotify и затем открой Google.','Open Spotify and then open Google.'),
 localText('Скажи, котра зараз година.','Скажи, который сейчас час.','Tell me what time it is.'),
 localText('Покажи мій план на сьогодні.','Покажи мой план на сегодня.','Show my plans for today.'),
 localText('Зроби музику трохи тихіше.','Сделай музыку немного тише.','Turn down the music a little.'),
 words()[0]+localText(', запусти блокнот і провідник.',', запусти блокнот и проводник.',', open Notepad and File Explorer.')
]
function scoreLine(target,heard){
 const clean=s=>correctTerms(s).toLowerCase().replace(/[^\p{L}\p{N}]/gu,'')
 const a=clean(target),b=clean(heard)
 let row=Array.from({length:b.length+1},(_,i)=>i)
 for(let i=0;i<a.length;i++){
  const next=[i+1]
  for(let j=0;j<b.length;j++)next.push(Math.min(row[j]+(a[i]===b[j]?0:1),next[j]+1,row[j+1]+1))
  row=next
 }
 return Math.max(0,1-row[b.length]/Math.max(1,a.length,b.length))
}
function profileStatus(){
 let p=cfg.enrolled
 $('voiceOnly').disabled=!p
 $('voiceOnly').checked=!!cfg.voiceOnly
 $('deleteVoice').disabled=!p
 $('profileStatus').textContent=p?'6 фраз · збіг тексту '+p.accuracy+'% · '+new Date(p.date).toLocaleDateString('uk-UA'):'Профіль ще не створено'
}
function displayStep(){
 const n=training.vectors.length
 $('lessonCount').textContent='Калібрування голосу   /   '+Math.min(n+1,6)+' з 6'
 $('lessonProgress').value=n
 $('sampleLine').textContent=training.lines[n]||'Профіль готовий'
 $('recordSample').textContent=n===6?'Зберегти профіль':'Читати фразу'
 $('recordSample').disabled=false
}
function endTraining(){
 const resume=training?.resume
 training=null;halt();$('lesson').close()
 if(resume)startMic(false)
}
async function captureSample(pcm,epoch){
 let current=training
 $('sampleInfo').textContent='Порівнюю вимову й текст…'
 try{
  const [v,heard]=await Promise.all([embedding(pcm),recognize(pcm,cfg.reply==='uk'?'uk-UA':cfg.reply==='ru'?'ru-RU':'en-US')])
  if(epoch!==voiceEpoch||!current||current!==training)return
  const n=current.vectors.length,score=scoreLine(current.lines[n],heard)
  if(score<.35)throw Error('Почув «'+heard+'». Повтори фразу повільніше.')
  if(n&&similarity(v,center(current.vectors))<.39)throw Error('Голос відрізняється. Усунь сторонні звуки та повтори.')
  current.vectors.push(v);current.scores.push(score)
  $('sampleInfo').textContent='Почув «'+heard+'» · збіг тексту '+Math.round(score*100)+'%'
 }catch(e){if(current===training)$('sampleInfo').textContent=e.message}
 finally{if(current===training&&epoch===voiceEpoch){halt();displayStep()}}
}
function recognize(pcm,mode=cfg.lang){
 const extra=cfg.lexicon.split(',').map(x=>x.trim()).filter(x=>!defaultWords.includes(x)&&!['Spotify','Google'].includes(x))
 const hints=(words()[0]+', відкрий. Джарвис, открой. Jarvis, open. Spotify, Google. '+[...new Set([...words().slice(1),...extra])].join(', ')).slice(0,270)
 return encode(wav(pcm)).then(media=>api('transcribe',{mode,quality:(!dictate&&cfg.fastCommands!==false)?'base':cfg.quality,text:hints,media}))
}
function listenReady(){
 $('sensitivity').oninput=()=>{$('thresholdText').textContent=$('sensitivity').value+'%'}
 $('checkAgain').checked=cfg.checkAgain!==false
 $('checkAgain').onchange=()=>{cfg.checkAgain=$('checkAgain').checked;save()}
 cfg.prefix??=true
 $('wakeNames').value=cfg.wakeWords||defaultWords
 $('applyNames').onclick=()=>{
  let names=$('wakeNames').value.split(',').map(n=>n.trim().replace(/\s+/g,' ')).filter(Boolean)
  if(!names.length||names.length>6||names.some(s=>!/^[\p{L}\p{N}][\p{L}\p{N} ’'-]{1,29}$/u.test(s)))return fail('Вкажи від 1 до 6 звертань по 2–30 символів.')
  cfg.wakeWords=names.join(', ');$('wakeNames').value=cfg.wakeWords
  $('err').textContent='';armingUntil=0;syncMic();save();$('namesHint').textContent='Збережено · '+cfg.wakeWords
 }
 $('prefixMode').onchange=()=>{
  if(!$('prefixMode').checked&&!confirm('Без звертання будь-яка почута фраза може запустити дію. Продовжити?')){$('prefixMode').checked=true;return}
  cfg.prefix=$('prefixMode').checked;armingUntil=0;syncMic();save()
 }
 $('autoListen').onchange=()=>{
  cfg.autoListen=$('autoListen').checked;save()
  if(!cfg.autoListen)halt()
  else if(!looping||dictate){halt();startMic(false)}
 }
 $('mic').onclick=()=>looping||opening?shutOff():startMic(true)
 $('micSwitch').onclick=$('wake').onclick=()=>looping||opening?shutOff():startMic(false)
 $('sensitivity').value=cfg.sensitivity??50
 $('sensitivity').oninput()
 $('sensitivity').onchange=()=>{cfg.sensitivity=+$('sensitivity').value;save()}
 $('voiceOnly').onchange=()=>{cfg.voiceOnly=$('voiceOnly').checked&&!!cfg.enrolled;armingUntil=0;save();profileStatus()}
 $('deleteVoice').onclick=()=>{
  if(!confirm('Видалити голосовий профіль з цього ПК?'))return
  delete cfg.enrolled;cfg.voiceOnly=false;save();profileStatus();forgetWorker()
 }
 $('trainVoice').onclick=()=>{
  if(busy||$('calibrate').disabled)return fail('Зачекай завершення поточної дії.')
  training={lines:readLines(),vectors:[],scores:[],resume:looping&&!dictate}
  cut();halt();$('sampleInfo').textContent='Натисни кнопку, прочитай текст і зроби паузу.'
  displayStep();$('lesson').showModal()
 }
 $('cancelSample').onclick=endTraining
 $('lesson').oncancel=e=>{e.preventDefault();endTraining()}
 $('recordSample').onclick=()=>{
  if(training.vectors.length===6){
   cfg.enrolled={vector:center(training.vectors),date:Date.now(),accuracy:Math.round(100*training.scores.reduce((s,x)=>s+x,0)/6)}
   cfg.voiceOnly=true;save();profileStatus();endTraining();return
  }
  $('recordSample').disabled=true;$('sampleInfo').textContent='Вмикаю мікрофон…';startMic(true)
 }
 window.addEventListener('keydown',e=>{
  if(e.code!=='F9'||e.repeat||training||looping||opening||busy||document.querySelector('dialog[open]'))return
  e.preventDefault();pressKey=true;startMic(true)
 })
 window.addEventListener('keyup',e=>{if(e.code==='F9')pressKey=false})
 window.addEventListener('blur',()=>{if(pressKey)halt()})
 profileStatus();syncMic()
 if(cfg.autoListen)startMic(false)
}
async function handleAudio(pcm,epoch){
 if(training)return captureSample(pcm,epoch)
 const arrived=Date.now(),valid=()=>looping&&voiceEpoch===epoch
 if(cfg.voiceOnly){
  if(!cfg.enrolled)throw Error('Налаштуй профіль голосу.')
  const vector=await embedding(pcm)
  if(!valid())return
  if(similarity(vector,cfg.enrolled.vector)<.49){
   armingUntil=0;statusText('Інший голос · пропущено');return
  }
 }
 let text=(await recognize(pcm)).trim()
 if(!valid())return
 if(!text||/^\[.*\]$/.test(text)){statusText(idleLabel());return}
 let hit=wakeMatch(text)
 if(!hit&&cfg.prefix&&!dictate&&arrived>armingUntil){statusText(idleLabel());return}
 let cmd=hit?text.slice(hit[0].length).trim():text
 const uncertain=/відкрив|відкриє|виткри|видк|відкр[иі]й?|споти|споті|spotify|google|гугл|откр|откри|open|запус|blocknote|калькулятор/i
 if(!dictate&&armingUntil&&arrived<=armingUntil)armingUntil=0
 if(cfg.checkAgain!==false&&cfg.lang==='auto'&&cmd&&uncertain.test(cmd)&&!directChain(cmd)&&!isNegative(cmd)&&!/[?]/.test(cmd)&&!/(знайди|найди|search|чому|why|how |як |как |what |що |что )/i.test(cmd)){
  statusText('Уточнюю команду…')
  const lang={uk:'uk-UA',ru:'ru-RU',en:'en-US'}[cfg.reply]
  const next=(await recognize(pcm,lang).catch(()=>'' )).trim()
  if(!valid())return
  const secondHit=wakeMatch(next)
  const revised=next.slice(secondHit?.[0].length||0).trim()
  const ids=directChain(revised)
  if(ids&&(!hit||secondHit)&&ids.every(k=>['calc','notepad','google','spotify','youtube','files','discord'].includes(k))&&!isNegative(revised)){
   if(!sameTargets(cmd,ids)){
    $('heard').hidden=false;$('heard').textContent='Почув · '+text
    if(dictate)halt()
    page(0);review(ids);addHistory(cmd,phrase('review'));statusText(phrase('review'));return
   }
   text=next;cmd=revised
  }
 }
 $('heard').hidden=false;$('heard').textContent='Почув · '+text
 if(hit&&(!cmd||/^(прокинься|просыпайся|wake up)[.!?]*$/iu.test(cmd))){
  armingUntil=Date.now()+15000
  statusText('Слухаю команду · 15 с')
  if(cfg.speak)await speak(readyPhrase())
  if(valid()){armingUntil=Date.now()+15000;setTimeout(()=>{if(valid()&&armingUntil&&Date.now()>=armingUntil)statusText(idleLabel())},15100)}
  return
 }
 armingUntil=0
 lastAudio=wav(pcm);$('retryAudio').hidden=false;clearTimeout(eraseTimer)
 eraseTimer=setTimeout(()=>{lastAudio=null;$('retryAudio').hidden=true},45000)
 if(dictate)halt()
 cmd=correctTerms(cmd);$('q').value=cmd
 if(cfg.autoRun&&!screenData&&!$('agent').checked&&cfg.mode!=='cloud'&&!busy){
  $('q').value='';await run(cmd)
 }else statusText('Перевір команду й натисни «Надіслати»')
}
async function startMic(single){
 if(opening||looping)return
 const epoch=++voiceEpoch
 opening=true;dictate=single
 syncMic()
 try{
  const stream=await audioDevices.openMic()
  if(voiceEpoch!==epoch){stream.getTracks().forEach(t=>t.stop());return}
  micStream=stream;context=new AudioContext({sampleRate:16000})
  if(context.sampleRate!==16000)throw Error('Потрібна частота 16 кГц')
  await context.resume()
  if(voiceEpoch!==epoch)return
  const node=context.createScriptProcessor(2048,1,1),src=context.createMediaStreamSource(stream)
  let buf=[],on=false,gap=0,processing=false,noise=.002,frames=0,voiced=0
  opening=false;looping=true;syncMic();$('wave').classList.add('live')
  if(training)$('sampleInfo').textContent='Читай зараз…'
  function reset(){buf=[];on=false;gap=0;voiced=0}
  node.onaudioprocess=async e=>{
   if(epoch!==voiceEpoch||!looping||processing)return
   if(!training&&(busy||syntheticSpeech||sound&&!sound.paused||window.speechSynthesis?.speaking)){reset();return}
   const a=e.inputBuffer.getChannelData(0),power=Math.sqrt(a.reduce((s,x)=>s+x*x,0)/a.length)
   const level=Math.min(1,power*9)
   $('inputLevel').value=$('meter').value=$('sampleLevel').value=level
   document.body.style.setProperty('--level',level)
   const threshold=Math.max(cfg.floor??.006,Math.min(.034,noise*2.7))*Math.pow(2,(50-(cfg.sensitivity??50))/50)
   if(!on&&power<threshold)noise=noise*.94+power*.06
   if(power>threshold){on=true;gap=0;voiced++}else gap++
   buf.push(...a);frames++
   if(!on){
    if(buf.length>4096)buf.splice(0,2048)
    if(single&&frames>95){halt();if(training){$('sampleInfo').textContent='Звуку не чути. Перевір мікрофон.';displayStep()}}
    return
   }
   if((gap<6||pressKey)&&buf.length<400000)return
   if(voiced<2){reset();return}
   const pcm=Float32Array.from(buf);reset();processing=true
   statusText('Розпізнаю…')
   try{await handleAudio(pcm,epoch)}
   catch(e){if(epoch===voiceEpoch){halt();fail(e)}}
   finally{processing=false}
  }
  src.connect(node);node.connect(context.destination)
 }catch(e){
  if(epoch!==voiceEpoch)return
  halt()
  if(training){$('sampleInfo').textContent=e.message;displayStep()}else fail(e)
 }
}

function readyPhrase(){
 return localText(['Слухаю.','Я тут. Що робимо?','Мяу, слухаю!','Кажи. Почнемо з головного.'],['Слушаю вас.','Я здесь. Что задумал?','Мяу, я слушаю!','Говори. Начнём с главного.'],['Listening.','I’m here. What’s the plan?','Meow! I’m listening!','Go ahead. First things first.'])[cfg.p]
}
function actionReply(ids){
 const apps=ids.map(actionName)
 const chain=apps.join(localText(', потім ',', затем ',', then '))
 const launched=ids.every(id=>['spotify','google','youtube','notepad','calc','files','discord','mspaint','github','tele','mail','maps','ytmusic','docs','drive','calendar','chatgpt'].includes(id))
 if(!launched)return phrase('done')+' '+chain+'.'
 const lines=localText(
  ['Запускаю '+chain+'.','Спочатку '+chain+'. Цікаво, що далі?','Мяу! Відкриваю '+chain+'. Хі-хі!','За планом — '+chain+'. Тепер до справи.'],
  ['Запускаю '+chain+'.','Сначала '+chain+'. Интересно, что дальше?','Мяу! Открываю '+chain+'. Хи-хи!','По плану — '+chain+'. Теперь за дело.'],
  ['Launching '+chain+'.','First '+chain+'. What’s next?','Meow! Opening '+chain+'. Hehe!','As planned, '+chain+'. Now get to work.'])
 return lines[cfg.p]
}
function sameTargets(heard,ids){
 const t=heard.toLowerCase().replace(/[^\p{L}\p{N}]+/gu,' ').trim()
 const matches=[]
 for(const id of Object.keys(meanings)){
  const pos=meanings[id].split('|').map(k=>(' '+t+' ').indexOf(' '+k+' ')).filter(n=>n>=0)
  if(pos.length)matches.push([Math.min(...pos),id])
 }
 return matches.sort((a,b)=>a[0]-b[0]).map(x=>x[1]).join(',')===ids.join(',')
}
function directChain(text){
 let t=text.trim()
 const hit=wakeMatch(t)
 if(hit)t=t.slice(hit[0].length)
 if(isNegative(t)||/^(?:як|как|why|what|how|should|чи варто|знайди|пошукай|найди|search|find|запиши|remember|додай|добавь|add) /i.test(t))return null
 t=t.replace(/\s*[.?!;,]\s*(?=(?:і |и |та |а |and |then |потім |затем ))/giu,' ').replace(/(відкрий|открой|открыть|open|launch|запусти)[.,!]\s+/giu,'$1 ').replace(/\s+/g,' ').trim()
 t=t.replace(/(?:зменш(?:и)?|убавь|зроби\s+тихіше|turn\s+down)\s+(?:гучність|звук|голос|volume|sound)?\s*(?:на|by)?\s*(\d{1,3})/giu,(_,n)=>Array(Math.max(1,Math.min(20,Math.ceil(Number(n)/5)))).fill('тихіше').join(' і '))
 t=t.replace(/(?:збільш(?:и)?|додай)\s+(?:гучність|звук|голос|volume|sound)?\s*(?:на|by)?\s*(\d{1,3})/giu,(_,n)=>Array(Math.max(1,Math.min(20,Math.ceil(Number(n)/5)))).fill('гучніше').join(' і '))
 const parts=t.split(/\s*(?:[,;]\s*(?!(?:будь ласка|пожалуйста|please)\s*[.!?]?$)|\s+)(?:(?:і|а|и|та|and)\s+)?(?:потім|після цього|потом|затем|после этого|then|after that)\s+|\s+(?:та|і|и|and)\s+|,\s*(?=(?:відкрий|открой|запусти|open|launch)\s+)/iu)
 if(parts.length>10)return null
 const ids=[]
 for(let part of parts){
  const k=norm(part.replace(/^[,\s]+|[.,!?\s]+$/g,''))
  if(Object.hasOwn(cfg.macros,k)){ids.push(...cfg.macros[k]);continue}
  const id=find(k)||find(natural(k))
  if(!id)return null
  ids.push(id)
 }
 return ids.length&&ids.length<=10?ids:null
}
async function perform(ids,job){
 const completed=[]
 for(const id of ids){
  if(job!==runID)return localText('Зупинено','Остановлено','Stopped')
  if(!Object.hasOwn(actions,id))throw Error('Невідома дія')
  statusText((completed.length+1)+' / '+ids.length+' · '+actionName(id))
  try{await api('run',{text:id})}
  catch(e){throw Error((completed.length?completed.map(actionName).join(' → ')+' ✓. ':'')+actionName(id)+' — '+e.message)}
  completed.push(id)
 }
 return actionReply(completed)
}
