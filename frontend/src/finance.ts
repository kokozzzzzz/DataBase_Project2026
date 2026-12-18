type Row=Record<string,any>
export const parties:Record<string,string>={PLATFORM:'平台',OPERATOR:'运营商'}
export const metrics:Record<string,string>={ENERGY:'订单电量',PRICE:'分时电价',PAYMENT:'成功支付',REFUND:'单笔退款'}
export const units:Record<string,string>={ENERGY:'千瓦时',PRICE:'元 / 千瓦时',PAYMENT:'元',REFUND:'元'}
export const sections:Record<string,string>={comparisons:'外部比对',adjustments:'调整申请',incoming_requests:'转入申请',details:'结算明细',differences:'差异',invoices:'发票',evidence_history:'凭证历史'}
export const couponIds=(text:string)=>text.split(/[\s,，]+/).filter(Boolean)
export const selectedIds=(ids:string[])=>ids.join('，')
export function pendingAdjustment(detail:Row,row:Row){
  return detail.adjustments?.some((r:Row)=>String(r.difference_id)===String(row.difference_id)&&r.status==='PENDING')
}
export function canReview(role:string,actor:string,row:Row){
  return role==='ADMIN'&&!!actor&&row.status==='PENDING'&&!!row.submitted_by&&String(row.submitted_by)!==String(actor)
}
// 金额按分比较，红字记录无论以正值还是负值返回均按绝对值扣减。
function cents(value:unknown){
  const s=String(value)
  if(!/^-?\d{1,14}(\.\d{1,2})?$/.test(s))throw new Error('请填写有效金额，最多两位小数')
  const [whole,decimal='']=s.replace('-','').split('.')
  return BigInt(whole+decimal.padEnd(2,'0'))*(s.startsWith('-')?-1n:1n)
}
export function redBalance(invoices:Row[],normal:Row){
  let amount=cents(normal.invoice_amount)
  for(const r of invoices){
    if(String(r.original_invoice_id)===String(normal.invoice_id)&&r.invoice_type==='RED_LETTER'&&r.status==='ISSUED'){
      const red=cents(r.invoice_amount)
      amount-=red<0n?-red:red
    }
  }
  return amount
}
export const currency=(amount:bigint)=>amount<=0n?'0.00':String(amount/100n)+'.'+String(amount%100n).padStart(2,'0')
export function checkFinance(body:Row,d:Row,role:string,actor:string){
  const action=body.action
  if(!['FINANCE','ADMIN'].includes(role))throw new Error('当前岗位无权办理')
  if(body.settlement_id&&String(body.settlement_id)!==String(d.statement.settlement_id))throw new Error('请重新打开所选结算单')
  if(action==='settlement.compare'){
    const line=d.details.find((r:Row)=>String(r.settlement_detail_id)===body.settlement_detail_id)
    if(!line||!line.order_id||d.statement.status!=='GENERATED')throw new Error('请选择未确认结算单的订单明细')
    if(body.metric==='REFUND'&&line.detail_type!=='REFUND_ADJUSTMENT')throw new Error('请选择退款调整明细')
    if(!/^\d{1,9}(\.\d{1,4})?$/.test(body.external_value))throw new Error('外部数值须为非负数，最多四位小数')
    if(body.metric!=='PRICE')delete body.segment_start
    else if(!body.segment_start)throw new Error('请填写计费时段开始时间')
  }
  if(action==='settlement.evidence'){
    if(Number(d.statement.unresolved_difference_count))throw new Error('请先解决全部对账差异')
    if(d.statement.status!=='GENERATED'&&(d.evidence[body.party]||body.decision!=='AGREE'))throw new Error('已确认的账单只能补录缺少的认可凭证')
    if(body.signed_at<d.earliest_signature||body.signed_at<d.evidence[body.party]?.signed_at)throw new Error('签署时间早于可登记时间，请核对凭证')
  }
  if(action==='difference.review'){
    const row=d.adjustments.find((r:Row)=>String(r.request_id)===body.request_id)
    if(!row||!canReview(role,actor,row))throw new Error('须由其他管理员审核待批申请')
    if(!['yes','no'].includes(body.approve))throw new Error('请选择审核结论')
    body.approve=body.approve==='yes'
  }
  if(action==='settlement.confirm'&&d.can_confirm!==true)throw new Error('尚未满足双方确认条件')
  if(action==='invoice.issue'){
    if(!d.can_issue||cents(body.invoice_amount)<=0n||cents(body.invoice_amount)>cents(d.statement.invoice_available_amount))throw new Error('开票金额须为正数且不超过可开金额')
    if(body.buyer_type==='PERSONAL')delete body.tax_number
    else if(body.buyer_type!=='ENTERPRISE'||!/^[a-zA-Z0-9]{15,20}$/.test(body.tax_number||''))throw new Error('企业税号须为 15 至 20 位字母或数字')
  }
  if(action==='invoice.red'){
    const original=d.invoices.find((r:Row)=>String(r.invoice_id)===body.original_invoice_id&&r.invoice_type==='NORMAL')
    if(!original||cents(body.invoice_amount)<=0n||cents(body.invoice_amount)>redBalance(d.invoices,original))throw new Error('红冲金额须为正数，累计不能超过原票金额')
  }
}
