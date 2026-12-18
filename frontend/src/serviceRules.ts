type Row = Record<string, any>
const present = (v:unknown) => String(v ?? '').trim() !== ''
const validId = (v:unknown) => /^[1-9]\d{0,19}$/.test(String(v)) && BigInt(String(v)) <= 18446744073709551615n

export function validateService(mode:string, f:Row, bill?:Row, pile?:Row) {
  const issues: Record<string,string> = {}
  const requireValue = (field:string, label:string) => {
    if (!present(f[field])) issues[field] = label
  }
  if (mode==='设备申请') {
    requireValue('kind','请选择设备申请类型')
    if (!pile) issues.pile_id='请选择所属场站和充电桩'
    if (f.kind==='MOVE') {
      requireValue('station_id','请选择迁移目标场站')
      if (pile && String(pile.station_id)===String(f.station_id)) issues.station_id='目标场站不能和原场站相同'
    }
  } else if (mode==='修改运营商') {
    requireValue('operator_id','请选择运营商')
    requireValue('name','请填写新名称')
  } else if (mode==='更新手机号') {
    if (!validId(f.user_id)) issues.user_id='请填写有效的用户编号'
    if (!/^1[3-9]\d{9}$/.test(f.phone || '')) issues.phone='请填写 11 位有效手机号'
  } else if (mode==='订单申诉') {
    requireValue('kind','请选择申诉类型')
    if (!validId(f.order_id)) issues.order_id='请选择订单或输入有效的订单编号'
  } else if (mode==='申请对公结算') {
    requireValue('fleet_id','请选择车队')
    requireValue('month','请选择账期')
    if (f.month && f.fleet_id && !bill?.reconciliation_id) issues.month='请先确认该车队本月的最新账单'
  }
  if (['设备申请','订单申诉','申请对公结算'].includes(mode)) requireValue('reason','请填写具体情况和原因')
  return issues
}

export function outageErrors(station:string, draft:Row){
  const issues:Record<string,string>={}
  if(!station) issues.station='请选择停运场站'
  if(!draft.starts_at) issues.starts_at='请填写停运开始时间'
  if(!draft.ends_at) issues.ends_at='请填写停运结束时间'
  if(draft.ends_at && draft.starts_at && Date.parse(draft.ends_at+'+08:00')<=Date.parse(draft.starts_at+'+08:00')) issues.ends_at='结束时间须晚于开始时间'
  if(!present(draft.reason)) issues.reason='请填写停运原因'
  return issues
}

export function displayMinute(n:number){
  return String(Math.floor(n/60)).padStart(2,'0')+':'+String(n%60).padStart(2,'0')
}
export const bandName=(s:string)=>({PEAK:'峰时',VALLEY:'谷时',FLAT:'平时',SHARP:'尖峰',NORMAL:'平时',LOW:'谷时',HIGH:'峰时'} as Record<string,string>)[s]||(/^[A-Z_]+$/.test(s)?'其他时段':s)
