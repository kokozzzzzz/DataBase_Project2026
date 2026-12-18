<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { get, money, operate, optionLabel, time, type Row } from '../api'
import { statusLabel } from '../status'
import { displayName, settlementLabel, shortNumber } from '../settlementLabels'

const props = defineProps<{ module: 'members' | 'settlements' }>()
const emit = defineEmits<{ changed: [] }>()
type Field = { key: string; label: string; type?: string; options?: Record<string, string>; optional?: boolean }
type Form = { label: string; fields: Field[]; hint?: string }
type Detail = { statement: Row; details: Row[]; differences: Row[]; invoices: Row[]; truncated: string[] }

const settlement = { key: 'settlement_id', label: '结算单编号' }
const difference = { key: 'difference_id', label: '差异编号' }
const decision = { key: 'confirmation_result', label: '确认结论', options: { AGREE: '同意', REJECT: '拒绝' } }
const note = { key: 'confirmation_note', label: '确认意见（拒绝时必填）', optional: true }
const invoiceNumber = { key: 'invoice_number', label: '发票号码' }
const invoiceAmount = { key: 'invoice_amount', label: '本次金额（元，填正数）' }
const forms: Record<string, Form> = {
  'coupon.issue': { label: '批量发券', hint: '向指定用户各发一张券。活动有效性、总量与限领由服务端核对。', fields: [
    { key: 'promotion_id', label: '活动编号' }, { key: 'user_ids', label: '用户编号（逗号或换行分隔，最多 100 个）', type: 'textarea' },
  ] },
  'settlement.generate': { label: '生成结算单', hint: '账期包含起始日、截止日不计入。比例以 0 到 1 的小数填写，最多六位。', fields: [
    { key: 'operator_id', label: '运营商编号' }, { key: 'station_id', label: '场站编号' },
    { key: 'period_start', label: '账期开始', type: 'date' }, { key: 'period_end', label: '账期截止', type: 'date' },
    { key: 'electricity_share_rate', label: '电费分成率' }, { key: 'service_share_rate', label: '服务费分成率' },
    { key: 'platform_fee_rate', label: '平台服务费率' }, { key: 'operator_discount_rate', label: '运营商优惠承担率' },
  ] },
  'difference.record': { label: '登记对账差异', hint: '订单必须属于所选结算单。预期值、实际值与单位需要同时填写或留空。', fields: [
    settlement, { key: 'order_id', label: '订单编号' }, { key: 'difference_type', label: '差异类型', options: {
      ENERGY: '电量', PRICE: '价格', PAYMENT: '支付', REFUND: '退款', OTHER: '其他',
    } }, { key: 'expected_value', label: '系统预期值', optional: true }, { key: 'actual_value', label: '凭证实际值', optional: true },
    { key: 'difference_unit', label: '单位', options: { CNY: '元', kWh: '千瓦时', CNY_per_kWh: '元 / 千瓦时' }, optional: true },
    { key: 'description', label: '差异原因与核查依据', type: 'textarea' },
  ] },
  'difference.confirm': { label: '平台确认差异', fields: [difference, decision, note] },
  'difference.record-operator': { label: '登记运营商确认凭证', hint: '核对已取得的运营商确认凭证，再录入外部签署人和凭证编号。', fields: [
    difference, decision, { key: 'operator_signer', label: '凭证签署人' }, { key: 'evidence_reference', label: '外部凭证编号或来源' }, note,
  ] },
  'difference.adjust': { label: '写入下期调整', hint: '双方最新结论均须同意。请输入确认过的净结算调整额，扣减填负数。', fields: [
    difference, { key: 'target_settlement_id', label: '目标结算单编号' }, { key: 'adjustment_amount', label: '调整金额（元）' },
    { key: 'effective_at', label: '目标账期内生效时间（北京时间）', type: 'datetime-local' },
    { key: 'description', label: '调整金额依据', type: 'textarea' },
  ] },
  'settlement.confirm': { label: '确认结算单', hint: '确认后可以登记普通发票。须先处理结算单上的差异。', fields: [settlement] },
  'invoice.issue': { label: '登记普通发票', fields: [settlement, invoiceNumber, { key: 'invoice_title', label: '发票抬头' }, invoiceAmount] },
  'invoice.red': { label: '登记红字发票', fields: [{ key: 'original_invoice_id', label: '原普通发票编号' }, invoiceNumber, invoiceAmount] },
}

