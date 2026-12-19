import assert from 'node:assert/strict'
import test from 'node:test'
import { fieldName, setDemoSchema, stationAddress, displayName, fixtureSearch, settlementLabel, shortNumber } from '../src/settlementLabels.ts'

test('结算与差异按所在业务翻译', () => {
  assert.equal(settlementLabel('detail', 'ORDER'), '订单结算')
  assert.equal(settlementLabel('detail', 'REFUND_ADJUSTMENT'), '退款调整')
  assert.equal(settlementLabel('detail', 'OTHER_ADJUSTMENT'), '其他调整')
  assert.equal(settlementLabel('difference', 'RESOLVED'), '已解决')
  assert.equal(settlementLabel('decision', 'AGREE'), '同意')
  assert.equal(settlementLabel('decision', null), '待确认')
  assert.equal(settlementLabel('invoice', 'NORMAL'), '普通发票')
  assert.equal(settlementLabel('invoice', 'RED_LETTER'), '红字发票')
  assert.equal(settlementLabel('invoiceStatus', 'RED_FLUSHED'), '已红冲')
  assert.equal(settlementLabel('detail', 'NEW_KIND'), 'NEW_KIND')
})

test('只缩短指定格式的单号和联调发票号码', () => {
  assert.equal(shortNumber('STL-20261215-E94705F44835B83089C7FA48'), 'STL-20261215…FA48')
  assert.equal(shortNumber('ABD-17d175533226-red'), 'ABD-…3226-red')
  assert.equal(shortNumber('20261218000321'), '20261218000321')
  assert.equal(shortNumber(null), '—')
})

test('正式库或无明确样例标识时保持原名与原地址', () => {
  const row = {station_id:7200001, name:'B-FORMAL-v1-01', address:'虚构课设测试地址'}
  for (const db of [undefined, 'charging_platform', 'unrelated_test']) {
    setDemoSchema(db)
    assert.equal(displayName('station',row.name,row),row.name)
    assert.equal(stationAddress(row),row.address)
    assert.equal(fixtureSearch('望京花园充电站'),'')
  }
  setDemoSchema('charging_platform_test')
  for (const id of [undefined, 99]) {
    const other={...row,station_id:id}
    assert.equal(displayName('station',other.name,other),other.name)
    assert.equal(stationAddress(other),row.address)
  }
  assert.equal(displayName('promotion','D-演示-7e84da84c'),'D-演示-7e84da84c')
  assert.equal(displayName('fleet','测试车队01',{fleet_id:777}),'测试车队01')
  assert.equal(displayName('fleet','测试车队01',{fleet_id:'60001'}),'城市配送车队 01')
  assert.equal(displayName('promotion','测试优惠活动01',{promotion_id:40001}),'充电优惠专场 01')
  assert.equal(fieldName({vehicle_id:999,model:'测试车型01'},'model'),'测试车型01')
  assert.equal(fieldName({vehicle_id:'20001',model:'测试车型01'},'model'),'纯电车型 01')
})

test('验收站同时核对原名称、地址和运营商', () => {
  setDemoSchema('charging_platform_test')
  const name='ABD-c5923bea5b58'
  const row={name,operator_name:name,address:'虚构验收站'}
  assert.equal(stationAddress(row),'北京市顺义区潮白河路26号，滨河公园西门停车场')
  assert.equal(displayName('station', name, row),'滨河公园充电站')
  assert.equal(displayName('station', name, {...row,operator_name:'另一家企业'}),name)
  assert.equal(stationAddress({...row,address:'公园东门停车场'}),'公园东门停车场')
})

test('20 座固定场站的地址唯一，新增地址和同名普通记录不受影响', () => {
  setDemoSchema('charging_platform_d_verify_20261219_88')
  const addresses = new Set()
  for (let i=1; i<=20; i++) {
    const key = 'B-FORMAL-v1-' + String(i).padStart(2,'0')
    const row = {name:key, station_id:7200000+i, operator_id:7200000+i, address:'虚构课设测试地址'}
    const address = stationAddress(row)
    assert.match(address,/^北京市/)
    assert.equal(fixtureSearch(displayName('station', key, row)), key)
    assert.equal(fixtureSearch(displayName('operator', key, row)), key)
    assert.equal(stationAddress({...row,address:'园区新地址'}),'园区新地址')
    addresses.add(address)
  }
  assert.equal(addresses.size,20)
  const local = {station_id:9101,name:'测试场站一',address:'北京市海淀区测试路1号'}
  assert.match(stationAddress(local),/学院路28号/)
  assert.equal(displayName('station',local.name,local),'学院路充电站')
})

test('正文、审批依据及编号不按内容替换', () => {
  setDemoSchema('charging_platform_test')
  for (const [key,value] of Object.entries({
    content:'本公告用于演示发布/撤回流程。', description:'演示退款差异转入一月，待另一管理员审核',
    reason:'虚构次月部分退款', evidence_reference:'DEMO-123-OPERATOR', signer:'演示凭证签署人',
    invoice_title:'测试运营商7200001', enterprise_name:'远航物流分公司 01', alarm_code:'DEMO-TIMEOUT-123'
  })) assert.equal(fieldName({[key]:value},key),value)
})
