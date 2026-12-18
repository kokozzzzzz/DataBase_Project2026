<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { get, operate, type Row } from '../api'
import { statusLabel } from '../status'

const props = defineProps<{ module: 'reservations' | 'queues' | 'notices' }>()
const emit = defineEmits<{ changed: [] }>()

type FieldDef = {
  key: string
  label: string
  kind?: 'text' | 'select' | 'integer' | 'textarea' | 'datetime' | 'date' | 'time'
  source?: string
  choices?: { value: string; label: string }[]
  optional?: boolean
  default?: unknown
  min?: number
  max?: number
  statuses?: string[]
  showIf?: { key: string; equals?: string }
  placeholder?: string
}
type ActionDef = {
  label: string
  module: 'reservations' | 'queues' | 'notices'
  roles: string[]
  fields: FieldDef[]
  hint: string
}

const actionDefs: Record<string, ActionDef> = {
  'reservation.create': {
    label: '创建预约', module: 'reservations', roles: ['ADMIN', 'STATION'],
    hint: '同一充电枪有效预约时段不可重叠，同一用户同一时段不可重复预约；预约需在开始前 30 分钟内到站核验。',
    fields: [
      { key: 'user_id', label: '用户', source: 'users' },
      { key: 'vehicle_id', label: '车辆', source: 'vehicles' },
      { key: 'gun_id', label: '充电枪（场站/桩/枪/车位）', source: 'guns' },
      { key: 'starts_at', label: '预约开始时间（北京时间）', kind: 'datetime' },
      { key: 'ends_at', label: '预约结束时间（北京时间）', kind: 'datetime' },
      { key: 'source', label: '预约来源', kind: 'select', default: 'STAFF', choices: [
        { value: 'STAFF', label: 'STAFF 场站代建' }, { value: 'WEB', label: 'WEB 网页' }, { value: 'APP', label: 'APP' },
        { value: 'WECHAT', label: 'WECHAT' }, { value: 'MINI_PROGRAM', label: 'MINI_PROGRAM' },
      ] },
      { key: 'late_grace_minutes', label: '迟到保留时长（分钟，1–120）', kind: 'integer', default: 15, min: 1, max: 120 },
    ],
  },
  'reservation.reschedule': {
    label: '改约预约', module: 'reservations', roles: ['ADMIN', 'STATION'],
    hint: '仅 BOOKED 预约可改约；取消旧预约并在新时段生成新预约，旧预约状态历史保留。',
    fields: [
      { key: 'reservation_id', label: '待改约预约（BOOKED）', source: 'reservations', statuses: ['BOOKED'] },
      { key: 'starts_at', label: '新的预约开始时间（北京时间）', kind: 'datetime' },
      { key: 'ends_at', label: '新的预约结束时间（北京时间）', kind: 'datetime' },
      { key: 'source', label: '预约来源', kind: 'select', default: 'STAFF', choices: [
        { value: 'STAFF', label: 'STAFF' }, { value: 'WEB', label: 'WEB' }, { value: 'APP', label: 'APP' },
        { value: 'WECHAT', label: 'WECHAT' }, { value: 'MINI_PROGRAM', label: 'MINI_PROGRAM' },
      ] },
      { key: 'late_grace_minutes', label: '迟到保留时长（分钟）', kind: 'integer', default: 15, min: 1, max: 120 },
    ],
  },
  'reservation.change-gun': {
    label: '换枪预约', module: 'reservations', roles: ['ADMIN', 'STATION'],
    hint: '仅 BOOKED 预约可换枪；取消旧预约并在新充电枪上创建预约，保留改约链。',
    fields: [
      { key: 'reservation_id', label: '待换枪预约（BOOKED）', source: 'reservations', statuses: ['BOOKED'] },
      { key: 'new_gun_id', label: '新的充电枪', source: 'guns' },
      { key: 'starts_at', label: '新的预约开始时间（北京时间）', kind: 'datetime' },
      { key: 'ends_at', label: '新的预约结束时间（北京时间）', kind: 'datetime' },
      { key: 'source', label: '预约来源', kind: 'select', default: 'STAFF', choices: [
        { value: 'STAFF', label: 'STAFF' }, { value: 'WEB', label: 'WEB' }, { value: 'APP', label: 'APP' },
        { value: 'WECHAT', label: 'WECHAT' }, { value: 'MINI_PROGRAM', label: 'MINI_PROGRAM' },
      ] },
      { key: 'late_grace_minutes', label: '迟到保留时长（分钟）', kind: 'integer', default: 15, min: 1, max: 120 },
    ],
  },
  'reservation.cancel': {
    label: '取消预约', module: 'reservations', roles: ['ADMIN', 'STATION'],
    hint: 'CHECKED_IN 预约取消时会同时释放车位；若已产生进行中订单，须按异常流程处理。必须填写取消原因。',
    fields: [
      { key: 'reservation_id', label: '待取消预约', source: 'reservations', statuses: ['BOOKED', 'CHECKED_IN'] },
      { key: 'reason', label: '取消原因', kind: 'textarea' },
    ],
  },
  'reservation.check-in': {
    label: '预约到站核验', module: 'reservations', roles: ['ADMIN', 'STATION'],
    hint: '核验窗口 [开始前 30 分钟, 结束时间 + 迟到保留时长)；核验成功自动生成车位占用和开单资格。',
    fields: [
      { key: 'reservation_id', label: '待核验预约（BOOKED）', source: 'reservations', statuses: ['BOOKED'] },
      { key: 'method', label: '核验方式', kind: 'select', default: 'STAFF', choices: [
        { value: 'STAFF', label: 'STAFF 现场人工核验' }, { value: 'QR_CODE', label: 'QR_CODE 扫码' }, { value: 'AUTO', label: 'AUTO 自动核验' },
      ] },
    ],
  },
  'occupancy.release': {
    label: '释放车位占用', module: 'reservations', roles: ['ADMIN', 'STATION'],
    hint: '正常驶离 VEHICLE_LEFT 在存在进行中订单时会被拒绝；STAFF/CHECKIN_CANCELLED/OTHER 属于人工异常释放原因，会写入操作审计，请核对订单状态后再使用。',
    fields: [
      { key: 'occupancy_id', label: '当前未释放占用', source: 'occupancies' },
      { key: 'reason', label: '释放原因', kind: 'select', default: 'VEHICLE_LEFT', choices: [
        { value: 'VEHICLE_LEFT', label: 'VEHICLE_LEFT 正常驶离' }, { value: 'CHECKIN_CANCELLED', label: 'CHECKIN_CANCELLED 核验取消' },
        { value: 'STAFF', label: 'STAFF 人工释放' }, { value: 'OTHER', label: 'OTHER 其他异常' },
      ] },
    ],
  },
  'occupancy.release-stale': {
    label: '超时释放未开单占用', module: 'reservations', roles: ['ADMIN', 'STATION'],
    hint: '释放到站核验后超过保留时长仍未由 B 开单的车位占用，并取消对应资格。默认 30 分钟。',
    fields: [
      { key: 'hold_minutes', label: '核验后保留时长（分钟，1–1440）', kind: 'integer', default: 30, min: 1, max: 1440 },
    ],
  },
  'admission.expire-overdue': {
    label: '预约/排队过期批处理', module: 'reservations', roles: ['ADMIN', 'STATION'],
    hint: '批量将超过迟到保留期的预约、超过叫号保留期或等待 240 分钟的排队置为过期/未到，并释放核验后超时占用。',
    fields: [],
  },
  'queue.join': {
    label: '现场排队入队', module: 'queues', roles: ['ADMIN', 'STATION'],
    hint: '同一用户只能有一条有效排队；场站当日排队号唯一；存在有效预约或占用/订单时可能被拒绝。',
    fields: [
      { key: 'station_id', label: '场站', source: 'stations' },
      { key: 'user_id', label: '用户', source: 'users' },
      { key: 'vehicle_id', label: '车辆', source: 'vehicles' },
      { key: 'gun_id', label: '充电枪', source: 'guns' },
      { key: 'priority_class', label: '排队优先级', kind: 'select', default: 'WALK_IN', choices: [
        { value: 'WALK_IN', label: 'WALK_IN 现场排队' }, { value: 'RESERVATION_LATE', label: 'RESERVATION_LATE 预约迟到' },
      ] },
      { key: 'hold_minutes', label: '叫号保留时长（分钟，1–60）', kind: 'integer', default: 10, min: 1, max: 60 },
    ],
  },
  'queue.call-next': {
    label: '叫下一号', module: 'queues', roles: ['ADMIN', 'STATION'],
    hint: '按预留优先级与入队时间叫下一号，被叫号用户须在叫号保留时长内到站核验。',
    fields: [
      { key: 'station_id', label: '场站', source: 'stations' },
    ],
  },
  'queue.cancel': {
    label: '取消排队', module: 'queues', roles: ['ADMIN', 'STATION'],
    hint: 'WAITING/CALLED/CHECKED_IN 排队可取消；CHECKED_IN 取消会释放车位，存在进行中订单时会被拒绝。',
    fields: [
      { key: 'queue_id', label: '待取消排队', source: 'queues', statuses: ['WAITING', 'CALLED', 'CHECKED_IN'] },
      { key: 'reason', label: '取消原因', kind: 'textarea' },
    ],
  },
  'queue.check-in': {
    label: '排队到站核验', module: 'queues', roles: ['ADMIN', 'STATION'],
    hint: '仅 CALLED 且未超过叫号截止时间的排队可核验；核验成功自动生成车位占用和开单资格。',
    fields: [
      { key: 'queue_id', label: '待核验排队（CALLED）', source: 'queues', statuses: ['CALLED'] },
      { key: 'method', label: '核验方式', kind: 'select', default: 'STAFF', choices: [
        { value: 'STAFF', label: 'STAFF 现场人工核验' }, { value: 'QR_CODE', label: 'QR_CODE 扫码' }, { value: 'AUTO', label: 'AUTO 自动核验' },
      ] },
    ],
  },
  'notice.create': {
    label: '创建公告草稿', module: 'notices', roles: ['ADMIN', 'NOTICE'],
    hint: '创建 DRAFT 公告；停运定向公告必须选择 SCHEDULED 状态的共享停运计划。发布、修改、撤回会追加版本快照。',
    fields: [
      { key: 'station_id', label: '场站', source: 'stations' },
      { key: 'notice_type', label: '公告类型', kind: 'select', default: 'PUBLIC', choices: [
        { value: 'PUBLIC', label: 'PUBLIC 公开公告' }, { value: 'OUTAGE_TARGETED', label: 'OUTAGE_TARGETED 停运定向通知' },
      ] },
      { key: 'related_outage_plan_id', label: '关联停运计划（定向通知必选）', source: 'outage_plans', optional: true, showIf: { key: 'notice_type', equals: 'OUTAGE_TARGETED' } },
      { key: 'severity', label: '公告级别', kind: 'select', default: 'INFO', choices: [
        { value: 'INFO', label: 'INFO 提示' }, { value: 'WARNING', label: 'WARNING 警告' }, { value: 'EMERGENCY', label: 'EMERGENCY 紧急' },
      ] },
      { key: 'title', label: '公告标题' },
      { key: 'content', label: '公告正文', kind: 'textarea' },
      { key: 'effective_from', label: '生效时间（北京时间）', kind: 'datetime' },
      { key: 'effective_to', label: '失效时间（可选，留空长期有效）', kind: 'datetime', optional: true },
    ],
  },
  'notice.update': {
    label: '修改公告', module: 'notices', roles: ['ADMIN', 'NOTICE'],
    hint: '仅 DRAFT/PUBLISHED 公告可修改标题、正文、级别和失效时间；至少填写一项；场站、类型、关联停运计划、生效开始时间不可改。',
    fields: [
      { key: 'notice_id', label: '待修改公告（DRAFT/PUBLISHED）', source: 'notices', statuses: ['DRAFT', 'PUBLISHED'] },
      { key: 'title', label: '新标题（可选）', optional: true },
      { key: 'severity', label: '新级别（可选）', kind: 'select', optional: true, choices: [
        { value: 'INFO', label: 'INFO 提示' }, { value: 'WARNING', label: 'WARNING 警告' }, { value: 'EMERGENCY', label: 'EMERGENCY 紧急' },
      ] },
      { key: 'effective_to', label: '新失效时间（可选，北京时间）', kind: 'datetime', optional: true },
      { key: 'content', label: '新正文（可选）', kind: 'textarea', optional: true },
    ],
  },
  'notice.publish': {
    label: '发布公告', module: 'notices', roles: ['ADMIN', 'NOTICE'],
    hint: '仅 DRAFT 公告可发布；停运定向公告会按共享停运计划筛选受影响预约/排队，去重生成接收人快照与待发送通知。',
    fields: [
      { key: 'notice_id', label: '待发布公告（DRAFT）', source: 'notices', statuses: ['DRAFT'] },
    ],
  },
  'notice.withdraw': {
    label: '撤回公告', module: 'notices', roles: ['ADMIN', 'NOTICE'],
    hint: '仅 PUBLISHED 公告可撤回；未发送的 PENDING 通知会标记为 FAILED（NOTICE_WITHDRAWN），之后禁止重试。',
    fields: [
      { key: 'notice_id', label: '待撤回公告（PUBLISHED）', source: 'notices', statuses: ['PUBLISHED'] },
      { key: 'reason', label: '撤回原因', kind: 'textarea' },
    ],
  },
  'notice.publish-recovery': {
    label: '发布恢复运营通知', module: 'notices', roles: ['ADMIN', 'NOTICE'],
    hint: '仅已发布/已撤回/已过期的停运定向公告可恢复；停运计划须为 COMPLETED/CANCELLED 或已超过结束时间。同一原公告只能恢复一次，重复提交会被拒绝。',
    fields: [
      { key: 'original_notice_id', label: '原停运定向公告', source: 'notices', statuses: ['PUBLISHED', 'WITHDRAWN', 'EXPIRED'] },
      { key: 'severity', label: '恢复通知级别', kind: 'select', default: 'WARNING', choices: [
        { value: 'INFO', label: 'INFO 提示' }, { value: 'WARNING', label: 'WARNING 警告' }, { value: 'EMERGENCY', label: 'EMERGENCY 紧急' },
      ] },
      { key: 'title', label: '恢复通知标题' },
      { key: 'content', label: '恢复通知正文', kind: 'textarea' },
      { key: 'effective_from', label: '生效时间（北京时间）', kind: 'datetime' },
      { key: 'effective_to', label: '失效时间（可选）', kind: 'datetime', optional: true },
    ],
  },
  'notice.update-notification': {
    label: '更新通知发送状态', module: 'notices', roles: ['ADMIN', 'NOTICE'],
    hint: '状态机：PENDING→SENT/FAILED，FAILED→PENDING/SENT，SENT→READ；FAILED 必须填写失败原因。已撤回/已过期通知不能重发。',
    fields: [
      { key: 'notification_id', label: '通知记录', source: 'notifications' },
      { key: 'status', label: '目标状态', kind: 'select', default: 'SENT', choices: [
        { value: 'SENT', label: 'SENT 发送成功' }, { value: 'FAILED', label: 'FAILED 发送失败' },
        { value: 'READ', label: 'READ 已阅读' }, { value: 'PENDING', label: 'PENDING 待发送/重试' },
      ] },
      { key: 'provider_message_id', label: '渠道消息编号（可选）', optional: true },
      { key: 'failure_reason', label: '失败原因（FAILED 时必填）', kind: 'textarea', optional: true, showIf: { key: 'status', equals: 'FAILED' } },
    ],
  },
  'notice.expire': {
    label: '公告过期批处理', module: 'notices', roles: ['ADMIN', 'NOTICE'],
    hint: '把超过失效时间的 PUBLISHED 公告置为 EXPIRED，并将未发送的 PENDING 通知标记为 FAILED（NOTICE_EXPIRED）。',
    fields: [],
  },
}

