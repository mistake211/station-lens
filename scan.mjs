import {writeFile} from 'node:fs/promises'
import {execFile} from 'node:child_process'
const [hub='jita',limit='60']=process.argv.slice(2)
import {scan} from "./market.mjs"
const snapshot=await scan(hub,limit)
import {snapshotHtml} from "./snapshot.mjs"
const html=snapshotHtml(snapshot)
const file=hub+'.html'
await writeFile(file,html)
console.log('Saved',file)
if(process.env.DISPLAY||process.env.WAYLAND_DISPLAY)execFile('xdg-open',[file],()=>{})
