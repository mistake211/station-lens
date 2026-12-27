import {hubs,esi,poolMap} from './market.mjs'

export function quantities(items){
 const totals=new Map()
 for(const item of items){
  if(item.is_included!==true||item.is_blueprint_copy||item.runs!=null||
     item.is_singleton||!Number.isSafeInteger(item.quantity)||item.quantity<=0)return null
  totals.set(item.type_id,(totals.get(item.type_id)||0)+item.quantity)
 }
 return totals.size?totals:null
}

export function liquidation(bundle,book){
 let gross=0
 for(const [type,qty] of bundle){
  let left=qty
  for(const order of book.get(type)||[]){
   const available=order.volume_remain
   if(left<Math.min(order.min_volume||1,available))continue
   const count=Math.min(left,available)
   gross+=count*order.price
   left-=count
   if(!left)break
  }
  if(left)return null
 }
 return gross
}

async function pages(api,path,log){
 const [rows,count]=await api(path+'?page=1')
 if(!count)throw Error('Missing ESI page count for '+path)
 const all=[...rows]
 let done=1
 log?.(done,count)
 await poolMap(Array.from({length:count-1},(_,i)=>i+2),async page=>{
  const [more]=await api(path+'?page='+page)
  all.push(...more)
  log?.(++done,count)
 })
 return all
}

export async function contracts(hub,limit,log,signal){
 const demo=hub==='demo'
 if((!demo&&!Object.hasOwn(hubs,hub))||![25,60,120,250,500,1000,2500,'all'].includes(limit))throw Error('Invalid contract search')
 const [region,station]=hubs[demo?'jita':hub]
 const api=demo?fixture:esi(region,station,signal)
 log('Finding public contracts…')
 const regionRows=await pages(api,'contracts/public/'+region+'/',(i,n)=>log('Contract page '+i+' of '+n))
 const eligible=[...new Map(regionRows.filter(c=>c.type==='item_exchange'&&c.start_location_id===station&&
  c.price>0&&!c.reward&&Date.parse(c.date_expired)>Date.now()).map(c=>[c.contract_id,c])).values()]
 eligible.sort((a,b)=>Date.parse(b.date_issued)-Date.parse(a.date_issued))
 const selected=limit==='all'?eligible:eligible.slice(0,limit)
 const bundles=[]
 let done=0,unavailable=0
 await poolMap(selected,async c=>{
  try{
   const items=await pages(api,'contracts/public/items/'+c.contract_id+'/')
   const bundle=quantities(items)
   if(bundle)bundles.push({c,bundle})
  }catch(e){
   if(!/ HTTP (404|410)$/.test(e.message))throw e
   unavailable++
  }
  log('Checking contents '+(++done)+' of '+selected.length)
 })
 const types=new Set(bundles.flatMap(b=>[...b.bundle.keys()]))
 const book=new Map(),seen=new Set()
 let count=1,loaded=0
 async function bids(page){
  const [orders,n]=await api('markets/'+region+'/orders/?order_type=buy&page='+page)
  if(!n)throw Error('Missing market page count')
  if(page===1)count=n
  for(const o of orders){
   if(o.location_id!==station||!o.is_buy_order||!types.has(o.type_id)||seen.has(o.order_id))continue
   seen.add(o.order_id)
   if(!book.has(o.type_id))book.set(o.type_id,[])
   book.get(o.type_id).push(o)
  }
  log('Buy orders '+(++loaded)+' of '+count)
 }
 if(types.size){
  await bids(1)
  await poolMap(Array.from({length:count-1},(_,i)=>i+2),bids)
 }
 for(const orders of book.values())orders.sort((a,b)=>b.price-a.price)
 const rows=[]
 for(const {c,bundle} of bundles){
  const gross=liquidation(bundle,book)
  if(gross===null||Date.parse(c.date_expired)<=Date.now())continue
  rows.push({id:c.contract_id,price:c.price,gross,expires:c.date_expired,items:[...bundle]})
 }
 const ids=[...new Set(rows.flatMap(r=>r.items.map(([id])=>id)))]
 const names=new Map()
 for(let i=0;i<ids.length;i+=1000){
  const [labels]=await api('universe/names/',ids.slice(i,i+1000))
  for(const label of labels)names.set(label.id,label.name)
 }
 for(const row of rows){
  row.contents=row.items.map(([id,q])=>q.toLocaleString('en-US')+' × '+(names.get(id)||'Type '+id)).join(' · ')
  delete row.items
 }
 return {hub,rows,checked:selected.length,total:eligible.length,unavailable}
}

function fixture(path,ids){
 if(ids)return [[{id:1,name:'Tritanium'},{id:2,name:'Pyerite'}]]
 if(path.includes('items/')){
  const id=Number(path.split('/')[3])
  return [[{type_id:1,quantity:10000,is_included:true},...(id===2?[{type_id:2,quantity:5000,is_included:true}]:[])],1]
 }
 if(path.includes('orders/'))return [[4,9].map((price,i)=>({order_id:i+1,type_id:i+1,price,volume_remain:50000,is_buy_order:true,location_id:hubs.jita[1]})),1]
 return [[30000,62000,45000].map((price,i)=>({contract_id:i+1,type:'item_exchange',start_location_id:hubs.jita[1],
  price,date_issued:new Date().toISOString(),date_expired:new Date(Date.now()+86400000).toISOString()})),1]
}
