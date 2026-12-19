import assert from 'node:assert/strict'
import test from 'node:test'
import { displayText, enterpriseKey, stationAddress, displayName, fixtureSearch, settlementLabel, shortNumber } from '../src/settlementLabels.ts'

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

test('已知样例名称分场景显示，保留正常名称', () => {
  assert.equal(displayName('promotion', 'D-演示-7e84da84c'), '会员充电优惠')
  assert.equal(displayName('fleet', 'D-演示-7b6eb0d579'), '城市配送车队')
  assert.equal(displayName('station', 'ABD-17d175533226'), '滨河公园充电站')
  assert.equal(displayName('station', 'B-FORMAL-v1-01'), '望京花园充电站')
  assert.equal(fixtureSearch('望京花园充电站'), 'B-FORMAL-v1-01')
  assert.equal(fixtureSearch('滨河公园充电站'), 'ABD-')
  assert.equal(fixtureSearch('东湖充电站'), '')
  assert.equal(displayName('station', '东湖充电站'), '东湖充电站')
  assert.equal(displayName('promotion', 'D-演示-冬季活动'), 'D-演示-冬季活动')
})

test('只缩短指定格式的单号和联调发票号码', () => {
  assert.equal(shortNumber('STL-20261215-E94705F44835B83089C7FA48'), 'STL-20261215…FA48')
  assert.equal(shortNumber('ABD-17d175533226-red'), 'ABD-…3226-red')
  assert.equal(shortNumber('20261218000321'), '20261218000321')
  assert.equal(shortNumber(null), '—')
})

test('滨河公园站替换验收地址，支持按站名和地址回查，保留更新后的地址', () => {
  const name = 'ABD-c5923bea5b58'
  const address = stationAddress({name, address:'虚构验收站'})
  assert.equal(address, '北京市顺义区潮白河路26号，滨河公园西门停车场')
  for (const q of [displayName('station', name), '滨河公园', address, '潮白河路26号']) {
    assert.equal(fixtureSearch(q), 'ABD-')
  }
  assert.equal(stationAddress({name, address:'公园东门停车场'}), '公园东门停车场')
})

test('20 座场站地址唯一，列表与详情一致，名称、运营商和地址可回查', () => {
  const addresses = new Set()
  for (let i=1; i<=20; i++) {
    const key = 'B-FORMAL-v1-' + String(i).padStart(2, '0')
    const row = {name:key, station_id:7200000+i, address:'虚构课设测试地址'}
    const address = stationAddress(row)
    assert.equal(address, stationAddress({station_id:String(row.station_id),address:row.address}))
    for (const label of [address, displayName('station',key), displayName('operator',key)]) {
      assert.doesNotMatch(label,/测试|演示|联调|示范|虚构|课设|B-FORMAL/)
      assert.equal(fixtureSearch(label), key)
    }
    assert.equal(row.address,'虚构课设测试地址')
    addresses.add(address)
  }
  assert.equal(addresses.size,20)
  assert.equal(fixtureSearch('望京北路36号'),'B-FORMAL-v1-01')
  assert.equal(fixtureSearch('测试路外的商场'),'')
  assert.equal(stationAddress({name:'B-FORMAL-v1-01',address:'园区新地址'}),'园区新地址')
  assert.equal(stationAddress({name:'花园站',address:'测试路88号'}),'测试路88号')
  assert.equal(stationAddress({name:'其他',address:'虚构课设测试地址'}),'地址待补充')
  assert.equal(fixtureSearch(stationAddress({name:'测试场站一',address:'北京市海淀区测试路1号'})),'测试场站一')
})

test('企业入队、会员等级查询和设备编号仅转换已知格式', () => {
  assert.equal(enterpriseKey(displayText('测试企业01')),'测试企业01')
  assert.equal(enterpriseKey('联合测试中心'),'联合测试中心')
  assert.equal(fixtureSearch(displayText('测试等级02')),'测试等级02')
  assert.equal(fixtureSearch(displayText('DEMO-TIMEOUT-7200001')),'DEMO-TIMEOUT-7200001')
  assert.equal(displayText('设备测试已通过'),'设备测试已通过')
  assert.equal(displayText('DEMO-20261219'),'DEMO-20261219')
  assert.equal(displayText(0),'0')
})
