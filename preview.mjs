import {readFileSync,writeFileSync} from 'node:fs'
import {snapshotHtml} from './snapshot.mjs'
const html=readFileSync('jita.html','utf8')
const data=JSON.parse((html.match(/const data=(.*), el=id/)||html.match(/hidden=true;show\((.*)\)<\/script>/))[1])
writeFileSync('preview.html',snapshotHtml(data))
