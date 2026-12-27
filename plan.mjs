// Estimate throughput separately from the amount of capital available.
export function plan(rows,{budget,cap,share,broker,tax,roi,volume,horizon=0,minOrders=1,pressure=100,reserve=0}){
 const fee=value=>Math.max(100,value*broker/100)
 const maximum=budget*cap/100
 function size(b,funds){
  const qty=Math.floor(Math.min((funds-100)/b.bid,funds/(1+broker/100)/b.bid,horizon?b.rate*horizon:Infinity))
  if(qty<1)return
  const buy=b.bid*qty,sale=b.ask*qty,cost=buy+fee(buy)
  const profit=sale*(1-tax/100)-fee(sale)-cost-buy*reserve/100
  if(cost>funds||profit<=0||100*profit/cost<roi)return
  const proceeds=sale*(1-tax/100)-fee(sale)
  const maxBid=Math.min((proceeds-100)/(1+reserve/100),proceeds/(1+(broker+reserve)/100))/qty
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
  if(b.outbidRate>=2)flags.push('Frequent outbids')
  if(b.recentBids>=4)flags.push('Busy bids')
  if(b.queue>b.vol)flags.push('Large queue')
  if(b.undercuts>=2)flags.push('Falling asks')
  if(thin<5)flags.push('Few orders')
  if(depth<b.rate)flags.push('Thin depth')
  if(b.risk>15)flags.push('Volatile')
  if(b.trend < -10)flags.push('Falling')
  if(b.premium>20)flags.push('High ask')
  candidates.push({...b,...batch,spread:b.ask-b.bid,score,flags,limit:batch.cost,qty:0,cost:0,profit:0,daysToSell:null})
 }
 candidates.sort((a,b)=>b.score-a.score)
 // Redistribute funds left by capped items and whole-unit rounding.
 let remaining=budget
 for(let pass=0;pass<=candidates.length;pass++){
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
  if(b.daysToSell>30)b.flags.push('Over 30 days')
  return {...b,rank:index+1,rating:100*b.score/best,warning:b.flags.join(' · ')||'—',allocation:100*b.cost/budget}
 })
}
