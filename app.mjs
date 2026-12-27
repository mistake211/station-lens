import {account} from "./account.mjs"
import {createServer} from 'node:http'
import {execFile} from 'node:child_process'
import {readFile,writeFile,mkdir,rename} from 'node:fs/promises'
import {homedir} from 'node:os'
import {join} from 'node:path'
import {scan,track} from './market.mjs'
const dir=join(process.env.XDG_STATE_HOME||join(homedir(),'.local/state'),'station-lens')
const file=join(dir,'last.json')
const assets=new Map([['/','index.html'],['/ui.mjs','ui.mjs'],['/plan.mjs','plan.mjs']])
let busy=false,address
async function previous(){
 try{return JSON.parse(await readFile(file,'utf8'))}catch{}
 try{
  const html=await readFile(join(homedir(),'Projects/eve-market/jita.html'),'utf8')
  return JSON.parse((html.match(/const data=(.*), el=id/)||html.match(/hidden=true;show\((.*)\)<\/script>/))[1])
 }catch{return null}
}
const server=createServer(async(req,res)=>{
 res.setHeader('Cache-Control','no-store')
 if(req.headers.host!==address)return res.writeHead(403).end()
 const url=new URL(req.url,'http://'+address)
 try{
 if(['/pilot','/link','/unlink','/callback'].includes(url.pathname))return await account(req,res,url)
 if(assets.has(url.pathname)){
  res.setHeader('Content-Type',url.pathname==='/'?'text/html; charset=utf-8':'text/javascript')
  return res.end(await readFile(new URL(assets.get(url.pathname),import.meta.url)))
 }
 if(url.pathname==='/last')return res.end(JSON.stringify(await previous()))
 if(url.pathname==='/quit'&&req.method==='POST'&&req.headers['x-local']==='1'){res.end('Closing',()=>process.exit(0));return}
 if(url.pathname!=='/scan'||req.method!=='POST'||req.headers['x-local']!=='1')return res.writeHead(404).end()
 if(busy)return res.writeHead(409).end('Another scan is in progress.')
 busy=true
 const controller=new AbortController()
 res.on('close',()=>controller.abort())
 const send=obj=>res.write(JSON.stringify(obj)+'\n')
 try{
  const data=await scan(url.searchParams.get('hub'),Number(url.searchParams.get('limit')),(...msg)=>send({status:msg.join(' ')}),controller.signal)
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
  send({data})
 }catch(e){send({error:[e.message,e.cause?.code].filter(Boolean).join(' ')})}
 finally{busy=false;res.end()}
 }catch(e){res.writeHead(500).end(e.message)}
})
server.on('error',e=>{if(e.code==='EADDRINUSE')execFile('xdg-open',['http://127.0.0.1:48171']);else throw e})
server.listen(48171,'127.0.0.1',()=>{
 address='127.0.0.1:'+server.address().port
 const url='http://'+address
 console.log(url)
 if(!process.env.NO_BROWSER)execFile('xdg-open',[url],err=>{if(err)console.log('Open the URL above in your browser.')})
})
