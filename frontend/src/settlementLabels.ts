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

// 只替换已知测试数据的显示名称。真实名称、提交的主键和导出的原始数据保持不变。
const fixtureNames = {
  promotion: '会员充电优惠', fleet: '城市配送车队',
  station: '联调充电站', operator: '联调运营商',
}
export function displayName(kind: keyof typeof fixtureNames, value: unknown): string {
  const name = String(value ?? '')
  if (/^D-演示-[0-9a-f]{8,12}$/i.test(name) && (kind === 'promotion' || kind === 'fleet')) {
    return fixtureNames[kind]
  }
  if (kind === 'promotion' && name === 'B-FORMAL-v1') return '多场站充电优惠'
  const sample = /^B-FORMAL-v1-([0-9]{2})$/.exec(name)
  if (sample && (kind === 'station' || kind === 'operator')) {
    return (kind === 'station' ? '示范充电站 ' : '示范运营商 ') + sample[1]
  }
  if (/^ABD-[0-9a-f]{12}$/i.test(name)) {
    if (kind === 'promotion') return '场站专享充电券'
    if (kind === 'station' || kind === 'operator') return fixtureNames[kind]
  }
  return name || '—'
}

// 优先查原名，未命中时用中文展示名回查固定样例。
export function fixtureSearch(value: string): string {
  if (['联调充电站', '联调运营商'].includes(value)) return 'ABD-'
  const sample = /^示范(?:充电站|运营商)\s*(\d{0,2})$/.exec(value)
  return sample ? 'B-FORMAL-v1-' + sample[1] : ''
}

export function shortNumber(value: unknown): string {
  const code = String(value ?? '')
  if (/^STL-\d{8}-[0-9A-F]{24}$/i.test(code)) return code.slice(0, 12) + '…' + code.slice(-4)
  if (/^ABD-[0-9a-f]{12}-(i|red)$/i.test(code)) return 'ABD-…' + code.slice(12)
  return code || '—'
}
