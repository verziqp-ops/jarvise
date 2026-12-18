(()=>{
const el=id=>document.getElementById(id),device=!!el('remoteVideo'),note=t=>el('channel').textContent=t
let pc,dc,screen,tx,approved=false,control=false,timer,rx,offered,txFile,epoch=0
const key=device?location.hash.slice(1).split('.')[0]:''
const send=obj=>{if(dc?.readyState==='open')dc.send(JSON.stringify(obj))}
const signal=async(path,data='')=>{
 if(!device)return api(path,{text:data})
 let r=await fetch('/'+path,{method:'POST',headers:{'X-Pair':key},body:data});if(!r.ok)throw Error('QR більше не дійсний');return r.text()
}
function stop(){
 epoch++;approved=false;control=false;clearTimeout(timer);screen?.getTracks().forEach(t=>t.stop());screen=null;dc?.close();pc?.close();pc=dc=rx=offered=txFile=null
 el('transfer').hidden=true;el('approve').hidden=true;note('Відключено')
 if(device)el('remoteVideo').removeAttribute('src');if(!device){el('share').hidden=true;el('control').hidden=true;el('end').hidden=true;el('control').textContent='Дозволити керування'}
}
function fileName(s){return s.replace(/[^\p{L}\p{N} ._()-]/gu,'_').slice(0,160)||'file.bin'}
function startChannel(c){
 dc=c;c.binaryType='arraybuffer'
 c.onclose=()=>{if(dc===c)stop()}
 c.onopen=code=>{
 note('Звір на обох пристроях: '+code)
 if(!device){el('approve').hidden=false;el('qr').replaceChildren();el('end').hidden=false}
 timer=setTimeout(stop,30*60*1000)
 }
 c.onmessage=async e=>{
 if(dc!==c)return
 if(typeof e.data!=='string'){
 if(!approved||!rx||e.data.byteLength>16384||rx.got+e.data.byteLength>rx.size)return stop()
 rx.chunks.push(e.data);rx.got+=e.data.byteLength;note('Отримано '+Math.round(rx.got/rx.size*100)+'%');return
 }
 if(e.data.length>4096)return stop()
 let m;try{m=JSON.parse(e.data)}catch{return stop()}
 if(device&&m.k==='ok'){approved=true;el('transfer').hidden=false;note('З’єднано');return}
 if(!approved)return
 if(m.k==='file'&&!rx&&typeof m.name==='string'&&Number.isInteger(m.size)&&m.size>=0&&m.size<=67108864){
 const name=fileName(m.name)
 if(!confirm('Прийняти '+name+' ('+m.size+' байт)?'))return send({k:'decline'})
 rx={name,size:m.size,chunks:[],got:0};send({k:'accepted'});return
 }
 if(m.k==='accepted'&&offered){
 const f=offered;offered=null;txFile=f
 try{for(let i=0;i<f.size;i+=16384){
 while(c.bufferedAmount>262144&&dc===c)await new Promise(ok=>setTimeout(ok,30))
 if(dc!==c||c.readyState!=='open')return
 c.send(await f.slice(i,i+16384).arrayBuffer());note('Передано '+Math.round(i/f.size*100)+'%')
 }send({k:'done'});note('Файл передано')}finally{txFile=null}
 }
 if(m.k==='decline'){offered=null;note('Файл відхилено')}
 if(m.k==='done'&&rx&&rx.got===rx.size){
 let a=el('receive');if(a.href)URL.revokeObjectURL(a.href)
 a.href=URL.createObjectURL(new Blob(rx.chunks,{type:'application/octet-stream'}));a.download=rx.name;a.textContent='Зберегти '+rx.name;a.hidden=false;rx=null;note('Файл готовий')
 }
 if(!device&&m.k==='input'&&control&&screen?.active){
 const {kind,x,y,value}=m
 if(['tap','right','double','scroll','type','enter','back','tab','escape','left','up','rightKey','down'].includes(kind))await api('input',{text:kind,data:{x,y,value}}).catch(fail)
 }
 }
}
el('sendFile').onclick=()=>{let f=el('attachment').files[0];if(!f||f.size>67108864)return note('Вибери файл до 64 МіБ');if(txFile||offered)return note('Зачекай завершення передачі');offered=f;send({k:'file',name:f.name,size:f.size});note('Очікую підтвердження')}
function start(){
 stop()
 const id=epoch, shared=device?location.hash.slice(1).split('.')[1]:window.shared
 if(!shared||shared.length!==64){note('Потрібен новий QR');return}
 const secret=Uint8Array.from(shared.match(/../g),v=>parseInt(v,16))
 const code=Array.from(nacl.hash(secret).slice(0,5),n=>n.toString(16).padStart(2,'0')).join('').toUpperCase()
 let outgoing=[],seq=0,received=0,connected=false,preview,frameTimer
 const enc=new TextEncoder(),dec=new TextDecoder()
 const to64=b=>{let result='';for(let i=0;i<b.length;i+=8192)result+=String.fromCharCode(...b.subarray(i,i+8192));return btoa(result)}
 function push(kind,data){
  let bytes=typeof data==='string'?enc.encode(data):new Uint8Array(data)
  let nonce=nacl.randomBytes(24),body=new Uint8Array(6+bytes.length)
  body[0]=device?1:0;body[1]=kind;new DataView(body.buffer).setUint32(2,++seq);body.set(bytes,6)
  let cipher=nacl.secretbox(body,nonce,secret)
  outgoing.push(to64(nonce)+to64(cipher))
 }
 const c={readyState:'open',get bufferedAmount(){return outgoing.length*20000},close(){this.readyState='closed';clearInterval(frameTimer);secret.fill(0)},send(data){push(typeof data==='string'?1:2,data)}}
 pc={close(){c.close()}}
 tx={async replaceTrack(t){
  clearInterval(frameTimer)
  if(!t){push(4,'');return}
  preview=document.createElement('video');preview.muted=true;preview.srcObject=new MediaStream([t]);await preview.play()
  const canvas=document.createElement('canvas'),ctx=canvas.getContext('2d')
  frameTimer=setInterval(()=>{
   if(!screen?.active||!approved||!preview.videoWidth||outgoing.length||txFile)return
   canvas.width=Math.min(1152,preview.videoWidth);canvas.height=canvas.width*preview.videoHeight/preview.videoWidth
   ctx.drawImage(preview,0,0,canvas.width,canvas.height);let frame=canvas.toDataURL('image/jpeg',.58);if(frame.length<520000)push(3,frame)
  },230)
 }}
 startChannel(c)
 if(device)push(0,'hello');else note('Відскануй QR у домашній мережі')
 async function poll(){
  if(epoch!==id)return
  try{
   let data=outgoing.splice(0,10)
   let answer=await signal('exchange',JSON.stringify(data))
   if(epoch!==id)return
   for(let packet of JSON.parse(answer)||[]){
    let bytes=Uint8Array.from(atob(packet),x=>x.charCodeAt(0))
    let b=nacl.secretbox.open(bytes.subarray(24),bytes.subarray(0,24),secret)
    if(!b||b.length<6||b[0]!==Number(!device)||new DataView(b.buffer,b.byteOffset,b.byteLength).getUint32(2)!==received+1)throw Error('Сеанс перервано')
    received++
    if(!connected){
     if(b[1]!==0)throw Error('Помилка підключення')
     connected=true;if(!device)push(0,'hello');c.onopen(code);continue
    }
    if(b[1]===3&&device&&approved){const frame=dec.decode(b.subarray(6));if(frame.startsWith('data:image/jpeg;base64,'))el('remoteVideo').src=frame}
    if(b[1]===4&&device)el('remoteVideo').removeAttribute('src')
    if(b[1]===1||b[1]===2)await c.onmessage({data:b[1]===1?dec.decode(b.subarray(6)):b.slice(6).buffer})
    if(epoch!==id)return
   }
   setTimeout(poll,outgoing.length?1:connected?60:350)
  }catch(e){if(epoch===id){stop();note(e.message)}}
 }
 poll()
}
if(device){
 const video=el('remoteVideo')
 video.onclick=e=>{let b=video.getBoundingClientRect();send({k:'input',kind:el('clickMode').value,x:(e.clientX-b.left)/b.width,y:(e.clientY-b.top)/b.height})}
 el('type').onclick=()=>{send({k:'input',kind:'type',value:el('typing').value.slice(0,300)});el('typing').value=''}
 for(let b of document.querySelectorAll('[data-key]'))b.onclick=()=>send({k:'input',kind:b.dataset.key,value:b.value||''})
 start()
}else{
 const pair=el('pair').onclick,disconnect=el('disconnect').onclick
 el('pair').onclick=async()=>{stop();el('qr').replaceChildren();await pair();if(el('qr').children.length)start()}
 el('disconnect').onclick=el('end').onclick=async()=>{stop();await disconnect()}
 el('approve').onclick=()=>{if(dc?.readyState!=='open')return;approved=true;send({k:'ok'});el('approve').hidden=true;el('share').hidden=false;el('transfer').hidden=false;note('Файли підключено')}
 el('share').onclick=async()=>{
 if(screen?.active){screen.getTracks().forEach(t=>t.stop());control=false;el('control').hidden=true;el('share').textContent='Показати екран';await tx.replaceTrack(null);return}
 try{let stream=await navigator.mediaDevices.getDisplayMedia({video:{frameRate:{max:20}},audio:false})
 if(!approved){stream.getTracks().forEach(t=>t.stop());return}
 let t=stream.getVideoTracks()[0];screen=stream;await tx.replaceTrack(t)
 t.onended=()=>{tx?.replaceTrack(null);control=false;el('control').hidden=true;el('share').textContent='Показати екран'}
 el('share').textContent='Припинити показ';el('control').textContent='Дозволити керування';el('control').hidden=t.getSettings().displaySurface!=='monitor'
 }catch(e){screen?.getTracks().forEach(t=>t.stop());fail(e)}
 }
 el('control').onclick=()=>{control=!control&&confirm('Дозволити телефону мишу та клавіатуру? Обирай лише головний монітор. Для завершення натисни Esc у Джарвісі.');el('control').textContent=control?'Вимкнути керування':'Дозволити керування'}
 window.addEventListener('keydown',e=>{if(e.key==='Escape'&&pc)el('end').click()})
}
})()
