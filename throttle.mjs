import {mkdirSync,readFileSync,writeFileSync,renameSync,rmdirSync} from 'node:fs'
import {join} from 'node:path'
import {homedir} from 'node:os'
import {setTimeout as sleep} from 'node:timers/promises'
export const dir=join(process.env.XDG_STATE_HOME||join(homedir(),'.local/state'),'station-lens')
// Even spacing prevents a burst from exhausting the entire rolling window.
// Retain the window check for timestamps written by earlier versions.
const windowMs=60050, allowance=95
const intervalMs=Math.ceil(windowMs/allowance)
export function delay(times,now){
 while(times.length&&times[0]<=now-windowMs)times.shift()
 return Math.max(0,(times.at(-1)??-Infinity)+intervalMs-now,times.length>=allowance?times[0]+windowMs-now:0)
}
// Share the rolling window across local CLI scans, desktop sessions and restarts.
export async function historySlot(signal,onWait){
 mkdirSync(dir,{recursive:true})
 const file=join(dir,'history-times.json'),lock=file+'.lock'
 const start=Date.now()
 for(;;){
  signal?.throwIfAborted()
  try{mkdirSync(lock)}catch(e){
   if(e.code!=='EEXIST'||Date.now()-start>90000)throw e
   await sleep(20,undefined,{signal})
   continue
  }
  let wait
  try{
   let times=[]
   try{times=JSON.parse(readFileSync(file,'utf8'))}catch(e){if(e.code!=='ENOENT')throw e}
   const now=Date.now()
   wait=delay(times,now)
   if(!wait){
    times.push(now)
    writeFileSync(file+'.tmp',JSON.stringify(times))
    renameSync(file+'.tmp',file)
    return
   }
  }finally{rmdirSync(lock)}
  if(wait>1000)onWait?.(Date.now()+wait,"History request limit")
  await sleep(wait,undefined,{signal})
 }
}
