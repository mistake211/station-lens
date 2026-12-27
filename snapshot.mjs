import {readFileSync} from 'node:fs'
const read=name=>readFileSync(new URL(name,import.meta.url),'utf8')
export function snapshotHtml(data){
 const js=read('plan.mjs').replace('export ','')+read('ui.mjs').split('\n').slice(1).join('\n').split("$('scan').disabled=true")[0]
 return read('index.html').replace('<script type=module src="ui.mjs"></script>',()=>'<script>'+js+"\n$('controls').hidden=true;show("+JSON.stringify(data).replaceAll('<','\\u003c')+')</script>')
}
