// Dedicated 16 kHz speaker verification worker. No network requests outside the app.
importScripts('/Voice/ort.wasm.min.js')
ort.env.wasm.numThreads=1
ort.env.wasm.wasmPaths='/Voice/'
ort.env.wasm.proxy=false
let session
const mel=f=>1127*Math.log1p(f/700)
const win=Float32Array.from({length:400},(_,i)=>Math.pow(.5-.5*Math.cos(2*Math.PI*i/399),.85))
const filters=Array.from({length:80},(_,b)=>{
 const entries=[]
 for(let k=0;k<256;k++){
  const at=81*(mel(k*16000/512)-mel(20))/(mel(8000)-mel(20))
  const weight=1-Math.abs(at-1-b)
  if(weight>0)entries.push([k,weight])
 }
 return entries
})
const reverse=Array.from({length:512},(_,i)=>parseInt(i.toString(2).padStart(9,'0').split('').reverse().join(''),2))
const cos=Float64Array.from({length:256},(_,k)=>Math.cos(-2*Math.PI*k/512))
const sin=Float64Array.from({length:256},(_,k)=>Math.sin(-2*Math.PI*k/512))
function features(audio){
 const frames=1+Math.floor((audio.length-400)/160)
 if(frames<55)throw Error('Закоротка фраза. Скажи ще раз.')
 const data=new Float32Array(frames*80),sum=new Float64Array(80)
 const re=new Float64Array(512),im=new Float64Array(512)
 for(let f=0;f<frames;f++){
  const start=f*160
  let avg=0
  for(let j=0;j<400;j++)avg+=audio[start+j]/400
  re.fill(0);im.fill(0)
  for(let j=0;j<400;j++)re[reverse[j]]=32768*win[j]*(audio[start+j]-avg-.97*(audio[start+Math.max(0,j-1)]-avg))
  for(let h=1;h<512;h*=2){
   for(let i=0;i<512;i+=2*h)for(let j=0;j<h;j++){
    let a=i+j,b=a+h,k=j*256/h
    let x=cos[k]*re[b]-sin[k]*im[b],y=sin[k]*re[b]+cos[k]*im[b]
    re[b]=re[a]-x;im[b]=im[a]-y;re[a]+=x;im[a]+=y
   }
  }
  for(let k=0;k<256;k++)re[k]=re[k]*re[k]+im[k]*im[k]
  for(let b=0;b<80;b++){
   let energy=0
   for(const [k,w] of filters[b])energy+=w*re[k]
   sum[b]+=data[f*80+b]=Math.log(Math.max(1.192e-7,energy))
  }
 }
 for(let i=0;i<data.length;i++)data[i]-=sum[i%80]/frames
 return new ort.Tensor('float32',data,[1,frames,80])
}
onmessage=async({data:{id,audio}})=>{
 try{
  session??=ort.InferenceSession.create('/Voice/speaker.onnx',{executionProviders:['wasm']})
  const net=await session
  const out=await net.run({[net.inputNames[0]]:features(audio)})
  const v=out[net.outputNames[0]].data
  const magnitude=Math.hypot(...v)
  if(!Number.isFinite(magnitude)||!magnitude)throw Error('Перевір мікрофон.')
  postMessage({id,vector:Array.from(v,x=>x/magnitude)})
 }catch(e){postMessage({id,error:String(e)})}
}
