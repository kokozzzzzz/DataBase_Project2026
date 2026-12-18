import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {groups,buildDraft,checkDraft,options} from '../src/previewCatalog.ts'

const plans = Object.values(groups).flatMap(g=>g.plans)
const get = action=>plans.find(p=>p.action===action)
test('预览模式不访问网络、会话或浏览器存储',()=>{
  for(const path of ['previewCatalog.ts','components/PlannedForms.vue']){
    const source=readFileSync(new URL('../src/'+path,import.meta.url),'utf8')
    assert.doesNotMatch(source,/\b(fetch|operate|post|get|localStorage|sessionStorage|console)\b/)
  }
  assert.equal(new Set(plans.map(p=>p.action)).size,plans.length)
  assert.deepEqual(Object.values(groups).map(group=>group.plans.length),[8,4,7,2,1,5,2,3])
  assert.equal(groups.review.role,'ADMIN')
  for(const p of plans)assert.ok(Object.keys(checkDraft(p,{})).length,p.action)
})
test('场站和用户联动，禁止选择离线枪和其他用户名下车辆',()=>{
  const p=get('reservation.create')
  const d={station_id:'101',user_id:'301',vehicle_id:'401',gun_id:'501',starts_at:'2026-12-18T12:00',ends_at:'2026-12-18T12:30'}
  assert.deepEqual(checkDraft(p,d),{})
  assert.equal(buildDraft(p,d).starts_at,'2026-12-18T12:00:00')
  assert.ok(!('station_id' in buildDraft(p,d)))
  assert.equal(buildDraft(get('queue.join'),d).station_id,'101')
  for(const bad of [{station_id:'102'},{vehicle_id:'402'},{gun_id:'502'},{ends_at:d.starts_at}]){
    assert.ok(Object.keys(checkDraft(p,{...d,...bad})).length)
  }
  const f=p.fields.find(x=>x.key==='gun_id')
  assert.equal(options(f,d).find(o=>o.value==='502').disabled,true)
})
test('批量处理二次确认，回执失败需原因，定向通知需对应停运计划',()=>{
  for(const p of plans.filter(p=>p.batch)){
    assert.ok(checkDraft(p,{}).batch)
    assert.deepEqual(buildDraft(p,{acknowledged:true}),{action:p.action})
  }
  assert.ok(checkDraft(get('notification.status'),{status:'FAILED'}).failure_reason)
  assert.ok(checkDraft(get('notice.create'),{station_id:'102',notice_type:'OUTAGE_TARGETED',related_outage_plan_id:'901'}).related_outage_plan_id)
})
test('车辆嵌套、编号精度、车牌与税号隔离',()=>{
  const uid='18446744073709551615'
  const v=buildDraft(get('vehicle.bind'),{user_id:uid,fast_charge_supported:'no',battery_capacity_kwh:'55.50',phone:'omitted'})
  assert.deepEqual(v,{action:'vehicle.bind',user_id:uid,vehicle:{fast_charge_supported:false,battery_capacity_kwh:'55.50'}})
  assert.ok(checkDraft(get('vehicle.bind'),{user_id:'18446744073709551616'}).user_id)
  for(const name of ['invoice.issue','invoice.red']){
    const p=get(name)
    assert.ok(checkDraft(p,{buyer_type:'ENTERPRISE'}).tax_number)
    assert.equal(buildDraft(p,{buyer_type:'PERSONAL',tax_number:'omitted'}).tax_number,undefined)
  }
})
test('活动数量、有效期及凭证字段按交接包约束',()=>{
  const errors=checkDraft(get('promotion.create'),{total_quantity:'2',per_user_limit:'3',valid_to:'2026-12-10',valid_from:'2026-12-11'})
  assert.ok(errors.per_user_limit&&errors.valid_to)
  assert.equal(buildDraft(get('promotion.review'),{approve:'no'}).approve,false)
  assert.deepEqual(buildDraft(get('settlement.evidence'),{party:'OPERATOR',username:'omitted'}),{action:'settlement.evidence',party:'OPERATOR'})
})

test('新接口的 19 个预约公告命令和 9 个会员表单互不混用',()=>{
  const actions=keys=>keys.flatMap(k=>groups[k].plans).map(p=>p.action)
  assert.equal(actions(['reservations','queues','notices']).length,19)
  assert.equal(actions(['members','identity','campaigns','review']).filter(a=>a!=='fleet.orders').length,9)
  const release=buildDraft(get('parking.release'),{occupancy_id:'55',station_id:'7',reason:'STAFF'})
  assert.deepEqual(release,{action:'parking.release',occupancy_id:'55',reason:'STAFF'})
  const gun=buildDraft(get('reservation.change-gun'),{station_id:'3',reservation_id:'33',new_gun_id:'55',late_grace_minutes:'15'})
  assert.deepEqual(gun,{action:'reservation.change-gun',reservation_id:'33',new_gun_id:'55',late_grace_minutes:15})
})
test('实时选项覆盖样例，预约时长、宽限与保留时间有边界',()=>{
 const live={user_id:[{value:'81'}],vehicle_id:[{value:'82'}],gun_id:[{value:'83'}],station_id:[{value:'84'}]}
 const d={user_id:'81',vehicle_id:'82',gun_id:'83',station_id:'84',starts_at:'2026-12-19T23:59',ends_at:'2026-12-20T00:04',late_grace_minutes:'120'}
 const errors=values=>checkDraft(get('reservation.create'),{...d,...values},live)
 assert.deepEqual(errors({}),{})
 assert.ok(errors({ends_at:'2026-12-20T00:03'}).ends_at)
 assert.ok(errors({late_grace_minutes:'121'}).late_grace_minutes)
 assert.ok(errors({gun_id:'501'}).gun_id)
 assert.ok(checkDraft(get('queue.join'),{...d,hold_minutes:'61'},live).hold_minutes)
})
test('注册、活动、额度按类型提交，未填写的敏感信息不出现在请求中',()=>{
 const body=buildDraft(get('customer.register'),{phone:' 13900000000 ',real_name:' ',registration_channel:'WEB',plate:'沪A00001',fast_charge_supported:'yes',user_id:'1'})
 assert.deepEqual(body,{action:'customer.register',phone:'13900000000',registration_channel:'WEB',vehicle:{plate:'沪A00001',fast_charge_supported:true}})
 const campaign=get('promotion.create')
 assert.deepEqual(buildDraft(campaign,{total_quantity:'12',minimum_spend:'0.00'}),{action:'promotion.create',station_ids:[],total_quantity:12,minimum_spend:'0.00'})
 assert.ok(checkDraft(campaign,{station_ids:['2','2']},{}).station_ids)
 assert.ok(checkDraft(campaign,{total_quantity:'4294967296'}).total_quantity)
 assert.ok(checkDraft(get('fleet.limit'),{effective_from:'2027-01-02'}).effective_from)
 assert.equal(buildDraft(get('customer.verify'),{approve:'yes'}).approve,true)
})

test('编辑被驳回活动时接受数据库返回的四位小数优惠值',()=>{
 const p=get('promotion.update')
 assert.equal(checkDraft(p,{discount_type:'FIXED',discount_value:'5.0000'}).discount_value,undefined)
 assert.ok(checkDraft(p,{discount_type:'PERCENTAGE',discount_value:'1.0001'}).discount_value)
 assert.ok(checkDraft(p,{discount_type:'FIXED',discount_value:'5.00000'}).discount_value)
})
