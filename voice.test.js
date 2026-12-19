const vm=require('node:vm'),fs=require('node:fs'),assert=require('node:assert/strict')
const root=fs.readFileSync('index.html','utf8').split('<script>')[1].split('async function api(')[0]
const ctx=vm.createContext({location:{hash:''},window:{},document:{getElementById(){return {}}},runID:1})
for(const script of [root,...['listen.js','desk.js'].map(f=>fs.readFileSync(f,'utf8'))])vm.runInContext(script,ctx)
const js=s=>vm.runInContext(s,ctx)
for(const text of ['відкрий спотіфай і потім відкрий гугл','Джарвіс, відкрий Spotify, і потім відкрий Google.','Джарвіс, відкрий. Spotify, і потім відкрий. Google.', 'открой спотифай и потом открой гугл','Open Spotify and then open Google','Please open Spotify, then launch Google.']){
 assert.equal(ctx.directChain(text)?.join(','),'spotify,google',text)
}
for(const text of ['не відкривай Spotify','do not open spotify and google','Не открывай гугл','відкрий Spotify і потім невідомо','how do I open Google?','open Spotify and do not open Google']){
 assert.equal(ctx.directChain(text),null,text)
}
js("cfg.wakeWords='Макс, Синя хвиля'")
assert.equal(ctx.wakeMatch('Джарвіс, відкрий Spotify'),null)
assert.equal(ctx.wakeMatch('Максим гугл'),null)
assert.equal(ctx.wakeMatch('Гей, синя хвиля, відкрий гугл')[0],'Гей, синя хвиля, ')
assert.equal(ctx.wakeMatch('я сказав Макс'),null)
assert.equal(ctx.scoreLine('Відкрий гугл','відкрий Google.'),1)
assert.equal(ctx.scoreLine('Джарвіс',''),0)
assert.equal(js("new Set([0,1,2,3].map(i=>{cfg.p=i;return actionReply(['spotify','google'])})).size"),4)
;(async()=>{
 let calls=[]
 ctx.api=async(op,{text})=>{assert.equal(op,'run');calls.push(text)}
 await ctx.perform(['spotify','google'],1)
 assert.deepEqual(calls,['spotify','google'])
 calls=[];ctx.api=async(op,{text})=>{calls.push(text);throw Error('no app')}
 await assert.rejects(ctx.perform(['spotify','google'],1))
 assert.deepEqual(calls,['spotify'])
 console.log('Voice routing, prefix boundaries, aliases, profile styles and ordered dispatch passed')
})().catch(e=>{console.error(e);process.exitCode=1})
assert.equal(ctx.sameTargets('відкрив Spotify і потім відкрив Google',['spotify','google']),true)
assert.equal(ctx.sameTargets('відкрив Spotify і потім відкрив Google',['google','spotify']),false)
assert.equal(ctx.sameTargets('відкрив Spotify',['spotify','google']),false)
