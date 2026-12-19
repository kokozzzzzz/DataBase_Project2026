export interface TimeBand { starts_minute: number | null; ends_minute: number | null }
export interface BandProblem { message: string; rows: number[] }
const clock = (minute: number) => `${String(Math.floor(minute / 60)).padStart(2, '0')}:${String(minute % 60).padStart(2, '0')}`
export function validateTimeBands(bands: TimeBand[]): BandProblem | null {
  if (!bands.length) return { message: '请添加至少一个费率时段，并覆盖00:00—24:00。', rows: [] }
  for (const [index, band] of bands.entries()) {
    const start = band.starts_minute, end = band.ends_minute
    if (start === null || end === null || !Number.isInteger(start) || !Number.isInteger(end) || start < 0 || end > 1440 || start >= end)
      return { message: `第${index + 1}行时段无效：请填写0—1440之间的整数分钟，且开始必须早于结束。`, rows: [index] }
  }
  const sorted = bands.map((band, index) => ({ start: band.starts_minute!, end: band.ends_minute!, index })).sort((a, b) => a.start - b.start)
  let position = 0
  for (const band of sorted) {
    if (band.start > position) return { message: `费率未覆盖全天：${clock(position)}—${clock(band.start)}缺少计价规则。请补齐该时段或调整相邻时段的起止分钟。`, rows: [band.index] }
    if (band.start < position) return { message: `第${band.index + 1}行与前一时段重叠：${clock(band.start)}—${clock(Math.min(position, band.end))}重复计价。请调整起止分钟。`, rows: [band.index] }
    position = band.end
  }
  if (position < 1440) return { message: `费率未覆盖全天：${clock(position)}—24:00 尚未设置费率，请把结束分钟改为 1440 或补充时段。`, rows: [sorted[sorted.length - 1]!.index] }
  return null
}

export function validateBandPrices(bands: {energy_price:string; service_price:string}[]) {
  for (const [index, band] of bands.entries()) {
    for (const field of ['energy_price','service_price'] as const) {
      const label = field === 'energy_price' ? '电价' : '服务价'
      const value = band[field].trim()
      if (!/^(?:0*\d{1,5}(?:\.\d{0,4})?|\.\d{1,4})$/.test(value)) {
        const reason = value ? '应在 0 至 99999.9999 之间，最多 4 位小数' : '不能为空'
        return {index, field, message: `第 ${index+1} 行的${label}${reason}。`}
      }
    }
  }
  return null
}
