let sound=null,sequence=0,screenData='',micStream,context,looping=false
function cut(){sequence++;sound?.pause();window.speechSynthesis?.cancel()}
async function speak(text){
 cut();let n=sequence
 try{let mode=cfg.tts||'recordings'
 let data=await api('speech',{text,mode,language:cfg.reply,profile:cfg.p,key:mode==='openai'?$('key').value:''})
 if(n!==sequence)return
 if(!data)return systemSpeak(text)
 sound=new Audio('data:audio/'+(data.startsWith('UklG')?'wav':'mpeg')+';base64,'+data);if(mode==='piper'&&cfg.p>0){sound.preservesPitch=false;sound.playbackRate=[1,1.02,1.1,.94][cfg.p]}await sound.play()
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
let dictate=false,lastAudio=null,eraseTimer;function halt(){looping=false;$('wave').classList.remove('live');micStream?.getTracks().forEach(t=>t.stop());if(context&&context.state!=='closed')context.close();$('wake').textContent='Слухати «Джарвіс»';$('status').textContent='Мікрофон вимкнено'}
$('wake').onclick=async()=>{
 if(looping){dictate=false;return halt()}
 try{
 micStream=await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:true,noiseSuppression:true}})
 context=new AudioContext({sampleRate:16000});if(context.sampleRate!==16000)throw Error('Не підтримується частота 16 кГц')
 let node=context.createScriptProcessor(2048,1,1),src=context.createMediaStreamSource(micStream)
 let buf=[],silence=0,on=false,processing=false,armed=0,session=context,noise=.002
 looping=true;$('wave').classList.add('live');$('wake').textContent='Вимкнути мікрофон';$('status').textContent=dictate?'Слухаю одну фразу…':'Слухаю локально · Whisper'
 node.onaudioprocess=async e=>{
 if(!looping||session!==context||processing||busy||sound&&!sound.paused||window.speechSynthesis?.speaking)return
 let a=e.inputBuffer.getChannelData(0),power=Math.sqrt(a.reduce((s,x)=>s+x*x,0)/a.length)
 if(!on&&power<.02)noise=noise*.94+power*.06; $('meter').value=Math.min(1,power*9);if(power>Math.max(.006,Math.min(.034,noise*2.7))){on=true;silence=0}else silence++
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
