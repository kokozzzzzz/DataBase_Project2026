import {shallowRef} from 'vue'
import {get,type Row} from './api'
export const paths=shallowRef<Record<string,Row>>({})
export const hasPath=(path:string)=>Boolean(paths.value['/api'+path])
export const memberApi=()=>hasPath('/d-operations/promotion-management')
export const arrivalApi=()=>hasPath('/a/commands')&&hasPath('/a/options')
let init:Promise<void>|undefined
export function discover(){
  if(!init)init=get<Row>('/openapi.json').then(s=>{paths.value=s.paths||{}}).catch(()=>{init=undefined})
  return init
}
export function today(){
  return new Date(Date.now()+8*3600000).toISOString().slice(0,10)
}
export function monthRange(month:string){
  const [y,m]=month.split('-').map(Number)
  return {period_start:month+'-01',period_end:new Date(Date.UTC(y,m,1)).toISOString().slice(0,10)}
}
