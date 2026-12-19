import {ref} from 'vue'
import fixtures from './stationFixtures.json' with {type:'json'}

// 同一编码在不同业务中含义不同，例如 NORMAL 既可表示正常状态，也可表示普通发票。
const labels = {
  detail: { ORDER: '订单结算', REFUND_ADJUSTMENT: '退款调整', OTHER_ADJUSTMENT: '其他调整' },
  difference: { PENDING: '待处理', CONFIRMED: '已确认', REJECTED: '已拒绝', RESOLVED: '已解决' },
  decision: { AGREE: '同意', REJECT: '拒绝' },
  invoice: { NORMAL: '普通发票', RED_LETTER: '红字发票' },
  invoiceStatus: { PENDING: '待开票', ISSUED: '已开票', RED_FLUSHED: '已红冲', CANCELLED: '已取消' },
}

export function settlementLabel(kind: keyof typeof labels, value: unknown): string {
  if (value == null || value === '') return kind === 'decision' ? '待确认' : '—'
  const dict: Record<string, string> = labels[kind]
  return Object.hasOwn(dict, String(value)) ? dict[String(value)] : String(value)
}

// 只在已识别的演示库中启用，并核对记录标识。正文和业务凭证不经过这里。
type RecordFields = Record<string, unknown>
const enabled = ref(false)

export function setDemoSchema(schema: unknown) {
  enabled.value = schema === 'charging_platform_test' || schema === 'charging_platform_d_verify_20261219_88'
}

function riverside(row: RecordFields) {
  const name = row.name ?? row.station_name
  return row.address === '虚构验收站' && /^ABD-[0-9a-fA-F]{12}$/.test(String(name))
    && row.operator_name === name
}

function stationFixture(row: RecordFields) {
  return fixtures.sites.find(site => site.id === Number(row.station_id) && site.key === (row.station_name ?? row.name ?? row.station))
}

type NameKind = 'station' | 'operator' | 'fleet' | 'promotion'
export function displayName(kind: NameKind, value: unknown, row: RecordFields = {}): string {
  const name = String(value ?? '')
  if (!enabled.value) return name || '—'
  if (kind === 'station') {
    if (riverside(row) && (row.name ?? row.station_name) === name) return fixtures.riverside.station
    const site = stationFixture(row)
    if (site?.key === name) return site.station
  }
  if (kind === 'operator') {
    if (riverside(row) && row.operator_name === name) return fixtures.riverside.operator
    const site = fixtures.sites.find(s => s.operatorId === Number(row.operator_id) && s.company === name)
    if (site) return site.operator
  }
  if (kind === 'fleet' || kind === 'promotion') {
    const index = Number(row[kind + '_id']) - (kind === 'fleet' ? 60000 : 40000)
    if (Number.isInteger(index) && index >= 1 && index <= 20) {
      const suffix = String(index).padStart(2, '0')
      if (kind === 'fleet' && name === '测试车队' + suffix) return '城市配送车队 ' + suffix
      if (kind === 'promotion' && name === '测试优惠活动' + suffix) return '充电优惠专场 ' + suffix
    }
  }
  return name || '—'
}

export function stationAddress(row: RecordFields): string {
  if (enabled.value) {
    if (riverside(row)) return fixtures.riverside.address
    const site = stationFixture(row)
    if (site && site.original === row.address) return site.address
  }
  return String(row.address || '地址待补充')
}

export function fieldName(row: RecordFields, field: string): string {
  const value = String(row[field] ?? '')
  if (!enabled.value) return value || '—'
  const id = Number(row.vehicle_id)
  if (field === 'model' && value === 'B测试车辆' && id >= 7200001 && id <= 7200020) return '纯电动轿车'
  const label = /^(.+?)(0[1-9]|1\d|20)$/.exec(value)
  if (label) {
    const [, prefix, n] = label
    if (field === 'model' && prefix === '测试车型' && id === 20000 + Number(n)) return '纯电车型 ' + n
    if (field === 'level_name' && prefix === '测试等级' && Number(row.level_id) === Number(n)) return '会员等级 ' + n
    if (field === 'part_name' && prefix === 'C模块测试备件' && row.part_code === 'C-SEED-PART-00' + n) return '充电设备备件 ' + n
    if (field === 'warehouse_name' && prefix === 'C模块测试仓库' && row.warehouse_code === 'C-SEED-WH-00' + n) return '运维仓库 ' + n
  }
  return value || '—'
}

// 仅用于订单等其他列表的单个场站名回查。找站和设施查询统一由服务端在分页前匹配。
export function fixtureSearch(value: string): string {
  const q = value.trim()
  if (!enabled.value || !q) return ''
  const matches = fixtures.sites.filter(s => s.station.includes(q) || s.operator.includes(q))
  if (matches.length !== 1) return ''
  return matches[0].operator === q ? matches[0].company : matches[0].key
}

export function shortNumber(value: unknown): string {
  const code = String(value ?? '')
  if (/^STL-\d{8}-[0-9A-F]{24}$/i.test(code)) return code.slice(0, 12) + '…' + code.slice(-4)
  if (/^ABD-[0-9a-f]{12}-(i|red)$/i.test(code)) return 'ABD-…' + code.slice(12)
  return code || '—'
}
