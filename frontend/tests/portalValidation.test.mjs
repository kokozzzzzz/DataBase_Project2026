import test from 'node:test'
import assert from 'node:assert/strict'
import {joinError,vehicleError,quotaError,reservationError,positiveAmount} from '../src/portalValidation.ts'

test('车牌、车型、容量、充电功率按接口字段分别校验',()=>{
  const good={plate:'浙A12345',model:'纯电轿车',battery_capacity_kwh:'65.50',max_charging_power_kw:'120'}
  assert.equal(vehicleError(good),'')
  assert.match(vehicleError({...good,plate:'浙!!'}),/车牌/)
  assert.match(vehicleError({...good,model:' '}),/车型/)
  assert.match(vehicleError({...good,battery_capacity_kwh:'0'}),/容量/)
  assert.match(vehicleError({...good,max_charging_power_kw:'1000000'}),/功率/)
})
test('企业申请检查企业全称和无符号大整数边界',()=>{
  assert.match(joinError({fleet_id:'1'}),/全称/)
  for(const id of ['0','-1','1e3','18446744073709551616'])assert.match(joinError({enterprise_name:'配送',fleet_id:id}),/编号/)
  assert.equal(joinError({enterprise_name:'配送',fleet_id:'18446744073709551615'}),'')
})
test('车队额度、收付款金额拒绝零值、指数和精度越界',()=>{
  for(const bad of ['0','0.00','-2','1.001','1e3','1000000000000',''])assert.equal(positiveAmount(bad),false)
  assert.equal(quotaError('999999999999.99','用车'),'')
  assert.match(quotaError('10',' '),/原因/)
})
test('预约按北京时间，含 5 分钟和 24 小时两个端点',()=>{
  const start='2026-12-18T12:00', now=Date.parse('2026-12-18T03:59:59Z')
  assert.equal(reservationError(start,'2026-12-18T12:05',now),'')
  assert.equal(reservationError(start,'2026-12-19T12:00',now),'')
  assert.match(reservationError(start,'2026-12-18T12:04:59',now),/时长/)
  assert.match(reservationError(start,'2026-12-19T12:00:01',now),/时长/)
  assert.match(reservationError(start,'2026-12-18T14:00',now+2000),/已过/)
})
