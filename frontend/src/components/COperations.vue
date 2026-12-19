<script setup lang="ts">
import {displayName,fieldName} from '../settlementLabels'
import {confirmAction} from '../confirmAction'
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { get, operate, time, type Row } from '../api'
import { statusLabel } from '../status'

const props = defineProps<{ module: 'operations' | 'inventory' }>()
const emit = defineEmits<{ changed: [] }>()

type FieldDef = {
  key: string
  label: string
  kind?: 'text' | 'select' | 'integer' | 'boolean' | 'textarea'
  source?: string
  choices?: { value: string; label: string }[]
  optional?: boolean
  default?: unknown
  min?: number
  max?: number
}
type ActionDef = {
  label: string
  module: 'operations' | 'inventory'
  roles: string[]
  fields: FieldDef[]
  hint: string
}

const actionDefs: Record<string, ActionDef> = {
  'work-order.dispatch': {
    label: '派发维修工单', module: 'operations', roles: ['ADMIN', 'MAINTENANCE'],
    hint: '为未关闭告警派单。工单编号留空时由服务端生成；重复派单会保留历史工单，不会覆盖旧记录。',
    fields: [
      { key: 'alarm_id', label: '未关闭告警', source: 'alarms' },
      { key: 'work_order_type', label: '工单类型', kind: 'select', default: 'REPAIR', choices: [
        { value: 'REPAIR', label: '维修' }, { value: 'INSPECTION', label: '检查' }, { value: 'PREVENTIVE', label: '预防性维护' },
      ] },
      { key: 'maintainer_id', label: '维修人编号（留空使用当前账号编号）', kind: 'text', optional: true },
      { key: 'work_order_no', label: '工单编号（留空自动生成）', optional: true },
    ],
  },
  'work-order.advance': {
    label: '办理工单流转', module: 'operations', roles: ['ADMIN', 'MAINTENANCE'],
    hint: '按待接单→已接单→已到场→维修完成推进；返修工单可从“需返修”重新到场。',
    fields: [
      { key: 'work_order_id', label: '维修工单', source: 'workOrders' },
      { key: 'step', label: '流转步骤', kind: 'select', default: 'ACCEPT', choices: [
        { value: 'ACCEPT', label: '接单' }, { value: 'ARRIVE', label: '到场' }, { value: 'REPAIR', label: '维修完成' },
      ] },
      { key: 'maintainer_id', label: '维修人编号（可选）', kind: 'text', optional: true },
      { key: 'repair_result', label: '维修结果（维修完成时必填）', kind: 'textarea', optional: true },
    ],
  },
  'work-order.verify': {
    label: '复核维修工单', module: 'operations', roles: ['ADMIN', 'MAINTENANCE'],
    hint: '复核通过后工单关闭，但告警不会立即解除；还需复核后至少 3 条健康样本且跨度不少于 10 分钟。',
    fields: [
      { key: 'work_order_id', label: '待复核工单', source: 'workOrders' },
      { key: 'passed', label: '复核结论', kind: 'boolean', default: true },
      { key: 'remark', label: '复核说明（可选）', kind: 'textarea', optional: true },
    ],
  },
  'work-order.cancel': {
    label: '取消未接单工单', module: 'operations', roles: ['ADMIN', 'MAINTENANCE'],
    hint: '仅待接单的工单可以取消，已接单/已到场工单必须按维修流程处理。',
    fields: [
      { key: 'work_order_id', label: '维修工单', source: 'workOrders' },
      { key: 'reason', label: '取消原因', kind: 'textarea' },
    ],
  },
  'work-order.plan-part': {
    label: '工单备件计划', module: 'operations', roles: ['ADMIN', 'MAINTENANCE'],
    hint: '同一工单、备件和仓库只能计划一次；领用数量不得超过计划数量。',
    fields: [
      { key: 'work_order_id', label: '维修工单', source: 'workOrders' },
      { key: 'spare_part_id', label: '备件', source: 'parts' },
      { key: 'warehouse_id', label: '仓库', source: 'warehouses' },
      { key: 'planned_qty', label: '计划数量', kind: 'integer', default: 1, min: 1, max: 1000000 },
      { key: 'remark', label: '备注（可选）', optional: true },
    ],
  },
  'work-order.install-part': {
    label: '记录备件安装', module: 'operations', roles: ['ADMIN', 'MAINTENANCE'],
    hint: '只能记录已领用且尚未安装或退回的数量；工单关闭前须满足 领用=安装+退回。',
    fields: [
      { key: 'work_order_id', label: '维修工单', source: 'workOrders' },
      { key: 'spare_part_id', label: '备件', source: 'parts' },
      { key: 'warehouse_id', label: '领用仓库', source: 'warehouses' },
      { key: 'quantity', label: '安装数量', kind: 'integer', default: 1, min: 1, max: 1000000 },
    ],
  },
  'part.create': {
    label: '登记备件档案', module: 'inventory', roles: ['ADMIN', 'WAREHOUSE'],
    hint: '备件编码全局唯一；新登记备件默认为启用状态。',
    fields: [
      { key: 'part_code', label: '备件编码' }, { key: 'part_name', label: '备件名称' }, { key: 'unit', label: '计量单位' },
      { key: 'model', label: '型号（可选）', optional: true }, { key: 'spec', label: '规格（可选）', optional: true },
    ],
  },
  'warehouse.create': {
    label: '登记仓库档案', module: 'inventory', roles: ['ADMIN', 'WAREHOUSE'],
    hint: '仓库编码全局唯一；新登记仓库默认为启用状态。',
    fields: [
      { key: 'warehouse_code', label: '仓库编码' }, { key: 'warehouse_name', label: '仓库名称' },
      { key: 'location', label: '位置（可选）', optional: true },
    ],
  },
  'inventory.receive': {
    label: '备件入库', module: 'inventory', roles: ['ADMIN', 'WAREHOUSE'],
    hint: '入库同时更新库存余额并追加不可变流水；流水编号留空时由服务端生成。',
    fields: [
      { key: 'warehouse_id', label: '仓库', source: 'warehouses' },
      { key: 'spare_part_id', label: '备件', source: 'parts' },
      { key: 'quantity', label: '入库数量', kind: 'integer', default: 1, min: 1, max: 1000000 },
      { key: 'transaction_no', label: '流水编号（留空自动生成）', optional: true },
    ],
  },
  'inventory.issue': {
    label: '工单领料', module: 'inventory', roles: ['ADMIN', 'WAREHOUSE'],
    hint: '仅已到场或需返修工单可以领料，且必须先有备件计划并有不低于领用量的可用库存。',
    fields: [
      { key: 'work_order_id', label: '维修工单', source: 'workOrders' },
      { key: 'spare_part_id', label: '备件', source: 'parts' },
      { key: 'warehouse_id', label: '发料仓库', source: 'warehouses' },
      { key: 'quantity', label: '领用数量', kind: 'integer', default: 1, min: 1, max: 1000000 },
      { key: 'transaction_no', label: '流水编号（留空自动生成）', optional: true },
    ],
  },
  'inventory.return': {
    label: '工单退料', module: 'inventory', roles: ['ADMIN', 'WAREHOUSE'],
    hint: '退库数量不能超过未安装且未退回的领用量；退库后库存余额增加并追加流水。',
    fields: [
      { key: 'work_order_id', label: '维修工单', source: 'workOrders' },
      { key: 'spare_part_id', label: '备件', source: 'parts' },
      { key: 'warehouse_id', label: '退入仓库', source: 'warehouses' },
      { key: 'quantity', label: '退库数量', kind: 'integer', default: 1, min: 1, max: 1000000 },
      { key: 'transaction_no', label: '流水编号（留空自动生成）', optional: true },
    ],
  },
  'inventory.adjust': {
    label: '盘点库存调整', module: 'inventory', roles: ['ADMIN', 'WAREHOUSE'],
    hint: '正数增加、负数减少；调整后库存不能低于锁定数量。必须填写原因，禁止直接修改历史流水。',
    fields: [
      { key: 'warehouse_id', label: '仓库', source: 'warehouses' },
      { key: 'spare_part_id', label: '备件', source: 'parts' },
      { key: 'delta', label: '调整数量（正增负减）', kind: 'integer', default: 1, min: -1000000, max: 1000000 },
      { key: 'transaction_no', label: '流水编号（留空自动生成）', optional: true },
      { key: 'reason', label: '调整原因', kind: 'textarea' },
    ],
  },
  'inventory.reverse': {
    label: '冲正库存流水', module: 'inventory', roles: ['ADMIN', 'WAREHOUSE'],
    hint: '只能对未冲正、工单仍可变更的非冲正流水执行；冲正追加反向流水，原流水保留且不可修改删除。',
    fields: [
      { key: 'transaction_id', label: '待冲正流水', source: 'transactions' },
      { key: 'transaction_no', label: '冲正流水编号（留空自动生成）', optional: true },
      { key: 'reason', label: '冲正原因', kind: 'textarea' },
    ],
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
const detailVisible = ref(false)
const detailKind = ref<'work-order' | 'inventory'>('work-order')
const detailLoading = ref(false)
const detailError = ref('')
const detailData = ref<Row>({})
const detailId = ref('')

const availableActions = computed(() => Object.entries(actionDefs)
  .filter(([, definition]) => definition.module === props.module && definition.roles.includes(role.value))
  .map(([name]) => name))
const currentDef = computed(() => actionDefs[action.value])
const fields = computed(() => currentDef.value?.fields || [])
const can = (name: string) => !!actionDefs[name]?.roles.includes(role.value)

function resetForm() {
  Object.keys(form).forEach(name => delete form[name])
  for (const field of fields.value) form[field.key] = field.default ?? ''
  error.value = ''
  feedback.value = ''
  key.value = crypto.randomUUID()
}
function changeAction(name: string) {
  action.value = name
  resetForm()
}
function valueFor(row: Row, source?: string) {
  if (source === 'alarms') return row.alarm_id
  if (source === 'workOrders') return row.work_order_id
  if (source === 'parts') return row.spare_part_id
  if (source === 'warehouses') return row.warehouse_id
  if (source === 'transactions') return row.transaction_id
  return ''
}
function labelFor(row: Row, source?: string) {
  if (source === 'alarms') return `#${row.alarm_id} ${row.alarm_code}，${displayName('station',row.station_name,row)}，${statusLabel(row.alarm_status)}`
  if (source === 'workOrders') return `#${row.work_order_id} ${row.work_order_no}，${statusLabel(row.work_order_status)}，${row.alarm_code}`
  if (source === 'parts') return `${row.part_code} ${fieldName(row,'part_name')} (${row.unit}, #${row.spare_part_id})`
  if (source === 'warehouses') return `${row.warehouse_code} ${fieldName(row,'warehouse_name')} (#${row.warehouse_id})`
  if (source === 'transactions') return `#${row.transaction_id} ${row.transaction_no}，${statusLabel(row.transaction_type)}，${row.part_code} ${row.quantity_change}，${fieldName(row,'warehouse_name')}`
  return String(row[source || ''] ?? '')
}
function choicesFor(field: FieldDef) {
  const rows = options.value[field.source || ''] || []
  if (field.source === 'transactions') return rows.filter(row => row.transaction_type !== 'REVERSAL' && !Number(row.is_reversed))
  return rows
}
async function loadOptions() {
  loading.value = true
  try {
    const data = await get<Record<string, Row[]>>('/c/options')
    options.value = { ...data, workOrders: data.workOrders ?? data.work_orders ?? [] }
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
  resetForm()
  await loadOptions()
  Object.assign(form, defaults)
  key.value = crypto.randomUUID()
}
async function submit() {
  if (saving.value || loading.value || !currentDef.value) return
  if (action.value === 'work-order.advance' && form.step === 'REPAIR' && !String(form.repair_result || '').trim()) {
    error.value = '请填写维修结果后再提交维修完成'
    return
  }
  const body: Row = { action: action.value }
  for (const field of fields.value) {
    const value = form[field.key]
    if (field.optional && (value === '' || value === null || value === undefined)) continue
    if (!field.optional && (value === '' || value === null || value === undefined)) {
      error.value = `请填写${field.label}`
      return
    }
    if(field.key.endsWith('_id')&&!/^[1-9][0-9]*$/.test(String(value).trim())){
      error.value='请核对'+field.label
      return
    }
    body[field.key] = field.key.endsWith('_id')?String(value).trim():value
  }
  saving.value = true
  error.value = ''
  try {
    const checks:Record<string,string>={
      'work-order.verify':'确认工单 '+body.work_order_id+(body.passed?' 复核通过并关闭？':' 不通过，退回返修？'),
      'work-order.cancel':'确认取消工单 '+body.work_order_id+'？',
      'inventory.reverse':'将追加冲正流水并调整实际库存，请再次核对原流水。',
      'inventory.adjust':'确认调整库存 '+body.delta+' 件？请核对仓库、备件与原因。'
    }
    const prompt=checks[action.value]
    if(prompt&&!await confirmAction(currentDef.value.label,prompt))return
    const result = await operate<Row>('/c/commands', body, key.value)
    const identifier = result.work_order_no || result.transaction_no || `#${result.object_id}`
    feedback.value = `${result.replayed ? '已返回此前成功结果' : currentDef.value.label + '已保存'}：${identifier}${result.note ? '，' + result.note : ''}`
    visible.value = false
    emit('changed')
    if (detailVisible.value) await refreshDetail()
  } catch (errorValue) {
    error.value = (errorValue as Error).message
  } finally {
    saving.value = false
  }
}
async function viewWorkOrder(id: string | number) {
  detailKind.value = 'work-order'
  detailId.value = String(id)
  detailVisible.value = true
  await refreshDetail()
}
async function viewInventory(id: string | number) {
  detailKind.value = 'inventory'
  detailId.value = String(id)
  detailVisible.value = true
  await refreshDetail()
}
async function refreshDetail() {
  if (!detailId.value) return
  detailLoading.value = true
  detailError.value = ''
  try {
    const path = detailKind.value === 'work-order' ? `/c/work-orders/${encodeURIComponent(detailId.value)}` : `/c/inventory/${encodeURIComponent(detailId.value)}`
    detailData.value = await get<Row>(path)
  } catch (errorValue) {
    detailError.value = (errorValue as Error).message
  } finally {
    detailLoading.value = false
  }
}
function nextWorkOrderAction(workOrder: Row) {
  const status = workOrder.work_order_status
  if (status === 'ASSIGNED') return { action: 'work-order.advance', defaults: { work_order_id: workOrder.work_order_id, step: 'ACCEPT' } }
  if (status === 'ACCEPTED') return { action: 'work-order.advance', defaults: { work_order_id: workOrder.work_order_id, step: 'ARRIVE' } }
  if (status === 'ARRIVED') return { action: 'work-order.advance', defaults: { work_order_id: workOrder.work_order_id, step: 'REPAIR' } }
  if (status === 'REPAIR_REQUIRED') return { action: 'work-order.advance', defaults: { work_order_id: workOrder.work_order_id, step: 'ARRIVE' } }
  if (status === 'REPAIRED') return { action: 'work-order.verify', defaults: { work_order_id: workOrder.work_order_id, passed: true } }
  return null
}
function openNextWorkOrder() {
  const workOrder = detailData.value.work_order
  const next = workOrder && nextWorkOrderAction(workOrder)
  if (!next || !actionDefs[next.action]) return
  detailVisible.value = false
  void open(next.action, next.defaults)
}
function openForWorkOrder(actionName: string) {
  const id = detailData.value.work_order?.work_order_id
  if (!id || !actionDefs[actionName]) return
  detailVisible.value = false
  void open(actionName, { work_order_id: id })
}

watch(form, () => { key.value = crypto.randomUUID(); error.value = '' }, { deep: true })
onMounted(async () => {
  try {
    const session = await get<Row>('/auth/me')
    role.value = session.user.role
  } catch {
    role.value = ''
  }
})
defineExpose({ viewWorkOrder, viewInventory, open })
</script>

<template>
  <div>
    <el-button v-if="availableActions.length" type="primary" @click="open()">{{ module === 'operations' ? '运维操作' : '库存操作' }}</el-button>
    <el-alert v-if="feedback && !visible" :title="feedback" type="success" show-icon @close="feedback = ''" style="margin-top:12px" />

    <el-dialog v-model="visible" :title="module === 'operations' ? '工单流转与备件操作' : '备件库存操作'" width="min(720px, 96vw)" :close-on-click-modal="!saving" :show-close="!saving">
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
            <el-option v-for="choice in field.choices" :key="choice.value" :value="choice.value" :label="choice.label" />
          </el-select>
          <el-select v-else-if="field.kind === 'boolean'" v-model="form[field.key]" :disabled="saving">
            <el-option label="通过" :value="true" />
            <el-option label="不通过，退回返修" :value="false" />
          </el-select>
          <el-input-number v-else-if="field.kind === 'integer'" v-model="form[field.key]" :min="field.min ?? 0" :max="field.max ?? 100000000" :precision="0" :disabled="saving" style="width:100%" />
          <el-input v-else-if="field.kind === 'textarea'" v-model="form[field.key]" type="textarea" :rows="3" maxlength="500" show-word-limit :disabled="saving" />
          <el-input v-else v-model="form[field.key]" maxlength="255" :disabled="saving" />
        </el-form-item>
        <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" />
      </el-form>
      <template #footer>
        <el-button :disabled="saving" @click="visible = false">取消</el-button>
        <el-button type="primary" :loading="saving" :disabled="loading || !action" @click="submit">提交{{ currentDef?.label || '操作' }}</el-button>
      </template>
    </el-dialog>

    <el-drawer v-model="detailVisible" :title="detailKind === 'work-order' ? `维修工单 ${detailId}` : `库存流水 ${detailId}`" size="min(100%, 920px)">
      <el-alert v-if="detailError" :title="detailError" type="error" show-icon />
      <p v-else-if="detailLoading">正在读取明细…</p>
      <template v-else-if="detailKind === 'work-order' && detailData.work_order">
        <el-descriptions :column="2" border>
          <el-descriptions-item label="工单编号">{{ detailData.work_order.work_order_no }}</el-descriptions-item>
          <el-descriptions-item label="状态">{{ statusLabel(detailData.work_order.work_order_status) }}</el-descriptions-item>
          <el-descriptions-item label="告警">{{ detailData.work_order.alarm_code }} / {{ statusLabel(detailData.work_order.alarm_status) }}</el-descriptions-item>
          <el-descriptions-item label="场站">{{ displayName('station',detailData.work_order.station_name,detailData.work_order) }}</el-descriptions-item>
          <el-descriptions-item label="桩 / 枪">{{ detailData.work_order.pile_id }} / {{ detailData.work_order.gun_id || '—' }}</el-descriptions-item>
          <el-descriptions-item label="维修人">{{ detailData.work_order.maintainer_id || '待分配' }}</el-descriptions-item>
          <el-descriptions-item label="派单时间">{{ time(detailData.work_order.dispatch_time) }}</el-descriptions-item>
          <el-descriptions-item label="复核时间">{{ time(detailData.work_order.verify_time) }}</el-descriptions-item>
          <el-descriptions-item label="维修结果" :span="2">{{ detailData.work_order.repair_result || '—' }}</el-descriptions-item>
          <el-descriptions-item label="复核说明" :span="2">{{ detailData.work_order.verify_remark || '—' }}</el-descriptions-item>
        </el-descriptions>
        <p v-if="feedback" class="table-note">{{ feedback }}</p>
        <div style="display:flex;gap:8px;flex-wrap:wrap;margin:18px 0">
          <el-button v-if="can('work-order.advance') && nextWorkOrderAction(detailData.work_order)" type="primary" @click="openNextWorkOrder">办理下一流转</el-button>
          <el-button v-if="can('work-order.plan-part') && ['ASSIGNED','ACCEPTED','ARRIVED'].includes(detailData.work_order.work_order_status)" @click="openForWorkOrder('work-order.plan-part')">计划备件</el-button>
          <el-button v-if="can('work-order.install-part') && ['ARRIVED','REPAIR_REQUIRED'].includes(detailData.work_order.work_order_status)" @click="openForWorkOrder('work-order.install-part')">记录安装</el-button>
          <el-button v-if="can('work-order.cancel') && detailData.work_order.work_order_status === 'ASSIGNED'" @click="openForWorkOrder('work-order.cancel')">取消工单</el-button>
        </div>
        <h3 class="section-title">工单备件对账</h3>
        <el-table :data="detailData.parts || []" empty-text="暂无备件计划" size="small">
          <el-table-column prop="part_code" label="备件编码" min-width="130" />
          <el-table-column prop="part_name" :formatter="(row:Row)=>fieldName(row,'part_name')" label="备件名称" min-width="130" />
          <el-table-column prop="warehouse_name" :formatter="(row:Row)=>fieldName(row,'warehouse_name')" label="仓库" min-width="120" />
          <el-table-column prop="planned_qty" label="计划" width="70" />
          <el-table-column prop="issued_qty" label="领用" width="70" />
          <el-table-column prop="installed_qty" label="安装" width="70" />
          <el-table-column prop="returned_qty" label="退回" width="70" />
          <el-table-column prop="unresolved_quantity" label="未闭合" width="80" />
          <el-table-column prop="part_usage_status" label="状态" width="110">
            <template #default="{ row }">{{ statusLabel(row.part_usage_status) }}</template>
          </el-table-column>
        </el-table>
        <h3 class="section-title">关联库存流水</h3>
        <el-table :data="detailData.transactions || []" empty-text="暂无关联流水" size="small">
          <el-table-column prop="transaction_no" label="流水编号" min-width="160" />
          <el-table-column prop="transaction_type" label="类型" width="100">
            <template #default="{ row }">{{ statusLabel(row.transaction_type) }}</template>
          </el-table-column>
          <el-table-column prop="quantity_change" label="数量变动" width="90" />
          <el-table-column prop="before_quantity" label="变动前" width="80" />
          <el-table-column prop="after_quantity" label="变动后" width="80" />
          <el-table-column prop="occurred_at" label="时间" min-width="165">
            <template #default="{ row }">{{ time(row.occurred_at) }}</template>
          </el-table-column>
          <el-table-column prop="is_reversed" label="已冲正" width="75">
            <template #default="{ row }">{{ row.is_reversed ? '是' : '否' }}</template>
          </el-table-column>
        </el-table>
      </template>
      <template v-else-if="detailKind === 'inventory' && detailData.inventory">
        <el-descriptions :column="2" border>
          <el-descriptions-item label="备件">{{ detailData.inventory.part_code }} {{ fieldName(detailData.inventory,'part_name') }}</el-descriptions-item>
          <el-descriptions-item label="仓库">{{ fieldName(detailData.inventory,'warehouse_name') }}</el-descriptions-item>
          <el-descriptions-item label="库存数量">{{ detailData.inventory.quantity }} {{ detailData.inventory.unit }}</el-descriptions-item>
          <el-descriptions-item label="可用数量">{{ detailData.inventory.available_quantity }} {{ detailData.inventory.unit }}</el-descriptions-item>
          <el-descriptions-item label="锁定数量">{{ detailData.inventory.locked_quantity }}</el-descriptions-item>
          <el-descriptions-item label="更新时间">{{ time(detailData.inventory.updated_at) }}</el-descriptions-item>
        </el-descriptions>
        <h3 class="section-title">库存流水（只能冲正，不能修改或删除）</h3>
        <el-table :data="detailData.transactions || []" empty-text="暂无流水" size="small">
          <el-table-column prop="transaction_no" label="流水编号" min-width="160" />
          <el-table-column prop="transaction_type" label="类型" width="100">
            <template #default="{ row }">{{ statusLabel(row.transaction_type) }}</template>
          </el-table-column>
          <el-table-column prop="quantity_change" label="数量变动" width="90" />
          <el-table-column prop="before_quantity" label="变动前" width="80" />
          <el-table-column prop="after_quantity" label="变动后" width="80" />
          <el-table-column prop="work_order_no" label="工单" min-width="140" />
          <el-table-column prop="occurred_at" label="时间" min-width="165">
            <template #default="{ row }">{{ time(row.occurred_at) }}</template>
          </el-table-column>
          <el-table-column prop="is_reversed" label="已冲正" width="75">
            <template #default="{ row }">{{ row.is_reversed ? '是' : '否' }}</template>
          </el-table-column>
        </el-table>
      </template>
    </el-drawer>
  </div>
</template>
