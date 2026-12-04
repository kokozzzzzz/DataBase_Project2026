export type Row=Record<string,any>
export interface PageResult {items:Row[];total:number;page:number;page_size:number;statuses?:string[]}
export async function get<T=Row>(path:string,params:Record<string,unknown>={}):Promise<T>{
  const query=new URLSearchParams()
  Object.entries(params).forEach(([key,value])=>{if(value!==undefined&&value!==null&&value!=='')query.set(key,String(value))})
  const controller=new AbortController();const timer=setTimeout(()=>controller.abort(),15000)
  try{
    const response=await fetch(`/api${path}${query.size?'?'+query:''}`,{signal:controller.signal,credentials:'same-origin'})
    if(response.status===401)window.dispatchEvent(new Event('console:unauthorized'))
    if(!response.ok){
      const body=await response.json().catch(()=>({}))
      throw new Error(typeof body.detail==='string'?body.detail:`请求未完成（${response.status}），请稍后重试。`)
    }
    return response.json()
  }catch(error){
    if(error instanceof Error&&error.name==='AbortError')throw new Error('读取超时，请检查服务连接后重试。')
    if(error instanceof TypeError)throw new Error('暂时无法连接工作台服务，请稍后重试。')
    throw error
  }finally{clearTimeout(timer)}
}
export const money=(value:unknown)=>value===null||value===undefined?'—':Number(value).toLocaleString('zh-CN',{minimumFractionDigits:2,maximumFractionDigits:2})
export const number=(value:unknown,digits=0)=>value===null||value===undefined?'—':Number(value).toLocaleString('zh-CN',{maximumFractionDigits:digits})
export const time=(value:unknown)=>value?String(value).replace('T',' ').slice(0,19):'—'
export function exportPage(rows:Row[],columns:{key:string;label:string}[],filename:string){
  const cell=(value:unknown)=>{let text=value==null?'':String(value);if(/^[=+@\-\t\r]/.test(text))text="'"+text;return '"'+text.replaceAll('"','""')+'"'}
  const content='\uFEFF'+[columns.map(c=>cell(c.label)).join(','),...rows.map(row=>columns.map(c=>cell(row[c.key])).join(','))].join('\r\n')
  const url=URL.createObjectURL(new Blob([content],{type:'text/csv;charset=utf-8'}));const link=document.createElement('a');link.href=url;link.download=filename;link.click();setTimeout(()=>URL.revokeObjectURL(url),1000)
}

export async function post<T=Row>(path:string,body:unknown={},csrf='',extraHeaders:Record<string,string>={}):Promise<T>{
  const controller=new AbortController();const timer=setTimeout(()=>controller.abort(),15000)
  try{
    const response=await fetch('/api'+path,{method:'POST',credentials:'same-origin',signal:controller.signal,headers:{'Content-Type':'application/json','X-Console-Request':'1',...(csrf?{'X-CSRF-Token':csrf}:{}),...extraHeaders},body:JSON.stringify(body)})
    const data=await response.json().catch(()=>({}))
    if(response.status===401)window.dispatchEvent(new Event('console:unauthorized'))
    if(!response.ok)throw new Error(typeof data.detail==='string'?data.detail:(data.detail?.message||'输入不符合要求，请检查表单后重试'))
    return data
  }catch(error){
    if(error instanceof Error&&error.name==='AbortError')throw new Error('请求超时，操作可能已保存；请保持内容不变重试，系统会核对重复请求。')
    if(error instanceof TypeError)throw new Error('暂时无法连接服务，请保持内容不变后重试。')
    throw error
  }finally{clearTimeout(timer)}
}

export async function operate<T=Row>(path:string,body:unknown,key:string):Promise<T>{
  const session=await get<{csrf_token:string}>('/auth/me')
  return post<T>(path,body,session.csrf_token,{'Idempotency-Key':key})
}