const role = ref('')
const visible = ref(false)
const loading = ref(false)
const saving = ref(false)
const error = ref('')
const feedback = ref('')
const action = ref('')
const form = reactive<Row>({})
const options = ref<Record<string, Row[]>>({})
const key = ref(crypto.randomUUID())
let context: Record<string, unknown> = {}

const availableActions = computed(() => Object.entries(actionDefs)
  .filter(([, definition]) => definition.module === props.module && definition.roles.includes(role.value))
  .map(([name]) => name))
const currentDef = computed(() => actionDefs[action.value])
const fields = computed(() => (currentDef.value?.fields || []).filter(field => {
  if (!field.showIf) return true
  return String(form[field.showIf.key] || '') === field.showIf.equals
}))

function resetForm() {
  Object.keys(form).forEach(name => delete form[name])
  for (const field of fields.value) {
    if (Object.prototype.hasOwnProperty.call(context, field.key)) form[field.key] = context[field.key]
    else form[field.key] = field.default ?? ''
  }
  error.value = ''
  feedback.value = ''
  key.value = crypto.randomUUID()
}
function changeAction(name: string) {
  action.value = name
  resetForm()
}
function valueFor(row: Row, source?: string) {
  if (source === 'users') return row.user_id
  if (source === 'vehicles') return row.vehicle_id
  if (source === 'guns') return row.gun_id
  if (source === 'stations') return row.station_id
  if (source === 'reservations') return row.reservation_id
  if (source === 'queues') return row.queue_id
  if (source === 'occupancies') return row.occupancy_id
  if (source === 'outage_plans') return row.outage_plan_id
  if (source === 'notices') return row.notice_id
  if (source === 'notifications') return row.notification_id
  return ''
}
function labelFor(row: Row, source?: string) {
  if (source === 'users') return `#${row.user_id} ${row.real_name || '用户'} · ${statusLabel(row.user_status)}`
  if (source === 'vehicles') return `#${row.vehicle_id} ${row.model || '车型'} · 用户 #${row.user_id} · ${statusLabel(row.vehicle_status)}`
  if (source === 'guns') return `#${row.gun_id} ${row.station_name} · 桩 ${row.pile_serial_no || row.pile_id} · 枪 ${row.gun_no} (${
    row.gun_type || ''}, ${row.max_kw ?? ''}kW, ${statusLabel(row.status)}) · 车位 ${row.space_code || row.parking_space_id}`
  if (source === 'stations') return `#${row.station_id} ${row.name} · ${statusLabel(row.status)} · 营业分钟 ${row.opens_minute}-${row.closes_minute}`
  if (source === 'reservations') return `#${row.reservation_id} ${row.station_name} · 枪 ${row.gun_id} · ${row.starts_at}~${row.ends_at} · ${statusLabel(row.status)} · 用户 ${row.user_id}`
  if (source === 'queues') return `#${row.queue_id} ${row.station_name} · 票号 ${row.ticket_no} · 枪 ${row.gun_id} · ${statusLabel(row.status)} · 用户 ${row.user_id}`
  if (source === 'occupancies') return `#${row.occupancy_id} 车位 ${row.space_code} · ${row.station_name} · 枪 ${row.gun_no || row.gun_id} · 用户 ${row.user_id} · ${row.occupancy_state || '占用中'}`
  if (source === 'outage_plans') return `#${row.outage_plan_id} ${row.station_name} · ${row.gun_id ? '枪 #' + row.gun_id : '整站'} · ${row.starts_at}~${row.ends_at} · ${statusLabel(row.status)}`
  if (source === 'notices') return `#${row.notice_id} ${row.title} · ${row.notice_type} · ${statusLabel(row.status)}`
  if (source === 'notifications') return `#${row.notification_id} 公告#${row.notice_id} ${row.notice_title || ''} · 用户 ${row.user_id} · ${statusLabel(row.status)}${row.failure_reason ? ' · ' + row.failure_reason : ''}`
  return String(row[source || ''] ?? '')
}
function choicesFor(field: FieldDef) {
  let rows = options.value[field.source || ''] || []
  if (field.source === 'notices' && action.value === 'notice.publish-recovery') rows = rows.filter(row => row.notice_type === 'OUTAGE_TARGETED')
  if (field.statuses) rows = rows.filter(row => field.statuses!.includes(String(row.status || '')))
  return rows
}
async function loadOptions() {
  loading.value = true
  try {
    options.value = await get<Record<string, Row[]>>('/a/options')
  } catch (errorValue) {
    error.value = (errorValue as Error).message
  } finally {
    loading.value = false
  }
}
async function open(initial?: string, defaults: Record<string, unknown> = {}) {
  if (saving.value) return
  visible.value = true
  feedback.value = ''
  action.value = initial && availableActions.value.includes(initial) ? initial : availableActions.value[0] || ''
  context = { ...defaults }
  resetForm()
  await loadOptions()
  resetForm()
}
function normalizeValue(field: FieldDef, raw: unknown) {
  const value = typeof raw === 'string' ? raw.trim() : raw
  if (field.kind === 'datetime' && typeof value === 'string') return value.length === 16 ? `${value}:00` : value
  if (field.kind === 'integer' && typeof value === 'number' && Number.isInteger(value)) return value
  return value
}
async function submit() {
  if (saving.value || loading.value || !currentDef.value) return
  if (action.value === 'notice.create' && form.notice_type === 'OUTAGE_TARGETED' && !form.related_outage_plan_id) {
    error.value = '停运定向公告必须选择关联停运计划'
    return
  }
  if (action.value === 'notice.update') {
    const hasChange = ['title', 'content', 'severity', 'effective_to'].some(name => String(form[name] ?? '').trim() !== '')
    if (!hasChange) { error.value = '请至少填写一个要修改的字段'; return }
  }
  if (action.value === 'notice.update-notification' && form.status === 'FAILED' && !String(form.failure_reason ?? '').trim()) {
    error.value = '标记通知失败时必须填写失败原因'
    return
  }
  const body: Row = { action: action.value }
  for (const field of currentDef.value.fields) {
    const raw = form[field.key]
    const empty = raw === '' || raw === null || raw === undefined
    if (empty) {
      if (!field.optional) { error.value = `请填写${field.label}`; return }
      continue
    }
    body[field.key] = normalizeValue(field, raw)
  }
  saving.value = true
  error.value = ''
  try {
    const result = await operate<Row>('/a/commands', body, key.value)
    const extra = result.notice_id ? `公告 #${result.notice_id}` :
      result.new_reservation_id ? `新预约 #${result.new_reservation_id}` :
      result.checkin_id ? `核验 #${result.checkin_id}${result.occupancy_id ? '，占用 #' + result.occupancy_id : ''}` :
      result.queue_id ? `排队 #${result.queue_id}` : `#${result.object_id}`
    feedback.value = `${result.replayed ? '已返回此前成功结果' : currentDef.value.label + '已完成'}：${extra}`
    visible.value = false
    emit('changed')
  } catch (errorValue) {
    error.value = (errorValue as Error).message
  } finally {
    saving.value = false
  }
}

