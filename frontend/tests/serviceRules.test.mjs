import assert from 'node:assert/strict'
import test from 'node:test'
import { validateService, outageErrors, displayMinute, bandName } from '../src/serviceRules.ts'

test('迁移不可选择原场站，改造和退役无需目标场站',()=>{
  const form={kind:'MOVE',station_id:'102',reason:'设备更新'}
  const pile={station_id:'102'}
  assert.ok(validateService('设备申请',form,undefined,pile).station_id)
  assert.deepEqual(validateService('设备申请',{...form,station_id:'103'},undefined,pile),{})
  assert.deepEqual(validateService('设备申请',{kind:'RETIRE',reason:'已停用'},undefined,pile),{})
})
test('手机号与订单编号校验保留完整整数精度',()=>{
  assert.deepEqual(Object.keys(validateService('更新手机号',{phone:'123'})),['user_id','phone'])
  assert.equal(validateService('订单申诉',{order_id:'18446744073709551615'}).order_id,undefined)
  assert.ok(validateService('订单申诉',{order_id:'18446744073709551616'}).order_id)
})
test('对公结算关联最新已确认月账',()=>{
  const f={fleet_id:'12',month:'2026-11',reason:'月度对账'}
  assert.ok(validateService('申请对公结算',f,{}).month)
  assert.deepEqual(validateService('申请对公结算',f,{reconciliation_id:'18'}),{})
})
test('全站停运不要求选枪，起止时间须有序，空白原因无效',()=>{
  const f={starts_at:'2026-12-25T11:00',ends_at:'2026-12-25T12:00',reason:'检修'}
  assert.deepEqual(outageErrors('1',f),{})
  assert.ok(outageErrors('1',{...f,ends_at:f.starts_at}).ends_at)
  assert.ok(outageErrors('1',{...f,reason:'  '}).reason)
})
test('调价明细时段保留全天截止边界并翻译枚举',()=>{
  assert.equal(displayMinute(0),'00:00')
  assert.equal(displayMinute(1430),'23:50')
  assert.equal(displayMinute(1440),'24:00')
  assert.equal(bandName('PEAK'),'峰时')
})
