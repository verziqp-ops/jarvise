import {defaults,type State} from './types';
type Webview={postMessage:(value:unknown)=>void;addEventListener:(event:string,callback:(event:MessageEvent)=>void)=>void};
declare global {interface Window {chrome?:{webview?:Webview}}}
export const native=!!window.chrome?.webview;
export const initial:State={voiceDraft:null,microphones:[],headphones:[],modelsPath:'',modelsFreeBytes:null,lastTask:null,voiceSource:"",recording:false,canUndo:false,settings:defaults,chat:[],log:[],notes:[],busy:false,mic:false,status:'idle',transcript:'',level:0,progress:0,progressName:'',pending:null,systemVoices:[],hasKey:false,version:'2.1.3',modelReady:false,voiceReady:false,monitors:[]};
let preview:State={...initial,settings:{...defaults,...JSON.parse(localStorage.getItem('jarvis-preview')||'{}')}};
const pending=new Map<string,{resolve:(v:any)=>void;reject:(e:Error)=>void;timer:number}>();
let current=initial;
const listeners=new Set<(state:State)=>void>();
window.chrome?.webview?.addEventListener('message',e=>{
  const data=e.data;
  if(data.event==='state'){current=data.data;for(const fn of listeners)fn(current);return;}
  if(data.event==='level'){current={...current,level:data.data};for(const fn of listeners)fn(current);return;}
  const item=pending.get(data.id);if(!item)return;clearTimeout(item.timer);pending.delete(data.id);
  if(data.error)item.reject(new Error(data.error));else item.resolve(data.result);
});
export function subscribe(callback:(state:State)=>void){listeners.add(callback);return()=>{listeners.delete(callback);};}
export async function call<T=any>(method:string,args:unknown={}):Promise<T>{
  if(!native){
    if(method==='state')return preview as T;
    if(method==='saveSettings'||method==='patchSettings'){preview={...preview,settings:method==='patchSettings'?{...preview.settings,...args as object}:args as State['settings']};localStorage.setItem('jarvis-preview',JSON.stringify(preview.settings));listeners.forEach(fn=>fn(preview));return preview as T;}
    throw new Error(preview.settings.language==='uk'?'Ця дія працює у Windows-програмі. Тут відкрито перегляд інтерфейсу.':preview.settings.language==='ru'?'Это действие доступно в программе для Windows.':'This action is available in the Windows app.');
  }
  const id=crypto.randomUUID();return new Promise<T>((resolve,reject)=>{const timer=window.setTimeout(()=>{pending.delete(id);reject(new Error('Request timed out. Check the activity log.'));},30*60*1000);pending.set(id,{resolve,reject,timer});window.chrome!.webview!.postMessage({id,method,args});});
}
