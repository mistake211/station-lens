import {spawnSync} from 'node:child_process'
import {fileURLToPath} from 'node:url'

const desktop=fileURLToPath(new URL('./desktop.py',import.meta.url))
const result=spawnSync(process.env.STATION_LENS_PYTHON || 'python3',[desktop,process.execPath],{stdio:'inherit'})
if(result.error)throw result.error
process.exitCode=result.status ?? 1
