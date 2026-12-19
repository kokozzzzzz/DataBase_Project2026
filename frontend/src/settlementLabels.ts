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

// 只为固定种子记录提供展示名。查询仍使用原始键，导出和业务编号不变。
const locations = [
  ['望京花园', '朝阳区望京北路36号，花园东门停车场'],
  ['知春里', '海淀区知春路82号，北侧地面停车场'],
  ['南湖公园', '朝阳区南湖中街18号，公园南门'],
  ['西山广场', '石景山区西山路16号，广场地下二层'],
  ['运河商务区', '通州区滨河东路55号，商务中心西门'],
  ['亦庄科创园', '大兴区科创六街27号，园区北门'],
  ['清河湾', '海淀区清河西路42号，沿河停车场'],
  ['丽泽中心', '丰台区丽泽路120号，中心地下二层'],
  ['东坝新城', '朝阳区东坝南路68号，商业街北口'],
  ['回龙观体育场', '昌平区龙腾街29号，体育场西侧'],
  ['首钢园', '石景山区石景山路77号，园区南门'],
  ['梨园广场', '通州区梨园北街35号，广场东侧'],
  ['长阳半岛', '房山区长阳大街58号，滨水停车场'],
  ['天竺空港', '顺义区天竺大街91号，物流园东门'],
  ['北苑家园', '朝阳区北苑路45号，社区服务中心南侧'],
  ['上地软件园', '海淀区上地西路12号，研发楼地下二层'],
  ['丰台科技园', '丰台区海鹰路23号，园区西门'],
  ['西红门', '大兴区欣宁街39号，购物中心北侧'],
  ['奥森北园', '朝阳区林萃路66号，北园停车场'],
  ['沙河大学城', '昌平区高教园南街15号，公交场站东侧'],
].map(([place, address], i) => ({
  key: 'B-FORMAL-v1-' + String(i + 1).padStart(2, '0'),
  station: place + '充电站', operator: place + '新能源服务有限公司', address: '北京市' + address,
}))

const localSites = [
  ['测试场站一', '测试运营商甲', '学院路', '海淀区', '学院路28号，南区停车场'],
  ['测试场站二', '测试运营商乙', '朝阳北路', '朝阳区', '朝阳北路112号，西侧停车楼'],
  ['测试场站三', '测试运营商丙', '花乡', '丰台区', '花乡路50号，东门停车场'],
  ['测试场站四', '测试运营商丁', '八角', '石景山区', '八角东街15号，地下二层'],
].map(([key, company, place, district, street], i) => ({
  key, company, station: place + '充电站', operator: place + '能源服务有限公司',
  address: '北京市' + district + street, original: '北京市' + district + '测试路' + (i + 1) + '号',
}))

const riversideAddress = '北京市顺义区潮白河路26号，滨河公园西门停车场'
const fixtureNames = {
  promotion: '会员充电优惠', fleet: '城市配送车队',
  station: '滨河公园充电站', operator: '滨河能源服务有限公司',
}
export function displayName(kind: keyof typeof fixtureNames, value: unknown): string {
  const name = String(value ?? '')
  if (/^D-演示-[0-9a-f]{8,12}$/i.test(name) && (kind === 'promotion' || kind === 'fleet')) {
    return fixtureNames[kind]
  }
  if (kind === 'promotion' && name === 'B-FORMAL-v1') return '多场站充电优惠'
  if (kind === 'station' || kind === 'operator') {
    const site = locations.find(s => s.key === name)
    if (site) return site[kind]
    const local = localSites.find(s => (kind === 'station' ? s.key : s.company) === name)
    if (local) return local[kind]
  }
  if (/^ABD-[0-9a-f]{12}$/i.test(name)) {
    if (kind === 'promotion') return '场站专享充电券'
    if (kind === 'station' || kind === 'operator') return fixtureNames[kind]
  }
  if (kind === 'promotion' || kind === 'fleet') return displayText(name)
  return name || '—'
}

export function stationAddress(row: {name?: unknown; address?: unknown; station_id?: unknown}): string {
  if (row.address === '虚构验收站') return riversideAddress
  const local = localSites.find(s => s.original === row.address && s.key === row.name)
  if (local) return local.address
  if (row.address !== '虚构课设测试地址') return String(row.address || '地址待补充')
  const site = locations.find(s => s.key === row.name) ?? locations[Number(row.station_id) - 7200001]
  return site?.address ?? '地址待补充'
}

