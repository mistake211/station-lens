import {randomBytes,createHash,createPublicKey,verify} from 'node:crypto'
import {readFile,writeFile,mkdir,rename,rm} from 'node:fs/promises'
import {dir} from './throttle.mjs'
import {hubs} from './market.mjs'
const login='https://login.eveonline.com'
const callback='http://127.0.0.1:48171/callback'
const scopes='esi-skills.read_skills.v1 esi-characters.read_standings.v1'
const file=dir+'/pilot.json'
let pending
async function json(url,options={}){
 const response=await fetch(url,{...options,redirect:'error',signal:AbortSignal.timeout(20000),headers:{'User-Agent':'StationLens/2.0 '+(process.env.EVE_CONTACT||''),...options.headers}})
 if(!response.ok)throw Error('EVE request failed (HTTP '+response.status+'). Check the client ID, callback and scopes.')
 return response.json()
}
export function fees(skills,standings,owner,faction){
 const level=id=>skills.find(s=>s.skill_id===id)?.active_skill_level??0
 const standing=id=>standings.find(s=>s.from_id===id)?.standing??0
 const accounting=level(16622),relations=level(3446)
 const corp=standing(owner),empire=standing(faction)
 return {accounting,relations,corp,empire,tax:+(7.5*(1-.11*accounting)).toFixed(6),broker:+(3-.3*relations-.03*empire-.02*corp).toFixed(6)}
}
async function identity(token){
 const [header,payload,signature]=token.split('.')
 const decode=s=>JSON.parse(Buffer.from(s,'base64url'))
 const {alg,kid}=decode(header)
 const meta=await json(login+'/.well-known/oauth-authorization-server')
 const {keys}=await json(meta.jwks_uri)
 const key=keys.find(k=>k.kid===kid&&k.kty==='RSA')
 if(alg!=='RS256'||!key||!verify('RSA-SHA256',Buffer.from(header+'.'+payload),createPublicKey({key,format:'jwk'}),Buffer.from(signature,'base64url')))throw Error('Invalid SSO signature')
 return decode(payload)
}
async function exchange(code,request){
 const {client_id,verifier}=request
 const {access_token}=await json(login+'/v2/oauth/token',{method:'POST',body:new URLSearchParams({grant_type:'authorization_code',client_id,code_verifier:verifier,code,redirect_uri:callback})})
 const claims=await identity(access_token)
 const id=/^CHARACTER:EVE:(\d+)$/.exec(claims.sub)?.[1]
 if(!id||![login,login+'/','login.eveonline.com'].includes(claims.iss)||!Array.isArray(claims.aud)||!claims.aud.includes(client_id)||!claims.aud.includes('EVE Online')||!(claims.exp>Date.now()/1000))throw Error('Invalid SSO identity')
 const esi='https://esi.evetech.net/latest/'
 const read=path=>json(esi+'characters/'+id+'/'+path+'/',{headers:{Authorization:'Bearer '+access_token}})
 const [{skills},standings]=await Promise.all([read('skills'),read('standings')])
 const rates={}
 const factions={jita:500001,amarr:500003,dodixie:500004,hek:500002,rens:500002}
 for(const [hub,[,station]] of Object.entries(hubs)){
  const {owner}=await json(esi+'universe/stations/'+station+'/')
  if(!owner)throw Error('Station owner unavailable')
  rates[hub]=fees(skills,standings,owner,factions[hub])
 }
 return {name:claims.name,rates,time:Date.now(),client_id}
}
export async function account(req,res,url){
 const post=req.method==='POST'&&req.headers['x-local']==='1'
 res.setHeader('Referrer-Policy','no-referrer')
 res.setHeader('X-Frame-Options','DENY')
 res.setHeader('Content-Type','text/plain; charset=utf-8')
 if(url.pathname==='/pilot'){
  try{return res.end(await readFile(file))}catch{return res.end('null')}
 }
 if(url.pathname==='/unlink'&&post){
  pending=null
  await rm(file,{force:true})
  return res.end('OK')
 }
 if(url.pathname==='/link'&&post){
  const client_id=url.searchParams.get('id')
  if(!/^[a-zA-Z0-9_-]{8,100}$/.test(client_id||''))return res.writeHead(400).end('Enter the public application client ID.')
  const random=()=>randomBytes(32).toString('base64url')
  const verifier=random(),state=random()
  pending={state,client_id,verifier,expires:Date.now()+600000}
  const params=new URLSearchParams({response_type:'code',client_id,redirect_uri:callback,scope:scopes,state,code_challenge_method:'S256',code_challenge:createHash('sha256').update(verifier).digest('base64url')})
  return res.end(login+'/v2/oauth/authorize?'+params)
 }
 if(url.pathname==='/callback'){
  const request=pending
  if(!request||request.expires<Date.now()||url.searchParams.get('state')!==request.state)return res.writeHead(400).end('Sign-in expired. Start again in Station Lens.')
  pending=null
  const code=url.searchParams.get('code')
  if(!code)return res.writeHead(303,{Location:'/#cancelled'}).end()
  const pilot=await exchange(code,request)
  await mkdir(dir,{recursive:true})
  await writeFile(file+'.tmp',JSON.stringify(pilot),{mode:0o600})
  await rename(file+'.tmp',file)
  return res.writeHead(303,{Location:'/'}).end()
 }
 res.writeHead(403).end()
}
