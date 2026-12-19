// 与 57279ae 的 VehicleInfo、Join、Quota 对齐，编号及金额以字符串提交。
type Draft = Record<string, unknown>
const clean = (v: unknown) => String(v ?? '').trim()
export function positiveAmount(value: unknown, digits = 12): boolean {
  const text = clean(value)
  return /^\d+(\.\d{1,2})?$/.test(text) && /[1-9]/.test(text)
    && text.split('.')[0]!.replace(/^0+/, '').length <= digits
}

export function vehicleError(v: Draft): string {
  if (!/^[\u4e00-\u9fffA-Za-z0-9-]{5,12}$/.test(clean(v.plate))) return '车牌号需为 5 至 12 位汉字、字母、数字或短横线'
  if (!clean(v.model) || clean(v.model).length > 100) return '请填写车型，最多 100 字'
  if (!positiveAmount(v.battery_capacity_kwh, 6)) return '电池容量须大于 0 且小于 100 万千瓦时，最多两位小数'
  if (!positiveAmount(v.max_charging_power_kw, 6)) return '最大充电功率须大于 0 且小于 100 万千瓦，最多两位小数'
  return ''
}

export function joinError(v: Draft): string {
  if (!clean(v.enterprise_name) || clean(v.enterprise_name).length > 150) return '请填写企业全称，最多 150 字'
  const id = clean(v.fleet_id)
  if (!/^[1-9]\d{0,19}$/.test(id) || BigInt(id) > 18446744073709551615n) return '车队编号须为有效的正整数'
  return ''
}

export function quotaError(amount: string, reason: string): string {
  if (!positiveAmount(amount)) return '月额度须大于 0，整数最多 12 位，小数最多 2 位'
  if (!reason.trim() || reason.trim().length > 255) return '请填写设置原因，最多 255 字'
  return ''
}

export function reservationError(start: string, end: string, now = Date.now()): string {
  if (!start || !end) return '请选择预约起止时间'
  const from = Date.parse(start + '+08:00')
  const duration = Date.parse(end + '+08:00') - from
  if (!Number.isFinite(duration)) return '请核对预约日期和时间'
  if (from < now) return '预约开始时间已过，请按北京时间重新选择'
  if (duration < 300000 || duration > 86400000) return '预约时长须为 5 分钟至 24 小时'
  return ''
}