const wording = new Map([
  ['B测试车辆', '纯电动轿车'], ['B测试桩', '直流快充桩'], ['虚构演示活动', '会员充电立减'],
  ['虚构已完成停运', '场站停运维护'], ['虚构次月部分退款', '跨月部分退款'],
  ['虚构变更驳回样例', '设备变更申请未通过'], ['测试用户初始会员等级', '首次定级'],
  ['课程设计测试额度', '车队用电额度'], ['课程设计虚构确认记录', '对账金额确认'],
  ['课程设计测试：运营商退款对账值比平台流水多0.50元', '运营商退款对账值比平台流水多0.50元'],
  ['演示车队申请下一年度专属价格', '申请下一年度车队专属价格'],
  ['演示车队十一月对公申请', '车队十一月对公结算申请'],
  ['演示凭证签署人', '财务经办人'], ['演示次月补退', '次月补退'],
  ['演示退款差异转入一月，待另一管理员审核', '退款差异转入一月，待另一管理员审核'],
  ['模拟超时告警', '设备心跳超时'], ['样例复核通过', '复核通过'],
  ['本公告用于演示发布/撤回流程。', '场站服务时间如有调整，将在此另行通知。'],
  ['PORTAL_DEMO', '车主端支付'], ['测试撤回', '公告撤回'],
  ['C模块测试计划，未领用', '计划备件尚未领用'],
])
const numbered = new Map([
  ['测试等级', '会员等级 '], ['测试车型', '纯电车型 '], ['测试优惠活动', '充电优惠专场 '],
  ['测试车队', '城市配送车队 '], ['测试企业', '远航物流分公司 '],
  ['C模块测试仓库', '运维仓库 '], ['C模块测试备件', '充电设备备件 '],
  ['测试计划检修-', '计划检修 '], ['测试区域-', '仓储区 '],
  ['C模块样例告警 ', '设备告警 '], ['测试平台确认员-', '平台经办人 '], ['测试运营商确认员-', '运营商经办人 '],
])
export function displayText(value: unknown): string {
  const name = String(value ?? '')
  if (/^DEMO-TIMEOUT-\d+$/.test(name)) return name.slice(5)
  if (/^DEMO-(?:CMP-\d+|JAN-\d+|\d+-(?:OPERATOR|PLATFORM))$/.test(name)) return name.slice(5)
  if (/^DEMO-[0-9a-f]{32}$/i.test(name)) return '尾号 ' + name.slice(-8)
  const exact = wording.get(name)
  if (exact) return exact
  const parts = /^(.+?)(\d{1,2})$/.exec(name)
  const prefix = parts && numbered.get(parts[1])
  if (parts && prefix && Number(parts[2]) >= 1 && Number(parts[2]) <= 20) return prefix + parts[2]
  const invoice = /^测试运营商(72000\d\d)$/.exec(name)
  if (invoice) return locations[Number(invoice[1]) - 7200001]?.operator ?? name
  return name || '—'
}

export function displayCell(_row: unknown, _column: unknown, value: unknown): string {
  return displayText(value)
}

// 入队申请按企业全称校验。只有本地种子企业需要从展示名还原。
export function enterpriseKey(name: string): string {
  return name.replace(/^远航物流分公司 (0[1-9]|1\d|20)$/, '测试企业$1')
}

export function fixtureSearch(value: string): string {
  const q = value.trim()
  if (!q) return ''
  if (/^TIMEOUT-\d+$/.test(q)) return 'DEMO-' + q
  const local = localSites.find(s => s.station === q || s.address === q || s.operator === q)
  if (local) return local.operator === q ? local.company : local.key
  if ([fixtureNames.station, fixtureNames.operator].includes(q)) return 'ABD-'
  const matches = locations.filter(s => [s.station, s.operator, s.address].some(label => label.includes(q)))
  if (!matches.length && (riversideAddress.includes(q) || fixtureNames.station.includes(q))) return 'ABD-'
  if (matches.length === 1) return matches[0].key
  if (matches.length === locations.length) return 'B-FORMAL-v1-'
  for (const [raw, label] of numbered) {
    if (q.startsWith(label.trim()) && /^\d{0,2}$/.test(q.slice(label.trim().length).trim())) {
      return raw + q.slice(label.trim().length).trim()
    }
  }
  return ''
}

export function shortNumber(value: unknown): string {
  const code = String(value ?? '')
  if (/^STL-\d{8}-[0-9A-F]{24}$/i.test(code)) return code.slice(0, 12) + '…' + code.slice(-4)
  if (/^ABD-[0-9a-f]{12}-(i|red)$/i.test(code)) return 'ABD-…' + code.slice(12)
  return code || '—'
}
