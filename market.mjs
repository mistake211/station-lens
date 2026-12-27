import {historySlot,dir} from "./throttle.mjs"
import {readFile,writeFile,mkdir,rename} from "node:fs/promises"
import {setTimeout as sleep} from 'node:timers/promises'
const cache=new Map()
let blockedUntil=0
async function poolMap(list,worker){
 let index=0
 await Promise.all(Array.from({length:Math.min(6,list.length)},async()=>{
  while(index<list.length)await worker(list[index++])
 }))
}
export const hubs={jita:[10000002,60003760],amarr:[10000043,60008494],dodixie:[10000032,60011866],rens:[10000030,60004588],hek:[10000042,60005686]}
export async function scan(hub,limit,log=console.log,signal){
const demo=hub==="demo"
if(!Object.hasOwn(hubs,hub)&&!demo||!Number.isInteger(+limit)||limit<1||limit>250)throw Error('Usage: node scan.mjs jita|amarr|dodixie|rens|hek|demo [1-250]')
const [region,station]=hubs[demo?'jita':hub], now=Date.now()
const day=i=>new Date(now-i*86400000).toISOString().slice(0,10)
const labels=['Tritanium','Pyerite','Mexallon','Isogen','Nocxium','Zydrine','Megacyte','Morphite','Scourge Heavy Missile','Damage Control II','Vexor','Hobgoblin II']
function fixture(path,ids){
 if(ids)return [ids.map(id=>({id,name:labels[id-1]}))]
 if(path.includes('orders'))return [labels.flatMap((_,i)=>Array.from({length:4+i},(_,j)=>({order_id:i*100+j,issued:new Date(now-j*900000).toISOString(),type_id:i+1,location_id:station,is_buy_order:j%2===0,price:[4,9,58,120,600,1100,2400,32000,55,420000,12000000,330000][i]*(j%2?1.18+i%5*.07:1),volume_remain:10000}))),1]
 const id=+path.split('=').pop()
 return [Array.from({length:30},(_,i)=>({date:day(i+1),average:100+Math.sin(i)*id,volume:Math.floor(2000000/id**4*(1+Math.sin(i)*.4))}))]
}
async function api(path,ids){
 if(demo)return fixture(path,ids)
 const key=path+JSON.stringify(ids)
 const cached=cache.get(key)
 if(cached?.until>Date.now())return cached.result
 cache.delete(key)
 const disk=path.includes("/history/")?dir+"/history/"+region+"-"+Number(path.split("=").pop())+".json":null
 if(disk){
  try{const saved=JSON.parse(await readFile(disk,"utf8"));if(saved.until>Date.now()){cache.set(key,saved);return saved.result}}catch{}
 }
 for(let i=0;i<4;i++){
 const history=path.includes('/history/')
 while(Date.now()<blockedUntil){
  await sleep(Math.max(1,blockedUntil-Date.now()),undefined,{signal})
 }
 if(history)await historySlot(signal)
 const r=await fetch('https://esi.evetech.net/latest/'+path,{method:ids?'POST':'GET',body:ids&&JSON.stringify(ids),headers:{'User-Agent':'StationLens/1.0 '+(process.env.EVE_CONTACT||''),'Content-Type':'application/json'},signal:AbortSignal.any([AbortSignal.timeout(30000),...(signal?[signal]:[])])})
 if(r.ok){
  const result=[await r.json(),Number(r.headers.get('x-pages')),Date.parse(r.headers.get('last-modified'))||Date.parse(r.headers.get('date'))||Date.now()]
  if(path.includes("/orders/"))result[0]=result[0].filter(o=>o.location_id===station)
  const until=Date.parse(r.headers.get('expires'))
  if(until>Date.now()){
   for(const [k,v] of cache)if(v.until<=Date.now())cache.delete(k)
   if(cache.size>=1500)cache.delete(cache.keys().next().value)
   cache.set(key,{result,until})
   if(disk){
    const tmp=disk+"."+process.pid+".tmp"
    await mkdir(dir+"/history",{recursive:true})
    await writeFile(tmp,JSON.stringify({result,until}))
    await rename(tmp,disk)
   }
  }
  return result
 }
 if(r.status===429)blockedUntil=Date.now()+1000*(Number(r.headers.get('retry-after'))||2**i)
 if(i===3||r.status!==429&&r.status<500)throw Error(path+' HTTP '+r.status)
 await sleep(1000*(Number(r.headers.get('retry-after'))||2**i),undefined,{signal})
 }
}
const book=new Map()
let total=1,done=0,observed=0
async function page(p){
 const [orders,pages,stamp]=await api('markets/'+region+'/orders/?order_type=all&page='+p)
 observed=Math.max(observed,stamp||now)
 if(!pages)throw Error('Missing ESI page count')
 if(p===1)total=pages
 log('Order page',++done,'of',total)
 for(const o of orders){
 if(o.location_id!==station)continue
 const id=o.type_id,b=book.get(id)||{id,bid:0,ask:Infinity,buyers:0,sellers:0,orders:[]}
 if(o.is_buy_order){b.bid=Math.max(b.bid,o.price);b.buyers++}
 else{b.ask=Math.min(b.ask,o.price);b.sellers++}
 b.orders.push([o.is_buy_order,o.price,o.volume_remain,o.order_id,Date.parse(o.issued)])
 book.set(id,b)
 }
}
await page(1)
await poolMap(Array.from({length:total-1},(_,i)=>i+2),page)
const pool=[...book.values()].filter(b=>b.bid&&b.ask<Infinity&&b.ask>b.bid)
const priority=b=>Math.min(b.ask/b.bid-1,.5)*Math.sqrt(b.buyers*b.sellers)*Math.min(1,Math.min(b.buyers,b.sellers)/5)
const rows=pool.sort((a,b)=>priority(b)-priority(a)).slice(0,+limit)
if(!rows.length)throw Error('No matching two-sided markets')
const [names]=await api('universe/names/',rows.map(b=>b.id))
let completed=0
await poolMap(rows,async b=>{
 b.bidDepth=0
 b.askDepth=0
 b.bids={}
 b.recentBids=0
 b.recentAsks=0
 b.queue=0
 for(const [buy,price,qty,id,issued] of b.orders){
  if(buy&&id!=null)b.bids[id]=price
  if(buy&&price===b.bid)b.queue+=qty
  if(issued>=observed-3600000){
   if(buy&&price>=b.bid*.98)b.recentBids++
   if(!buy&&price<=b.ask*1.02)b.recentAsks++
  }
  if(buy&&price>=b.bid*.98)b.bidDepth+=qty
  if(!buy&&price<=b.ask*1.02)b.askDepth+=qty
 }
 delete b.orders
 b.name=names.find(n=>n.id===b.id)?.name||String(b.id)
 const [history]=await api('markets/'+region+'/history/?type_id='+b.id)
 const h=history.filter(d=>d.date>=day(30)&&d.date<day(0))
 const avg=h.reduce((s,d)=>s+d.average,0)/h.length
 b.vol=h.reduce((s,d)=>s+d.volume,0)/30
 b.days=h.filter(d=>d.volume>0).length
 b.risk=avg?100*Math.sqrt(h.reduce((s,d)=>s+(d.average/avg-1)**2,0)/h.length):100
 const week=h.filter(d=>d.date>=day(7))
 const prior=h.filter(d=>d.date<day(7)&&d.date>=day(14))
 const mean=list=>list.reduce((s,d)=>s+d.average,0)/list.length
 b.recent=week.reduce((s,d)=>s+d.volume,0)/7
 b.trend=week.length&&prior.length?100*(mean(week)/mean(prior)-1):null
 b.premium=week.length?100*(b.ask/mean(week)-1):null
 log('History',++completed,'of',rows.length,'·',b.name)
})
return {hub,rows,observed,total:pool.length,time:new Date(now).toISOString(),elapsed:Date.now()-now}
}