const role = ref('')
const canWrite = computed(() => role.value === 'ADMIN' || role.value === (props.module === 'members' ? 'MEMBERSHIP' : 'FINANCE'))
const actions = computed(() => Object.keys(forms).filter(name => props.module === 'members' ? name === 'coupon.issue' : name !== 'coupon.issue'))
const action = ref('')
const visible = ref(false)
const saving = ref(false)
const error = ref('')
const feedback = ref('')
const fields = reactive<Record<string, string>>({})
const promotions = ref<Row[]>([])
const stations = ref<Row[]>([])
const levels = ref<Row[]>([]), targetUsers = ref<Row[]>([]), checkedTargets = ref<string[]>([])
const targetLevel = ref(''), registeredStart = ref(''), registeredEnd = ref(''), targeting = ref(false)
const selectedPromotion = computed(()=>promotions.value.find(item=>item.promotion_id===fields.promotion_id))
const detailVisible = ref(false)
const detailId = ref('')
const detail = ref<Detail | null>(null)
const detailError = ref('')
let pending: { signature: string; key: string } | null = null
let context: Record<string,string> = {}

onMounted(async () => {
  try { role.value = (await get<Row>('/auth/me')).user.role } catch { role.value = '' }
})

async function loadDetail() {
  const id = detailId.value
  detailError.value = ''
  try {
    const data = await get<Detail>(`/d-operations/settlements/${encodeURIComponent(id)}`)
    if (id === detailId.value) detail.value = data
  } catch (e) {
    if (id === detailId.value) detailError.value = (e as Error).message
  }
}

function openDetail(id: string) {
  detailId.value = id
  detail.value = null
  detailVisible.value = true
  void loadDetail()
}

async function open(initial = actions.value[0]!, defaults: Record<string, string> = {}) {
  if (saving.value) return
  Object.keys(fields).forEach(key => delete fields[key])
  action.value = initial
  context = { ...defaults }
  Object.assign(fields, context)
  error.value = ''
  feedback.value = ''
  visible.value = true
  if (initial === 'coupon.issue') {
    targetUsers.value=[]; checkedTargets.value=[]; targetLevel.value=''; registeredStart.value=''; registeredEnd.value=''
    try {
      const [activities, options] = await Promise.all([get<{ items: Row[] }>('/d-operations/promotions'), get<{ levels: Row[] }>('/d-operations/member-options')])
      promotions.value=activities.items; levels.value=options.levels
    } catch (e) { error.value = (e as Error).message }
  } else if (!stations.value.length) {
    try { stations.value = (await get<{ stations: Row[] }>('/d-operations/settlement-options')).stations } catch (e) { error.value = (e as Error).message }
  }
}

function resetAction() {
  Object.keys(fields).forEach(key => delete fields[key])
  Object.assign(fields,context)
  error.value=''
}

async function loadTargets() {
  targeting.value=true; error.value=''; checkedTargets.value=[]; targetUsers.value=[]
  try {
    targetUsers.value=(await get<{items:Row[]}>('/d-operations/target-users',{
      level_id:targetLevel.value, registered_start:registeredStart.value, registered_end:registeredEnd.value,
    })).items
  } catch(e) { error.value=(e as Error).message }
  finally { targeting.value=false }
}

function chooseStation(id: string) {
  const station = stations.value.find(row => row.station_id === id)
  fields.operator_id = station ? station.operator_id : ''
}

async function submit() {
  if (saving.value) return
  error.value = ''
  const config = forms[action.value]!
  const body: Record<string, string | string[]> = { action: action.value }
  for (const field of config.fields) {
    const value = fields[field.key]?.trim() ?? ''
    if (!value && !field.optional) { error.value = `请填写${field.label}`; return }
    if (!value) continue
    body[field.key] = field.key === 'user_ids' ? value.split(/[\s,，]+/).filter(Boolean)
      : field.type === 'datetime-local' && value.length === 16 ? `${value}:00` : value
  }
  const signature = JSON.stringify(body)
  if (pending?.signature !== signature) pending = { signature, key: crypto.randomUUID() }
  saving.value = true
  try {
    const result = await operate('/d-operations/commands', body, pending.key)
    const summary = result.issued_count ? `已发放 ${result.issued_count} 张券` : `记录编号 ${result.object_id}`
    feedback.value = `${config.label}成功，${summary}${result.replayed ? '（已返回原操作结果）' : ''}`
    pending = null
    visible.value = false
    emit('changed')
    if (detailVisible.value) void loadDetail()
  } catch (e) { error.value = (e as Error).message }
  finally { saving.value = false }
}

