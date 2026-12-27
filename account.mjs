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
export async function pilot(){
 try{return JSON.parse(await readFile(file,'utf8'))}
 catch(e){if(e.code!=='ENOENT')throw e;return null}
}
export async function unlink(){
 pending=null
 await rm(file,{force:true})
}
export function authorize(client_id){
 if(!/^[a-zA-Z0-9_-]{8,100}$/.test(client_id||''))throw Error('Enter the public application client ID.')
  const random=()=>randomBytes(32).toString('base64url')
  const verifier=random(),state=random()
  pending={state,client_id,verifier,expires:Date.now()+600000}
  const params=new URLSearchParams({response_type:'code',client_id,redirect_uri:callback,scope:scopes,state,code_challenge_method:'S256',code_challenge:createHash('sha256').update(verifier).digest('base64url')})
  return login+'/v2/oauth/authorize?'+params
}
export async function complete(url){
 const request=pending
 if(!request||request.expires<Date.now()||url.searchParams.get('state')!==request.state)return undefined
 pending=null
 const code=url.searchParams.get('code')
 if(!code)return null
 const result=await exchange(code,request)
 await mkdir(dir,{recursive:true})
 await writeFile(file+'.tmp',JSON.stringify(result),{mode:0o600})
 await rename(file+'.tmp',file)
 return result
}
