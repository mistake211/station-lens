import {mkdtempSync} from "node:fs"
process.env.XDG_STATE_HOME=mkdtempSync("/tmp/station-lens-test-")
import assert from 'node:assert/strict'
import {plan} from './plan.mjs'
const {scan,track}=await import('./market.mjs')
const opts={budget:100000000,cap:20,share:1,broker:3,tax:7.5,volume:1,roi:0,horizon:1}
const b={bid:10000,ask:20000,vol:100,days:30,risk:0}
const [r]=plan([b],opts)
assert.equal(r.cost,10300)
assert.equal(r.profit,7600)
assert.equal(r.margin,38)
assert.equal(r.roi,760000/10300)
assert.equal(plan([{...b,bid:1,ask:2}],opts).length,0)
const demo=await scan('demo',60,()=>{})
for(const rows of [demo.rows,Array(30).fill({...b,vol:1e8})]){
 for(const budget of [0,100,100000,100000000]){
  const items=plan(rows,{...opts,budget})
  assert(items.reduce((s,i)=>s+i.cost,0)<=budget)
  assert(items.every(i=>i.cost<=budget*.2&&i.qty<=i.vol*.01))
 }
}
console.log('Allocation and scanner checks passed')
const liquid={...b,buyers:20,sellers:20,vol:100000}
const unlimited={...opts,horizon:0,cap:100}
const pair=plan([liquid,{...liquid,buyers:1,risk:25}],unlimited)
assert(pair[0].cost>pair[1].cost)
assert(pair[0].qty>1000)
assert.equal(plan([liquid],{...unlimited,horizon:2})[0].qty,2000)
assert.equal(plan([{...liquid,sellers:1}],{...unlimited,minOrders:2}).length,0)
assert(demo.rows.every(b=>b.bidDepth>0&&b.askDepth>0&&Number.isFinite(b.trend)))
let calls=0
global.fetch=async url=>{
 calls++
 const body=url.includes('/orders/')?[{type_id:1,location_id:60003760,is_buy_order:url.endsWith('1'),price:url.endsWith('1')?10:20,volume_remain:300}]:url.includes('names')?[{id:1,name:'Test'}]:[]
 return Response.json(body,{headers:{'x-pages':'2',expires:new Date(Date.now()+60000).toUTCString()}})
}
for(let i=0;i<2;i++)assert.equal((await scan('jita',1,()=>{})).rows[0].bidDepth,300)
assert.equal(calls,4)
console.log('Depth, allocation, two-page scan and cache checks passed')
const sample=(minutes,bids,ask=200)=>({observed:minutes*60000,rows:[{id:1,bid:Math.max(...Object.values(bids)),ask,bids}]})
let state=track(sample(0,{a:100,b:95}))
const next=sample(6,{a:102,b:95,c:101,d:90},199)
state=track(next,state)
assert.equal(next.rows[0].newRate,20)
assert.equal(next.rows[0].outbidRate,20)
assert.equal(next.rows[0].undercuts,10)
const repeat=sample(6,{a:102})
state=track(repeat,state)
assert.equal(repeat.rows[0].minutes,6)
const gap=sample(60,{a:103})
track(gap,state)
assert.equal(gap.rows[0].minutes,6)
const ranked=plan([{...liquid,name:'busy',minutes:60,outbidRate:8},{...liquid,name:'quiet',minutes:60,outbidRate:0}],unlimited)
assert.equal(ranked[0].name,'quiet')
assert.equal(ranked[0].rating,100)
assert(ranked[0].cost>ranked[1].cost)
assert(plan([liquid],{...unlimited,reserve:2})[0].profit<plan([liquid],unlimited)[0].profit)
console.log('Competition and ranking checks passed')
const {delay}=await import('./throttle.mjs')
const {fees,account}=await import('./account.mjs')
const times=[],starts=[]
let now=0
for(let i=0;i<500;i++){
 now+=delay(times,now)
 times.push(now)
 starts.push(now)
 assert(starts.filter(t=>t>now-60000).length<=95)
}
assert.equal(starts[59],8850)
assert.equal(starts[95],60050)
const skills=[{skill_id:16622,active_skill_level:5},{skill_id:3446,active_skill_level:4}]
const rates=fees(skills,[{from_id:1,standing:5},{from_id:2,standing:-2}],1,2)
assert.equal(rates.tax,3.375)
assert.equal(rates.broker,1.76)
assert.equal(fees([],[],1,2).broker,3)
console.log('500 simulated history starts and fee checks passed')
import {generateKeyPairSync,sign} from 'node:crypto'
const {publicKey,privateKey}=generateKeyPairSync('rsa',{modulusLength:2048})
const client='testclient'
const encode=obj=>Buffer.from(JSON.stringify(obj)).toString('base64url')
const payload=encode({alg:'RS256',kid:'test'})+'.'+encode({iss:'login.eveonline.com',aud:[client,'EVE Online'],sub:'CHARACTER:EVE:123',exp:Date.now()/1000+60,name:'Pilot'})
const token=payload+'.'+sign('RSA-SHA256',Buffer.from(payload),privateKey).toString('base64url')
global.fetch=async url=>Response.json(url.endsWith('/token')?{access_token:token}:url.includes('.well-known')?{jwks_uri:'https://test/keys'}:url.endsWith('keys')?{keys:[{...publicKey.export({format:'jwk'}),kid:'test'}]}:url.endsWith('/skills/')?{skills}:url.endsWith('/standings/')?[]:{owner:1})
const request=path=>account({method:'POST',headers:{'x-local':'1'}},{setHeader(){},writeHead(status){this.status=status;return this},end(body){return body??this.status}},new URL(path,'http://localhost'))
const auth=new URL(await request('/link?id='+client))
const callback='/callback?code=test&state='+auth.searchParams.get('state')
assert.equal(await request(callback),303)
assert.equal(JSON.parse(await request('/pilot')).rates.jita.tax,3.375)
assert.equal(await request(callback),'Sign-in expired. Start again in Station Lens.')
await request('/unlink')
assert.equal(await request('/pilot'),'null')
console.log('Mock SSO import, state replay rejection and unlink passed')
