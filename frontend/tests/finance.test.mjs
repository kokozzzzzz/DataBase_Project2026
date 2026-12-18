import test from 'node:test'
import assert from 'node:assert/strict'
import {checkFinance, couponIds, selectedIds, canReview, pendingAdjustment, currency, redBalance} from '../src/finance.ts'

const sample = () => ({
  statement: {settlement_id:'17', status:'GENERATED', unresolved_difference_count:0, invoice_available_amount:'0.30'},
  details:[{settlement_detail_id:9,order_id:'4',detail_type:'ORDER'}],
  adjustments:[{request_id:1,submitted_by:33,status:'PENDING',difference_id:5}],
  earliest_signature:'2026-12-01T08:00:00', evidence:{PLATFORM:null,OPERATOR:null},
  can_confirm:false, can_issue:false,
  invoices:[{invoice_id:2,invoice_type:'NORMAL',invoice_amount:'0.30',status:'RED_FLUSHED'},
    {original_invoice_id:2,invoice_type:'RED_LETTER',invoice_amount:'-0.10',status:'ISSUED'}]
})
const check = (body,d,role='FINANCE',actor='33') => checkFinance(body,d,role,actor)

test('多选发券保留完整编号并支持中英文分隔符',()=>{
  const ids=['9007199254740993','70012','16']
  assert.deepEqual(couponIds(selectedIds(ids)),ids)
  assert.deepEqual(couponIds('9007199254740993，70012, 16\n'),ids)
})
test('待审申请阻止同一差异再次申请，仅其他管理员可审核',()=>{
  const d=sample(), row=d.adjustments[0]
  assert.ok(pendingAdjustment(d,{difference_id:'5'}))
  const cmd={action:'difference.review',request_id:'1',approve:'no'}
  assert.throws(()=>check(cmd,d,'ADMIN'),/其他管理员/)
  assert.throws(()=>check(cmd,d,'FINANCE','42'),/其他管理员/)
  check(cmd,d,'ADMIN','42')
  assert.equal(cmd.approve,false)
  row.status='REJECTED'
  assert.equal(canReview('ADMIN','42',row),false)
  assert.equal(pendingAdjustment(d,{difference_id:'5'}),false)
})
test('逐笔比对要求对应订单，电价要求分段，退款限定退款明细',()=>{
  const d=sample(), cmd={action:'settlement.compare',settlement_detail_id:'9',metric:'PRICE',external_value:'1.0001'}
  assert.throws(()=>check(cmd,d),/计费时段/)
  cmd.segment_start='2026-11-01T00:00:00'
  check(cmd,d)
  cmd.metric='PAYMENT'
  check(cmd,d)
  assert.ok(!('segment_start' in cmd))
  cmd.metric='REFUND'
  assert.throws(()=>check(cmd,d),/退款调整/)
  d.details[0].detail_type='REFUND_ADJUSTMENT'
  check(cmd,d)
  assert.throws(()=>check({...cmd,external_value:'-1'},d),/非负数/)
})
test('签署时间、未决差异与已确认单的补录限制',()=>{
  const d=sample(), cmd={action:'settlement.evidence',party:'OPERATOR',decision:'AGREE',signed_at:'2026-12-01T07:59:59'}
  assert.throws(()=>check(cmd,d),/时间/)
  cmd.signed_at=d.earliest_signature
  d.statement.unresolved_difference_count=1
  assert.throws(()=>check(cmd,d),/差异/)
  d.statement.unresolved_difference_count=0
  d.statement.status='CONFIRMED'
  check(cmd,d)
  d.evidence.OPERATOR={signed_at:cmd.signed_at}
  assert.throws(()=>check(cmd,d),/补录/)
})
test('结算确认服从服务端许可和当前单据，拒绝只读写入',()=>{
  const d=sample(), cmd={action:'settlement.confirm',settlement_id:'17'}
  assert.throws(()=>check(cmd,d),/确认条件/)
  d.can_confirm=true
  check(cmd,d)
  assert.throws(()=>check({...cmd,settlement_id:'18'},d),/重新打开/)
  assert.throws(()=>check(cmd,d,'VIEWER'),/无权/)
})
test('个人发票不传税号，企业税号校验，可开金额不允许超额',()=>{
  const d=sample(), cmd={action:'invoice.issue',invoice_amount:'0.30',buyer_type:'PERSONAL',tax_number:'123'}
  assert.throws(()=>check(cmd,d),/可开金额/)
  d.can_issue=true
  check(cmd,d)
  assert.ok(!('tax_number' in cmd))
  cmd.buyer_type='ENTERPRISE'
  assert.throws(()=>check(cmd,d),/税号/)
  cmd.tax_number='TEST12345678901234'
  check(cmd,d)
  assert.throws(()=>check({...cmd,invoice_amount:'0.31'},d),/可开金额/)
})
test('多张红字发票按分累计，仅扣除有效关联红票',()=>{
  const d=sample(), original=d.invoices[0], red=d.invoices[1]
  d.invoices.push({...red,invoice_amount:'0.09'},{...red,status:'CANCELLED'},{...red,original_invoice_id:3})
  assert.equal(currency(redBalance(d.invoices,original)),'0.11')
  const cmd={action:'invoice.red',original_invoice_id:'2',invoice_amount:'0.11'}
  check(cmd,d)
  assert.throws(()=>check({...cmd,invoice_amount:'0.12'},d),/红冲金额/)
})