// Compare distinct order books for the same station. Keep only the previous
// IDs and 24 hours of interval totals, never extrapolate across a long gap.
export function track(snapshot,previous={}){
 const now=snapshot.observed
 const current={}
 for(const b of snapshot.rows){
  const old=previous[b.id]
  const minutes=old?(now-old.time)/60000:Infinity
  const samples=(old?.samples||[]).filter(s=>s.time>now-86400000)
  const update=minutes>=4
  if(update&&minutes<=30){
   let added=0,beaten=0
   for(const [id,price] of Object.entries(b.bids)){
    if(!Object.hasOwn(old.bids,id))added++
    if(price>old.bid&&(old.bids[id]??0)<price)beaten++
   }
   samples.push({time:now,minutes,added,beaten,undercut:Number(b.ask<old.ask)})
  }
  current[b.id]=update?{time:now,bids:b.bids,bid:b.bid,ask:b.ask,samples}:old
  delete b.bids
  const sum=key=>samples.reduce((n,s)=>n+s[key],0)
  b.minutes=sum('minutes')
  if(b.minutes){
   b.newRate=60*sum('added')/b.minutes
   b.outbidRate=60*sum('beaten')/b.minutes
   b.undercuts=60*sum('undercut')/b.minutes
  }
 }
 return current
}
