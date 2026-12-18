export type Row=Record<string,any>
export interface PageResult {items:Row[];total:number;page:number;page_size:number;statuses?:string[]}

const fieldLabels: Record<string,string> = {
  user_ids:'用户编号', order_id:'订单编号', station_id:'场站', promotion_id:'活动',
  vehicle_id:'车辆', fleet_id:'车队', target_level_id:'目标等级', change_reason:'变更原因',
  invoice_amount:'开票金额', invoice_number:'发票号码', amount:'金额',
  period_start:'账期开始', period_end:'账期截止', tariff_bands:'费率时段',
  adjustment_amount:'调整金额', difference_id:'差异编号', settlement_id:'结算单编号',
  initial_kwh:'起始读数', readings:'表计读数', effective_at:'生效时间',
}
const validationMessages: Record<string,string> = {
  missing:'必填', extra_forbidden:'此字段不允许提交', string_too_long:'文字过长',
  string_too_short:'输入内容过短', decimal_parsing:'请输入有效金额或小数',
  decimal_max_places:'小数位数超出限制', int_parsing:'请输入整数',
  greater_than:'数值低于允许范围', greater_than_equal:'数值低于允许范围',
  less_than:'数值超出上限', less_than_equal:'数值超出上限',
}

function responseError(status:number, detail:unknown) {
  if (typeof detail==='string' && detail) return detail
  if (detail && typeof detail==='object' && 'message' in detail && typeof detail.message==='string') return detail.message
  if (status===422 && Array.isArray(detail)) {
    const issues=detail.map(issue=>{
      const location:unknown[]=Array.isArray(issue?.loc)?issue.loc:[]
      const segments=location.filter(item=>typeof item==='string' && !['body','query','path'].includes(item) && !item.includes('.'))
      const key=String(segments.at(-1)??'')
      const fallback=typeof issue?.msg==='string'?issue.msg.replace(/^Value error, /,''):''
      const reason=validationMessages[String(issue?.type)] ?? (/[\u3400-\u9fff]/.test(fallback)?fallback:'请核对格式和取值')
      return `${fieldLabels[key]??(key||'表单')}：${reason}`
    })
    if (issues.length) return [...new Set(issues)].slice(0,3).join('；')
  }
  return ({401:'登录已失效，请重新登录。',403:'当前账号无此操作权限。',404:'未找到所选记录。',
    409:'记录状态或数据已变化，请刷新后核对。',422:'输入不符合要求，请检查表单。',503:'服务暂不可用，请稍后重试。'} as Record<number,string>)[status]
    ?? `请求未完成（${status}），请稍后重试。`
}

export const optionLabel=(name:unknown,id:unknown)=>`${name ?? '未命名'}（${id}）`
export async function get<T=Row>(path:string,params:Record<string,unknown>={}):Promise<T>{
  const query=new URLSearchParams()
  Object.entries(params).forEach(([key,value])=>{if(value!==undefined&&value!==null&&value!=='')query.set(key,String(value))})
  const controller=new AbortController();const timer=setTimeout(()=>controller.abort(),15000)
  try{
    const response=await fetch(`/api${path}${query.size?'?'+query:''}`,{signal:controller.signal,credentials:'same-origin'})
    if(response.status===401)window.dispatchEvent(new Event('console:unauthorized'))
    if(!response.ok){
      const body=await response.json().catch(()=>({}))
      throw new Error(responseError(response.status,body?.detail))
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
    if(!response.ok)throw new Error(responseError(response.status,data?.detail))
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
