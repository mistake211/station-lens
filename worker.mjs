import {pilot,unlink,authorize,complete,activeOrders} from "./account.mjs"
import {createInterface} from "node:readline"
import {plan} from "./plan.mjs"
import {createServer} from 'node:http'
import {readFile,writeFile,mkdir,rename} from 'node:fs/promises'
import {homedir} from 'node:os'
import {join} from 'node:path'
import {scan,track} from './market.mjs'
const dir=join(process.env.XDG_STATE_HOME||join(homedir(),'.local/state'),'station-lens')
const file=join(dir,'last.json')
async function previous(){
 try{return JSON.parse(await readFile(file,'utf8'))}catch{}
 try{
  const html=await readFile(join(homedir(),'Projects/eve-market/jita.html'),'utf8')
  return JSON.parse((html.match(/const data=(.*), el=id/)||html.match(/hidden=true;show\((.*)\)<\/script>/))[1])
 }catch{return null}
}
const send=message=>console.log(JSON.stringify(message))
let snapshot=await previous(), controller, listener, expiry
function stopLogin(){
 clearTimeout(expiry)
 listener?.close()
 listener=null
}
function login(id){
 const url=authorize(id)
 if(listener)return send({url})
 listener=createServer(async(req,res)=>{
  res.setHeader('Content-Type','text/plain; charset=utf-8')
  res.setHeader('Cache-Control','no-store')
  try{
   const callback=new URL(req.url,'http://127.0.0.1:48171')
   if(req.headers.host!=='127.0.0.1:48171'||callback.pathname!=='/callback')return res.writeHead(404).end()
   const result=await complete(callback)
   if(result===undefined)return res.writeHead(400).end('Invalid or expired sign-in.')
   if(result){
    orderGeneration++
    send({pilot:result,connected:true})
    loadOrders()
   }
   const status=result?'Character connected. Return to Station Lens.':'Sign-in cancelled.'
   send({authStatus:status})
   res.end(status)
  }catch(e){send({authStatus:e.message});res.writeHead(500).end('Sign-in failed. Return to Station Lens.')}
  stopLogin()
 })
 listener.on('error',e=>{stopLogin();send({authStatus:e.message})})
 listener.listen(48171,'127.0.0.1',()=>send({url}))
 expiry=setTimeout(()=>{stopLogin();send({authStatus:'Sign-in expired. Log in again to continue.'})},600000)
}
async function run({hub,limit}){
 if(controller)return
 controller=new AbortController()
 const {signal}=controller
 let progress='Loading market orders',updated=Date.now(),until=0,reason=''
 const heartbeat=setInterval(()=>{
  const now=Date.now()
  if(signal.aborted||now-updated<2000)return
  const wait=until>now?reason+' · resuming in '+Math.ceil((until-now)/1000)+'s':
   'Waiting for EVE data · '+Math.floor((now-updated)/1000)+'s since last update'
  send({status:progress+' · '+wait})
 },1000)
 try{
  const data=await scan(hub,limit,(...msg)=>{
   progress=msg.join(' ')
   updated=Date.now()
   if(!signal.aborted)send({status:progress})
  },signal,overview=>send({overview}),(deadline,label)=>{
   if(deadline>until){until=deadline;reason=label}
  })
  clearInterval(heartbeat)
  if(limit==='overview')return send({status:''})
  controller.signal.throwIfAborted()
  if(data.hub!=='demo'){
   await mkdir(dir,{recursive:true})
   const history=join(dir,data.hub+'-competition.json')
   let previous={}
   try{previous=JSON.parse(await readFile(history,'utf8'))}catch(e){if(e.code!=='ENOENT')throw e}
   const current=track(data,previous)
   await writeFile(history+'.tmp',JSON.stringify(current))
   await rename(history+'.tmp',history)
   await writeFile(file+'.tmp',JSON.stringify(data))
   await rename(file+'.tmp',file)
  }
  snapshot=data
  send({data,status:''})
 }catch(e){send({status:controller.signal.aborted?'Scan cancelled.':e.message})}
 finally{clearInterval(heartbeat);controller.abort();controller=null;send({done:true})}
}
let orderGeneration=0,loadingGeneration
async function loadOrders(){
 const generation=orderGeneration
 if(loadingGeneration===generation)return
 loadingGeneration=generation
 try{
  const orders=await activeOrders()
  if(generation===orderGeneration)send({orders})
 }catch(e){
  if(generation===orderGeneration)send({orderError:e.message})
 }finally{
  if(loadingGeneration===generation)loadingGeneration=undefined
 }
}
const input=createInterface({input:process.stdin})
input.on('close',()=>process.exit())
input.on('line',async line=>{
 try{
  const msg=JSON.parse(line)
  switch(msg.action){
   case "orders":return loadOrders()
   case 'scan':return run(msg)
   case 'cancel':return controller?.abort()
   case 'plan':return send({items:plan(snapshot?.rows||[],msg.options),budget:msg.options.budget})
   case 'link':try{return login(msg.id)}catch(e){return send({authStatus:e.message})}
   case 'cancelLogin':return stopLogin()
   case "unlink":orderGeneration++;stopLogin();await unlink();return send({pilot:null,authStatus:'Character unlinked.'})
  }
 }catch(e){send({status:e.message})}
})
send({data:snapshot,pilot:await pilot()})
