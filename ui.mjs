import {plan} from './plan.mjs'
const $=id=>document.getElementById(id)
const format=n=>n.toLocaleString('en-US',{maximumFractionDigits:2})
const fields={pressure:['Competition %',100],reserve:['Relist reserve %',0],cap:['Max per item %',20],share:['Daily share %',1],horizon:['Max days (0 = off)',0],minOrders:['Min orders / side',1],broker:['Broker each side %',3],tax:['Sales tax %',7.5],roi:['Min profit %',0],volume:['Min units/day',1]}
const columns={rank:'Rank',name:'Item',rating:'Score',cost:'Recommended ISK',qty:'Units',profit:'Net profit',roi:'Profit %',outbidRate:'Outbids/h',recentBids:'Busy bids · 1h',warning:'Risk flags',maxBid:'Break-even bid',newRate:'New buys/h',undercuts:'Ask drops/h',minutes:'Observed min',queue:'Units at bid',recentAsks:'Busy asks · 1h',allocation:'Budget %',daysToSell:'Est. days',margin:'Margin %',vol:'Volume/day',recent:'7d units/day',trend:'7d change %',premium:'Ask vs 7d %',bidDepth:'Bid depth ±2%',askDepth:'Ask depth ±2%',bid:'Bid',ask:'Ask',spread:'Spread',days:'Active days',risk:'Variation %',buyers:'Buy orders',sellers:'Sell orders'}
let data,sort='rank',dir=1,controller
let pilot
function applyFees(){
 const hub=data?.hub||$('hub').value.toLowerCase()
 const rates=pilot?.rates[hub]
 if(!rates){
  if(pilot){$('broker').value=3;$('tax').value=7.5;$('rates').textContent='Demo uses base rates.'}
  return
 }
 $('broker').value=rates.broker
 $('tax').value=rates.tax
 $('rates').textContent='Accounting '+rates.accounting+' · Broker Relations '+rates.relations+' · '+hub+' faction '+format(rates.empire)+' · corporation '+format(rates.corp)+' · Imported '+new Date(pilot.time).toLocaleString()
}
for(const [id,[label,value]] of Object.entries(fields)){
 const l=document.createElement('label'),input=document.createElement('input')
 Object.assign(input,{type:'number',id,min:0,step:'any',required:true,value})
 if(!['volume','roi','horizon','minOrders','pressure'].includes(id))input.max=100
 l.append(label,input)
 $('settings').append(l)
}
function render(){
 if(!data)return
 const options={}
 $('rows').replaceChildren()
 $('slow').textContent=''
 for(const id of ['budget',...Object.keys(fields)]){
  if(!$(id).validity.valid){
   for(const key of ['spent','profit','return','left'])$(key).textContent='—'
   $('count').textContent='Check the value for '+$(id).parentElement.textContent
   return
  }
  options[id]=+$(id).value
 }
 const items=plan(data.rows,options)
 const sum=k=>items.reduce((s,b)=>s+b[k],0)
 const cost=sum('cost'),profit=sum('profit')
 $('spent').textContent=format(cost)
 $('profit').textContent=format(profit)
 $('return').textContent=cost?format(100*profit/cost)+'%':'—'
 $('left').textContent=format(options.budget-cost)
 const slow=items.filter(b=>b.daysToSell>30)
 $('slow').textContent=slow.length?format(slow.reduce((s,b)=>s+b.cost,0))+' ISK in '+slow.length+' positions may take over 30 days to sell. Set Max days to limit exposure.':''
 const shown=items.filter(b=>($('view').value==='all'||b.qty)&&b.name.toLowerCase().includes($('query').value.trim().toLowerCase()))
 shown.sort((a,b)=>a[sort]==null||b[sort]==null?Number(a[sort]==null)-Number(b[sort]==null):dir*(['name','warning'].includes(sort)?a[sort].localeCompare(b[sort]):a[sort]-b[sort]))
 $('count').textContent=shown.length?shown.length+' shown · '+items.filter(b=>b.qty).length+' funded across the full plan · Select a heading to sort':'No matches. Check search, fees, budget and volume limits.'
 $('head').replaceChildren()
 for(const [key,label] of Object.entries(columns)){
  const th=document.createElement('th'),btn=document.createElement('button')
  btn.textContent=label+(key===sort?(dir===1?' ↑':' ↓'):'')
  btn.onclick=()=>{dir=key===sort?-dir:['name','rank','risk'].includes(key)?1:-1;sort=key;render()}
  th.append(btn);$('head').append(th)
 }
 for(const b of shown){
  const tr=$('rows').insertRow()
  for(const key of Object.keys(columns)){
   tr.insertCell().textContent=b[key]==null?'—':typeof b[key]==='string'?b[key]:key==='daysToSell'&&b[key]<0.01?'<0.01':format(b[key])+(['roi','margin','risk','trend','premium','allocation'].includes(key)?'%':'')
  }
 }
}
function show(snapshot){
 if(!snapshot)return
 data=snapshot
 applyFees()
 const hub=data.hub[0].toUpperCase()+data.hub.slice(1)
 $('hub').value=hub
 const coverage=data.rows.filter(b=>b.minutes>0).length
 $('coverage').textContent=coverage?coverage+' items with measured competition · Rates cover sampled intervals in the last 24 hours.':data.rows[0]?.recentBids!=null?'Using recent active orders. Repeat scans 4–30 minutes apart to measure competition.':'Rescan to start measuring competition. Missing values are shown as —.'
 $('title').textContent=hub==='Demo'?'Demo · Fictional prices':hub+' station trades'
 $('stamp').textContent='Snapshot · '+new Date(data.time).toLocaleString()+' · '+data.rows.length+' of '+data.total+' markets analyzed'+(data.elapsed!=null?' · Scan took '+format(data.elapsed/1000)+'s':'')+(data.rows[0]?.bidDepth==null?' · Rescan for depth and weekly trends':'')
 render()
}
$('ranked').onclick=()=>{sort='rank';dir=1;render()}
document.querySelectorAll('input, #view').forEach(i=>i.oninput=render)
$('scan').onclick=async()=>{
 if(controller){$('monitor').checked=false;return controller.abort()}
 controller=new AbortController()
 $('scan').textContent='Cancel'
 $('hub').disabled=$('limit').disabled=true
 $('notice').textContent='Requesting market orders…'
 try{
  const response=await fetch('/scan?hub='+$('hub').value.toLowerCase()+'&limit='+$('limit').value,{method:'POST',headers:{'X-Local':'1'},signal:controller.signal})
  if(!response.ok)throw Error(await response.text())
  let buffer=''
  for await(const chunk of response.body.pipeThrough(new TextDecoderStream())){
   const lines=(buffer+chunk).split('\n')
   buffer=lines.pop()
   for(const line of lines){
    const msg=JSON.parse(line)
    if(msg.error)throw Error(msg.error)
    $('notice').textContent=msg.status||''
    if(msg.data){sort='rank';dir=1;show(msg.data)}
   }
  }
 }catch(e){$('notice').textContent=controller.signal.aborted?'Scan cancelled.':'Scan failed · '+e.message}
 finally{controller=null;$('scan').textContent='Scan market';$('hub').disabled=$('limit').disabled=false}
}
$('quit').onclick=async()=>{await fetch('/quit',{method:'POST',headers:{'X-Local':'1'}});$('controls').hidden=true;$('notice').textContent='Station Lens stopped. You can close this tab.'}
let timer
$('monitor').onchange=()=>{
 clearInterval(timer)
 if($('monitor').checked){
  if(!controller)$('scan').click()
  timer=setInterval(()=>{if($('monitor').checked&&!controller)$('scan').click()},360000)
 }
}
$('scan').disabled=true
$('account').hidden=false
$('link').onclick=async()=>{
 const response=await fetch('/link?id='+encodeURIComponent($('client').value.trim()),{method:'POST',headers:{'X-Local':'1'}})
 const text=await response.text()
 if(response.ok)location.assign(text)
 else $('notice').textContent=text
}
$('unlink').onclick=async()=>{
 const response=await fetch('/unlink',{method:'POST',headers:{'X-Local':'1'}})
 if(response.ok)location.reload()
}
try{
 pilot=await (await fetch('/pilot')).json()
 if(pilot){
  $('pilot').textContent=pilot.name+' · Imported trading fees'
  $('client').value=pilot.client_id
  $('link').textContent='Refresh via EVE SSO'
  $('unlink').hidden=false
  applyFees()
 }
 if(location.hash==='#cancelled')$('notice').textContent='EVE sign-in cancelled.'
 show(await (await fetch('/last')).json())
}finally{$('scan').disabled=false}
