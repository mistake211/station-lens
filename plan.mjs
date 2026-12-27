// Estimate throughput separately from the amount of capital available.
export function plan(rows,{budget,useBudget=true,thresholds={},cap,share,broker,tax,roi,volume,horizon=0,minOrders=1,pressure=100,reserve=0}){
 const rules={outbid:2,busy:4,queue:1,asks:2,orders:5,depth:1,volatile:15,falling:10,premium:20,days:30,...thresholds}
 const fee=value=>Math.max(100,value*broker/100)
 const maximum=useBudget?budget*cap/100:Infinity
 function size(b,funds){
  // With no spending or time limit, compare per-unit returns at scale.
  const atScale=!useBudget&&!horizon
  const qty=atScale?1:Math.floor(Math.min((funds-100)/b.bid,funds/(1+broker/100)/b.bid,horizon?b.rate*horizon:Infinity))
  const charge=atScale?value=>value*broker/100:fee
  if(qty<1)return
  const buy=b.bid*qty,sale=b.ask*qty,cost=buy+charge(buy)
  const profit=sale*(1-tax/100)-charge(sale)-cost-buy*reserve/100
  if(cost>funds||profit<=0||100*profit/cost<roi)return
  const proceeds=sale*(1-tax/100)-charge(sale)
  const maxBid=Math.min((proceeds-(atScale?0:100))/(1+reserve/100),proceeds/(1+(broker+reserve)/100))/qty
  return {qty,cost,profit,maxBid:Math.floor(maxBid*100)/100,roi:100*profit/cost,margin:100*profit/sale,daysToSell:qty/b.rate}
 }
 const candidates=[]
 for(const row of rows){
  const b={...row}
  const thin=Math.min(b.buyers??1,b.sellers??1)
  if(b.vol<volume||thin<minOrders)continue
  b.rate=Math.min(b.vol,b.recent??b.vol)*share/100
  if(!(b.rate>0))continue
  const batch=size(b,maximum)
  if(!batch)continue
  const depth=Math.min(b.bidDepth??Infinity,b.askDepth??Infinity)
  const support=Math.min(1,Math.sqrt(thin/10))*Math.min(1,Math.sqrt((depth+1)/(b.rate+1)))
  const stability=b.days/30/(1+(b.risk+Math.abs(b.trend??0)+Math.max(0,b.premium??0))/20)
  // Blend the one-hour snapshot proxy with measured events as coverage grows.
  const confidence=Math.min(1,(b.minutes||0)/60)
  const proxy=(b.recentBids||0)+0.4*(b.recentAsks||0)
  const observed=(b.outbidRate||0)+0.2*(b.newRate||0)+0.4*(b.undercuts||0)
  const activity=proxy*(1-confidence)+observed*confidence
  const congestion=Math.log1p((b.queue||0)/Math.max(1,b.vol))
  const competition=1/(1+pressure/100*(0.35*activity+0.25*congestion))
  const score=competition*Math.sqrt(b.rate*b.bid)*Math.min(batch.roi,100)*support*stability
  const flags=[]
  const flagKeys=[]
  function flag(key,label){flagKeys.push(key);flags.push(label)}
  if(b.outbidRate!=null&&b.outbidRate>=rules.outbid)flag('outbid','Frequent outbids')
  if(b.recentBids!=null&&b.recentBids>=rules.busy)flag('busy','Busy bids')
  if(b.queue>b.vol*rules.queue)flag('queue','Large queue')
  if(b.undercuts!=null&&b.undercuts>=rules.asks)flag('asks','Falling asks')
  if(thin<rules.orders)flag('orders','Few orders')
  if(depth<b.rate*rules.depth)flag('depth','Thin depth')
  if(b.risk>rules.volatile)flag('volatile','Volatile')
  if(b.trend < -rules.falling)flag('falling','Falling')
  if(b.premium>rules.premium)flag('premium','High ask')
  candidates.push({...b,...batch,spread:b.ask-b.bid,score,flags,flagKeys,limit:batch.cost,qty:0,cost:0,profit:0,daysToSell:null})
 }
 candidates.sort((a,b)=>b.score-a.score)
 // Redistribute funds left by capped items and whole-unit rounding.
 let remaining=budget
 for(let pass=0;useBudget&&pass<=candidates.length;pass++){
  const active=candidates.filter(b=>b.cost<b.limit&&b.score>0)
  const weights=active.reduce((s,b)=>s+b.score,0)
  const start=remaining
  for(const b of active){
   const funds=Math.min(maximum,b.cost+Math.min(remaining,start*b.score/weights))
   const next=size(b,funds)
   if(next&&next.cost>b.cost){
    remaining-=next.cost-b.cost
    Object.assign(b,next)
   }
  }
  if(start===remaining)break
 }
 const best=candidates[0]?.score||1
 return candidates.map((b,index)=>{
  if(!useBudget)Object.assign(b,{qty:null,cost:null,profit:null,limit:null})
  if(b.daysToSell>rules.days){b.flagKeys.push('days');b.flags.push('Over '+rules.days+' days')}
  return {...b,rank:index+1,rating:100*b.score/best,warning:b.flags.join(' · ')||'—',allocation:useBudget?100*b.cost/budget:null}
 })
}