defineExpose({ openDetail })
</script>

<template>
  <div>
    <el-button v-if="canWrite" type="primary" @click="open()">{{ module === 'members' ? '批量发券' : '结算操作' }}</el-button>
    <el-alert v-if="feedback && !detailVisible" :title="feedback" type="success" show-icon @close="feedback = ''" />
    <el-dialog v-model="visible" append-to-body :title="module === 'members' ? '会员发券' : '结算操作'" width="min(640px, 95vw)" :close-on-click-modal="false" :show-close="!saving" :close-on-press-escape="!saving">
      <el-form label-position="top" :disabled="saving" @submit.prevent="submit">
        <el-form-item v-if="module === 'settlements'" label="操作">
          <el-select v-model="action" @change="resetAction">
            <el-option v-for="name in actions" :key="name" :value="name" :label="forms[name]?.label" />
          </el-select>
        </el-form-item>
        <p v-if="action === 'coupon.issue' && selectedPromotion" class="table-note">
          最低消费 ¥{{money(selectedPromotion.minimum_spend)}}，每人限领 {{selectedPromotion.per_user_limit}} 张。
          已发 {{selectedPromotion.issued_count}} 张，已核销 {{selectedPromotion.redeemed_count}} 张。
          {{selectedPromotion.applicability_scope==='ALL'?'适用全部场站':'仅适用已配置的场站'}}。
        </p>
        <el-collapse v-if="action === 'coupon.issue'">
          <el-collapse-item title="按等级和注册时间选择已实名用户">
            <el-form-item label="筛选等级"><el-select v-model="targetLevel" clearable placeholder="所有等级">
              <el-option v-for="item in levels" :key="item.level_id" :value="item.level_id" :label="optionLabel(item.level_name,item.level_id)"/>
            </el-select></el-form-item>
            <el-form-item label="注册开始"><el-input v-model="registeredStart" type="date"/></el-form-item>
            <el-form-item label="注册截止（不含）"><el-input v-model="registeredEnd" type="date"/></el-form-item>
            <el-button :loading="targeting" @click="loadTargets">查询候选用户</el-button>
            <el-form-item v-if="targetUsers.length" label="候选用户（最多 100 条）"><el-select v-model="checkedTargets" multiple filterable collapse-tags>
              <el-option v-for="item in targetUsers" :key="item.user_id" :value="item.user_id" :label="optionLabel(item.level_name??'未定级',item.user_id)"/>
            </el-select><el-button :disabled="!checkedTargets.length" @click="fields.user_ids=checkedTargets.join('，')">填入发券名单</el-button></el-form-item>
          </el-collapse-item>
        </el-collapse>
        <p v-if="forms[action]?.hint">{{ forms[action]?.hint }}</p>
        <el-form-item v-if="module === 'members' && promotions.length" label="选择当前可发券活动">
          <el-select v-model="fields.promotion_id" filterable no-data-text="暂无处于有效期内的活动">
            <el-option v-for="item in promotions" :key="item.promotion_id" :value="item.promotion_id" :label="`${optionLabel(displayName('promotion',item.promotion_name),item.promotion_id)} · 截止 ${time(item.valid_to)}`" />
          </el-select>
        </el-form-item>
        <el-form-item v-if="action === 'settlement.generate' && stations.length" label="选场站并填入运营商编号">
          <el-select v-model="fields.station_id" filterable @change="chooseStation">
            <el-option v-for="item in stations" :key="item.station_id" :value="item.station_id" :label="`${optionLabel(displayName('station',item.station_name),item.station_id)} · ${optionLabel(displayName('operator',item.operator_name),item.operator_id)}`" />
          </el-select>
        </el-form-item>
        <el-form-item v-for="field in forms[action]?.fields" :key="field.key" :label="field.label" :required="!field.optional">
          <el-select v-if="field.options" v-model="fields[field.key]" :clearable="field.optional">
            <el-option v-for="(label, value) in field.options" :key="value" :value="value" :label="label" />
          </el-select>
          <el-input v-else v-model="fields[field.key]" :type="field.type || 'text'" />
        </el-form-item>
        <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" />
      </el-form>
      <template #footer><el-button :disabled="saving" @click="visible = false">取消</el-button><el-button type="primary" :loading="saving" @click="submit">提交{{ forms[action]?.label }}</el-button></template>
    </el-dialog>

    <el-drawer v-if="module === 'settlements'" v-model="detailVisible" :title="`结算单 ${detailId}`" size="min(100%, 1000px)">
      <el-alert v-if="feedback" :title="feedback" type="success" show-icon @close="feedback = ''" />
      <el-alert v-if="detailError" :title="detailError" type="error" show-icon />
      <p v-else-if="!detail">正在读取结算明细</p>
      <template v-else>
        <p>{{ displayName('station',detail.statement.station_name) }} · {{ statusLabel(detail.statement.status) }}</p>
        <details class="table-note">
          <summary>查看完整单号和场站信息</summary>
          <p>结算单号 {{ detail.statement.statement_no }}</p>
          <p>场站 {{ detail.statement.station_name }}（{{ detail.statement.station_id }}）</p>
        </details>
        <p>账期 {{ detail.statement.period_start }} 至 {{ detail.statement.period_end }}（不含） · 净结算 ¥{{ money(detail.statement.payable_amount) }} · 净开票 ¥{{ money(detail.statement.net_invoice_amount) }}</p>
        <el-button v-if="canWrite" @click="open('settlement.confirm', { settlement_id: detailId })">办理此结算单</el-button>
        <p v-if="detail.truncated.length">明细、差异和发票各显示最近 100 条。</p>
        <h3>订单与结算明细</h3>
        <el-table :data="detail.details">
          <el-table-column prop="order_id" label="订单编号" width="115" />
          <el-table-column label="明细类型" min-width="115"><template #default="{row}">{{ settlementLabel('detail', row.detail_type) }}</template></el-table-column>
          <el-table-column prop="detail_discount_amount" label="归集优惠" /><el-table-column prop="success_paid_amount" label="订单成功支付" />
          <el-table-column prop="total_refunded_amount" label="订单累计退款" /><el-table-column prop="detail_payable_amount" label="本明细净结算" />
        </el-table>
        <h3>对账差异</h3>
        <el-table :data="detail.differences">
          <el-table-column prop="difference_id" label="差异编号" /><el-table-column prop="order_id" label="订单编号" />
          <el-table-column label="状态"><template #default="{row}">{{ settlementLabel('difference', row.status) }}</template></el-table-column>
          <el-table-column label="平台结论"><template #default="{row}">{{ settlementLabel('decision', row.platform_result) }}</template></el-table-column>
          <el-table-column label="运营商结论"><template #default="{row}">{{ settlementLabel('decision', row.operator_result) }}</template></el-table-column>
          <el-table-column prop="description" label="核查依据" show-overflow-tooltip />
          <el-table-column v-if="canWrite" label="操作"><template #default="{ row }"><el-button v-if="row.status !== 'RESOLVED'" link @click="open('difference.confirm', { settlement_id: detailId, difference_id: row.difference_id })">办理</el-button></template></el-table-column>
        </el-table>
        <h3>发票记录</h3>
        <el-table :data="detail.invoices">
          <el-table-column prop="invoice_id" label="记录编号" />
          <el-table-column label="发票号码" min-width="160"><template #default="{row}">
            <details v-if="shortNumber(row.invoice_number)!==row.invoice_number">
              <summary>{{ shortNumber(row.invoice_number) }}</summary>{{ row.invoice_number }}
            </details>
            <span v-else>{{ row.invoice_number }}</span>
          </template></el-table-column>
          <el-table-column label="发票类型" min-width="120"><template #default="{row}">{{ settlementLabel('invoice', row.invoice_type) }}</template></el-table-column>
          <el-table-column prop="original_invoice_id" label="原票编号" /><el-table-column prop="invoice_amount" label="金额" />
          <el-table-column label="状态" min-width="105"><template #default="{row}">{{ settlementLabel('invoiceStatus', row.status) }}</template></el-table-column>
          <el-table-column v-if="canWrite" label="操作"><template #default="{ row }"><el-button v-if="row.invoice_type === 'NORMAL' && ['ISSUED', 'RED_FLUSHED'].includes(row.status)" link @click="open('invoice.red', { original_invoice_id: row.invoice_id })">红冲</el-button></template></el-table-column>
        </el-table>
      </template>
    </el-drawer>
  </div>
</template>
