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
const {fees,authorize,complete,pilot,unlink}=await import('./account.mjs')
const times=[],starts=[]
let now=0
for(let i=0;i<500;i++){
 now+=delay(times,now)
 times.push(now)
 starts.push(now)
 assert(starts.filter(t=>t>now-60000).length<=95)
}
assert(starts.slice(1).every((t,i)=>t-starts[i]===633))
assert.equal(starts[499],315867)
// A previous process may still have spent the allowance in a burst.
const legacy=Array.from({length:95},(_,i)=>i*150)
assert.equal(delay(legacy,14100),45950)
assert.equal(delay(legacy,60050),0)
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
const auth=new URL(authorize(client))
const callback=new URL('http://127.0.0.1:48171/callback?code=test&state='+auth.searchParams.get('state'))
assert.equal((await complete(callback)).name,'Pilot')
assert.equal((await pilot()).rates.jita.tax,3.375)
assert.equal(await complete(callback),undefined)
await unlink()
assert.equal(await pilot(),null)
console.log('Mock SSO import, state replay rejection and unlink passed')
const browse={...opts,useBudget:false,budget:1,cap:0,horizon:0}
const markets=[b,{...b,bid:1,ask:2},{...b,bid:1e10,ask:2e10}]
const results=plan(markets,browse)
assert.equal(results.length,3)
assert.deepEqual(results,plan(markets,{...browse,budget:1e12,cap:100}))
assert(results.every(i=>i.cost===null&&i.allocation===null&&Number.isFinite(i.roi)))
assert.equal(plan(markets,{...browse,volume:101}).length,0)
assert.equal(plan(markets,{...browse,horizon:1}).length,2)
console.log('Budget-free ranking and filters passed')
const risky={...b,risk:16,premium:21,trend:-11,outbidRate:2,recentBids:4,undercuts:2,queue:101,bidDepth:0}
const [original]=plan([risky],opts)
assert.equal(original.flagKeys.length,9)
const thresholds={volatile:16,premium:21,falling:11,outbid:3,busy:5,asks:3,queue:2,orders:1,depth:0,days:.5}
const [changed]=plan([risky],{...opts,thresholds})
assert.deepEqual(changed.flagKeys,['days'])
assert.equal(original.cost,changed.cost)
console.log('Custom risk thresholds passed')

const {contracts,quantities,liquidation}=await import('./contracts.mjs')
const stack={type_id:42,quantity:3,is_included:true}
const bundle=quantities([stack,stack])
assert.equal(bundle.get(42),6)
for(const invalid of [{is_included:false},{is_blueprint_copy:true},{runs:-1},{quantity:0}]){
 assert.equal(quantities([stack,{...stack,...invalid}]),null)
}
const bids=[{price:20,volume_remain:4},{price:19,volume_remain:8,min_volume:3},{price:10,volume_remain:5}]
assert.equal(liquidation(bundle,new Map([[42,bids]])),100)
assert.equal(liquidation(bundle,new Map([[42,bids.slice(0,2)]])),null)
const contract={contract_id:7,type:'item_exchange',start_location_id:60003760,price:80,
 date_expired:new Date(Date.now()+3600000).toISOString(),date_issued:new Date().toISOString()}
global.fetch=async url=>{
 const page=Number(new URL(url).searchParams.get('page'))
 const response=rows=>Response.json(rows,{headers:{'x-pages':'2'}})
 if(url.includes('public/items/'))return response([stack])
 if(url.includes('contracts/public/'))return response(page===1?[contract]:[
  {...contract,contract_id:8,start_location_id:1},{...contract,contract_id:9,type:'auction'}])
 if(url.includes('order_type=buy'))return response([{...bids[page===1?2:0],order_id:page,type_id:42,is_buy_order:true,location_id:60003760}])
 if(url.includes('names/'))return response([{id:42,name:'Test mineral'}])
 throw Error(url)
}
const result=await contracts('jita',25,()=>{},new AbortController().signal)
assert.equal(result.checked,1)
assert.equal(result.rows[0].gross,100)
assert.equal(result.rows[0].contents,'6 × Test mineral')
console.log('Contract bundles, minimum fills, paging and station filters passed')

const nameBatches=[]
let historyCalls=0
global.fetch=async (url,opts)=>{
 const response=body=>Response.json(body,{headers:{'x-pages':'1'}})
 if(url.includes('names/')){
  const ids=JSON.parse(opts.body)
  nameBatches.push(ids.length)
  return response(ids.map(id=>({id,name:'Market '+id})))
 }
 if(url.includes('history/')){
  historyCalls++
  return response([])
 }
 if(url.includes('orders/')){
  const orders=Array.from({length:16001},(_,i)=>({location_id:60008494,type_id:i+1,price:10,is_buy_order:i!==0,volume_remain:100}))
  orders.push({...orders[1],is_buy_order:false,price:15})
  return response(orders)
 }
 throw Error(url)
}
const overview=await scan('amarr','overview',()=>{})
assert.equal(overview.rows.length,16001)
assert.equal(overview.total,1)
assert.equal(overview.rows[0][1],null)
assert.equal(overview.rows[1][4],50)
assert.equal(overview.rows[2][2],null)
assert.equal(nameBatches.length,17)
assert(Math.max(...nameBatches)<=1000)
assert.equal(historyCalls,0)
assert.equal((await scan('amarr','all',()=>{})).rows.length,1)
assert.equal(historyCalls,1)
assert.equal((await scan('demo',2500,()=>{})).rows.length,12)
assert.equal((await contracts('demo','all',()=>{})).checked,3)
console.log('16,001-item overview, batched names and unlimited scan options passed')
global.fetch=async url=>{
 const reply=rows=>Response.json(rows,{headers:{'x-pages':'1'}})
 if(url.includes('public/items/'))return reply([stack])
 if(url.includes('contracts/public/'))return reply(Array.from({length:501},(_,i)=>({...contract,contract_id:1000+i})))
 if(url.includes('order_type=buy'))return reply([{...bids[0],order_id:3,type_id:42,is_buy_order:true,location_id:60003760}])
 if(url.includes('names/'))return reply([{id:42,name:'Test mineral'}])
 throw Error(url)
}
assert.equal((await contracts('jita',500,()=>{})).rows.length,500)
assert.equal((await contracts('jita','all',()=>{})).rows.length,501)
console.log('Contract scans beyond 250 passed')
