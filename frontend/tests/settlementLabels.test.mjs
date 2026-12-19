import assert from 'node:assert/strict'
import test from 'node:test'
import { displayName, fixtureSearch, settlementLabel, shortNumber } from '../src/settlementLabels.ts'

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
  assert.equal(displayName('station', 'ABD-17d175533226'), '联调充电站')
  assert.equal(displayName('station', 'B-FORMAL-v1-01'), '示范充电站 01')
  assert.equal(fixtureSearch('示范充电站 01'), 'B-FORMAL-v1-01')
  assert.equal(fixtureSearch('联调充电站'), 'ABD-')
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