watch(form, () => { key.value = crypto.randomUUID(); error.value = '' }, { deep: true })
watch(() => props.module, () => { if (!visible.value) feedback.value = '' })
onMounted(async () => {
  try {
    const session = await get<Row>('/auth/me')
    role.value = session.user.role
  } catch {
    role.value = ''
  }
})
function canOperate() { return availableActions.value.length > 0 }
defineExpose({ open, canOperate })
</script>

<template>
  <div>
    <el-button v-if="availableActions.length" type="primary" @click="open()">{{ module === 'reservations' ? '预约操作' : module === 'queues' ? '排队操作' : '公告操作' }}</el-button>
    <el-alert v-if="feedback && !visible" :title="feedback" type="success" show-icon @close="feedback = ''" style="margin-top:12px" />
    <el-dialog v-model="visible" :title="module === 'reservations' ? '预约、核验与车位操作' : module === 'queues' ? '现场排队与到站核验操作' : '公告、定向通知与恢复通知操作'" width="min(760px, 96vw)" :close-on-click-modal="!saving" :show-close="!saving">
      <el-alert :title="currentDef?.hint" type="info" :closable="false" />
      <el-form label-position="top" :disabled="saving" @submit.prevent="submit" v-loading="loading">
        <el-form-item label="操作">
          <el-select v-model="action" @change="changeAction" :disabled="saving">
            <el-option v-for="name in availableActions" :key="name" :value="name" :label="actionDefs[name].label" />
          </el-select>
        </el-form-item>
        <el-form-item v-for="field in fields" :key="field.key" :label="field.label" :required="!field.optional">
          <el-select v-if="field.source" v-model="form[field.key]" filterable :disabled="saving" style="width:100%" no-data-text="暂无可选记录">
            <el-option v-for="row in choicesFor(field)" :key="valueFor(row, field.source)" :value="valueFor(row, field.source)" :label="labelFor(row, field.source)" />
          </el-select>
          <el-select v-else-if="field.kind === 'select'" v-model="form[field.key]" :disabled="saving">
            <el-option v-for="choice in field.choices || []" :key="choice.value" :value="choice.value" :label="choice.label" />
          </el-select>
          <el-input-number v-else-if="field.kind === 'integer'" v-model="form[field.key]" :min="field.min ?? 0" :max="field.max ?? 100000000" :precision="0" :disabled="saving" style="width:100%" />
          <el-date-picker v-else-if="field.kind === 'datetime'" v-model="form[field.key]" type="datetime" value-format="YYYY-MM-DDTHH:mm:ss" format="YYYY-MM-DD HH:mm:ss" :disabled="saving" style="width:100%" placeholder="选择北京时间" />
          <el-input v-else-if="field.kind === 'textarea'" v-model="form[field.key]" type="textarea" :rows="3" maxlength="20000" show-word-limit :disabled="saving" />
          <el-input v-else v-model="form[field.key]" maxlength="200" :disabled="saving" />
        </el-form-item>
        <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" />
      </el-form>
      <template #footer>
        <el-button :disabled="saving" @click="visible = false">取消</el-button>
        <el-button type="primary" :loading="saving" :disabled="loading || !action" @click="submit">提交{{ currentDef?.label || '操作' }}</el-button>
      </template>
    </el-dialog>
  </div>
</template>
