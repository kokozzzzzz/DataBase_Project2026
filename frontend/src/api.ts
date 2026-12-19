export type Row=Record<string,any>
export interface PageResult {items:Row[];total:number;page:number;page_size:number;statuses?:string[]}

const fieldLabels: Record<string,string> = {
  phone:'手机号',real_name:'姓名',plate:'车牌',model:'车型',battery_capacity_kwh:'电池容量',max_charging_power_kw:'最大充电功率',
  valid_from:'有效期开始',valid_to:'有效期结束',discount_value:'优惠值',promotion_name:'活动名称',total_quantity:'发行量',per_user_limit:'每人限领',
  station_ids:'场站编号',newcomer_promotion_id:'新人活动编号',limit_amount:'车队额度',late_grace_minutes:'宽限分钟',hold_minutes:'保留分钟',
  code:'车位编号',name:'名称',serial_no:'桩序列号',gun_no:'枪序号',pile_id:'充电桩',parking_space_id:'车位',
  request_id:'变更申请',maintainer_id:'维修人编号',quantity:'数量',work_order_id:'工单编号',spare_part_id:'备件',warehouse_id:'仓库',
  read_at:'采样时间',cumulative_kwh:'累计电量',reviewed_readings:'复核读数',trade_ref:'支付流水号',refund_ref:'退款流水号',
  user_id:'用户编号',gun_id:'充电枪',starts_at:'开始时间',ends_at:'结束时间',effective_from:'生效时间',
  effective_to:'截止时间',title:'标题',content:'正文',reason:'原因',new_gun_id:'新充电枪',occupancy_id:'占用记录',
  related_outage_plan_id:'停运计划',confirmation_result:'确认结论',operator_signer:'凭证签署人',
  evidence_reference:'凭证来源',invoice_title:'发票抬头',target_settlement_id:'目标结算单',description:'核查依据',
  operator_id:'运营商',electricity_share_rate:'电费分成率',service_share_rate:'服务费分成率',
  platform_fee_rate:'平台服务费率',operator_discount_rate:'优惠承担率',target_status:'目标状态',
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

export function fieldErrors(error:unknown):Record<string,string>{
  return error instanceof CommandError?error.fields:{}
}
class CommandError extends Error {
  fields:Record<string,string>={}
  constructor(status:number,detail:unknown){
    super(responseError(status,detail))
    if(status===422 && detail && typeof detail==='object' && 'field' in detail && typeof detail.field==='string'){
      this.fields={[detail.field]:this.message}
    }
    if(status===422&&Array.isArray(detail))for(const issue of detail){
      const key=issue?.loc?.filter((k:unknown)=>typeof k==='string'&&k!=='body'&&!k.includes('.')).at(-1)
      if(key)this.fields[key]=responseError(status,[issue])
    }
  }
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
    if(path==='/health'){
      const body=await response.json()
      return {...body,demoSchema:response.headers.get('X-Demo-Schema')}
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
    if(!response.ok)throw new CommandError(response.status,data?.detail)
    return data
  }catch(error){
    if(error instanceof Error&&error.name==='AbortError')throw new Error('请求超时，操作可能已保存。请保持内容不变重试，系统会核对重复请求。')
    if(error instanceof TypeError)throw new Error('暂时无法连接服务，请保持内容不变后重试。')
    throw error
  }finally{clearTimeout(timer)}
}

export async function operate<T=Row>(path:string,body:unknown,key:string):Promise<T>{
  // 验证会话前固定这次命令，避免响应较慢时改动了表单里的数组。
  const payload=JSON.parse(JSON.stringify(body))
  const session=await get<{csrf_token:string}>('/auth/me')
  const result=await post<T>(path,payload,session.csrf_token,{'Idempotency-Key':key})
  if(!result||typeof result!=='object'||!('object_id' in result)||!('object_type' in result)||!('replayed' in result)){
    throw new Error('未收到完整的操作结果。请保留表单并核对记录，重试时不要更改内容。')
  }
  return result
}
