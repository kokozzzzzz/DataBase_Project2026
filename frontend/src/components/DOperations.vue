<script setup lang="ts">
import {confirmSettlement} from '../confirmAction'
import { computed, onMounted, reactive, ref } from 'vue'
import { get, money, operate, optionLabel, time, type Row } from '../api'
import LiveForm from './LiveForm.vue'
import CampaignPanel from './CampaignPanel.vue'
import FleetPanel from './FleetPanel.vue'
import {memberApi} from '../capabilities'
import SettlementReview from './SettlementReview.vue'
import {checkFinance,pendingAdjustment,currency,redBalance,couponIds,selectedIds,metrics,units,parties,sections} from '../finance'
import { statusLabel } from '../status'
import {displayName,settlementLabel,shortNumber,fieldName} from '../settlementLabels'

const props = defineProps<{ module: 'members' | 'settlements' }>()
const emit = defineEmits<{ changed: [] }>()
type Field = { key: string; label: string; type?: string; options?: Record<string, string>; optional?: boolean }
type Form = { label: string; fields: Field[]; hint?: string }
type Detail = Row & { statement: Row; details: Row[]; differences: Row[]; invoices: Row[]; truncated: string[] }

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
  'settlement.compare': {label:'比对外部账单',hint:'使用独立的外部账单行号。数值不一致会自动登记差异，不要重复登记。',fields:[
    settlement,{key:'settlement_detail_id',label:'明细编号'},{key:'source_reference',label:'外部账单行号'},
    {key:'metric',label:'比对项目',options:metrics},{key:'segment_start',label:'分时计费开始时间（北京时间）',type:'datetime-local'},
    {key:'external_value',label:'外部数值'},
  ]},
  'settlement.evidence': {label:'登记整单凭证',hint:'请按实际签署凭证录入，签署人和录入账号分别记录。',fields:[
    settlement,{key:'party',label:'签署方',options:parties},{key:'signer',label:'签署人'},
    {key:'evidence_reference',label:'凭证编号或来源'},{key:'signed_at',label:'签署时间（北京时间）',type:'datetime-local'},
    {key:'decision',label:'签署结论',options:decision.options},
  ]},
  'difference.review': {label:'审核调整申请',hint:'批准后写入目标账单，两张账单均须重新签署。',fields:[
    {key:'request_id',label:'调整申请编号'},{key:'approve',label:'审核结论',options:{yes:'批准',no:'驳回'}},
    {key:'review_note',label:'审核意见',type:'textarea'},
  ]},
  'difference.adjust': { label:'提交调整申请',hint:'同一场站的后续未确认账期才可接收调整。扣减填负数，须由其他管理员审核。',fields:[
    difference, { key: 'target_settlement_id', label: '目标结算单编号' }, { key: 'adjustment_amount', label: '调整金额（元）' },
    { key: 'effective_at', label: '目标账期内生效时间（北京时间）', type: 'datetime-local' },
    { key: 'description', label: '调整金额依据', type: 'textarea' },
  ] },
  'settlement.confirm': { label: '确认结算单', hint: '确认后账单锁定，负数应结不能开票。', fields: [settlement] },
  'invoice.issue': { label: '登记普通发票', fields: [settlement, invoiceNumber, {key:'buyer_type',label:'购买方类型',options:{PERSONAL:'个人',ENTERPRISE:'企业'}},{ key: 'invoice_title', label: '发票抬头' },
    {key:'tax_number',label:'纳税人识别号（15 至 20 位字母或数字）',type:'password'},invoiceAmount] },
  'invoice.red': { label: '登记红字发票', fields: [{ key: 'original_invoice_id', label: '原普通发票编号' }, invoiceNumber, invoiceAmount] },
}

const role=ref(''),actor=ref('')
const upgraded=computed(()=>detail.value?.evidence_version!=null)
const currentFields=computed(()=>(forms[action.value]?.fields||[]).filter(f=>{
  if(f.key==='segment_start')return fields.metric==='PRICE'
  if(f.key==='tax_number')return upgraded.value&&fields.buyer_type==='ENTERPRISE'
  if(f.key==='buyer_type')return upgraded.value
  return true
}))
const locked=ref(false)
const request=computed(()=>detail.value?.adjustments?.find((r:Row)=>String(r.request_id)===fields.request_id))
const canWrite = computed(() => role.value === 'ADMIN' || role.value === (props.module === 'members' ? 'MEMBERSHIP' : 'FINANCE'))
function eligibleAdjustment(row:Row){
  return row.platform_result==='AGREE' && row.operator_result==='AGREE'
    && row.status==='CONFIRMED' && !row.adjustment_detail_id && upgraded.value && !pendingAdjustment(detail.value!,row)
}
const actions = computed(() => Object.keys(forms).filter(name => {
  if(props.module==='members')return name==='coupon.issue'
  return ['settlement.generate','difference.record','difference.confirm','difference.record-operator'].includes(name)
}))
const action = ref('')
const visible = ref(false)
const saving = ref(false)
const error = ref('')
const feedback = ref('')
const fields = reactive<Record<string, string>>({})
const promotions = ref<Row[]>([])
const promoPanel=ref(false), promoLoading=ref(false), promoError=ref(''), promoSearch=ref('')
const filteredPromos=computed(()=>promotions.value.filter(row=>
  [displayName('promotion',row.promotion_name,row),row.promotion_id].join(' ').includes(promoSearch.value.trim())))
async function seePromos(){
  promoPanel.value=true
  promoError.value=''
  promoSearch.value=''
  promoLoading.value=true
  try{promotions.value=(await get<{items:Row[]}>('/d-operations/promotions')).items}
  catch(e){promoError.value=(e as Error).message;promotions.value=[]}
  finally{promoLoading.value=false}
}
const stations = ref<Row[]>([])
const levels = ref<Row[]>([]), targetUsers = ref<Row[]>([]), checkedTargets = ref<string[]>([])
const targetLevel = ref(''), registeredStart = ref(''), registeredEnd = ref(''), targeting = ref(false)
const selectedPromotion = computed(()=>promotions.value.find(item=>item.promotion_id===fields.promotion_id))
const detailVisible = ref(false)
const detailId = ref('')
const detail = ref<Detail | null>(null)
const detailError = ref('')
let pending: { signature: string; key: string } | null = null
const optionsBusy=ref(false)
let context: Record<string,string> = {}

onMounted(async () => {
  try { const user=(await get<Row>('/auth/me')).user; role.value=user.role; actor.value=String(user.account_id??'') } catch { role.value = '' }
})

async function loadDetail() {
  const id = detailId.value
  detailError.value = ''
  try {
    const data = await get<Detail>(`/d-operations/settlements/${encodeURIComponent(id)}`)
    if (id === detailId.value) detail.value = data
  } catch (e) {
    if (id === detailId.value) { detail.value=null; detailError.value = (e as Error).message }
  }
}

function openDetail(id: string) {
  feedback.value='';detailId.value = String(id)
  detail.value = null
  detailVisible.value = true
  void loadDetail()
}

async function open(initial = actions.value[0]!, defaults: Record<string, string> = {}) {
  if (saving.value||optionsBusy.value) return
  optionsBusy.value=true
  Object.keys(fields).forEach(key => delete fields[key])
  pending=null
  action.value = initial
  locked.value=detailVisible.value
  context = { ...defaults }
  Object.assign(fields, context)
  if(initial==='invoice.issue'&&upgraded.value)fields.buyer_type='PERSONAL'
  error.value = ''
  feedback.value = ''
  visible.value = true
  if (initial === 'coupon.issue') {
    targetUsers.value=[]; checkedTargets.value=[]; targetLevel.value=''; registeredStart.value=''; registeredEnd.value=''
    try {
      const [activities, options] = await Promise.all([get<{ items: Row[] }>('/d-operations/promotions'), get<{ levels: Row[] }>('/d-operations/member-options')])
      promotions.value=activities.items; levels.value=options.levels
    } catch (e) { error.value = (e as Error).message }
  } else if (!locked.value&&!stations.value.length) {
    try { stations.value = (await get<{ stations: Row[] }>('/d-operations/settlement-options')).stations } catch (e) { error.value = (e as Error).message }
  }
  optionsBusy.value=false
}

function resetAction() {
  pending=null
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

function clearDependent(name:string){
  if(name==='buyer_type')delete fields.tax_number
  if(name==='metric')delete fields.segment_start
}
async function submit() {
  if (saving.value||optionsBusy.value||targeting.value) return
  error.value = ''
  const config = forms[action.value]!
  const body: Record<string, string | string[]> = { action: action.value }
  for (const field of currentFields.value) {
    const value = fields[field.key]?.trim() ?? ''
    if (!value && !field.optional) { error.value = `请填写${field.label}`; return }
    if (!value) continue
    body[field.key] = field.key === 'user_ids' ? couponIds(value)
      : field.type === 'datetime-local' && value.length === 16 ? `${value}:00` : value
  }
  if(action.value==='difference.adjust' && (!detailVisible.value || !detail.value?.differences.some(row=>
    String(row.difference_id)===body.difference_id && eligibleAdjustment(row)))){
    error.value='请在结算详情中选择双方均已同意、尚未调整的差异'; return
  }
  if(body.confirmation_result==='REJECT'&&!body.confirmation_note){error.value='请填写拒绝原因';return}
  if(Array.isArray(body.user_ids)){
    const ids=body.user_ids
    if(!ids.length||ids.length>100||ids.some(v=>!/^[1-9][0-9]*$/.test(v))){error.value='请提供 1 至 100 个有效用户编号';return}
    if(new Set(ids).size!==ids.length){error.value='用户编号重复，请检查发券名单';return}
  }
  if(locked.value&&upgraded.value&&detail.value){
    try{checkFinance(body,detail.value,role.value,actor.value)}
    catch(e){error.value=(e as Error).message;return}
  }
  const signature = JSON.stringify(body)
  if (pending?.signature !== signature) pending = { signature, key: crypto.randomUUID() }
  saving.value = true
  try {
    if(!await confirmSettlement(action.value,body,config.label))return
    const result = await operate('/d-operations/commands', body, pending.key)
    let summary = result.issued_count ? `已发放 ${result.issued_count} 张券` : `记录编号 ${result.object_id}`
    if(body.action==='settlement.compare'){
      const unit=units[String(body.metric)]
      summary='系统 '+result.system_value+' '+unit+'，外部 '+result.external_value+' '+unit+(result.matched?'，一致':'，已自动登记差异 '+result.difference_id)
    }
    if(body.action==='difference.adjust')summary='申请 '+result.request_id+' 待审核，目标账单尚未变更'
    if(body.action==='difference.review')summary=result.status==='APPROVED'?'调整已生效，请重新登记双方凭证':'已驳回，可重新申请'
    feedback.value = `${config.label}成功，${summary}${result.replayed ? '（已返回原操作结果）' : ''}`
    pending = null
    visible.value = false
    emit('changed')
    if (detailVisible.value){detail.value=null;void loadDetail()}
    if (promoPanel.value) void seePromos()
  } catch (e) { error.value = (e as Error).message }
  finally { saving.value = false }
}

defineExpose({ openDetail })
</script>

<template>
  <div class="action-strip">
    <template v-if="module==='members'">
      <LiveForm group="members" :role="role" @changed="emit('changed')"/>
      <LiveForm group="identity" :role="role" @changed="emit('changed')"/>
      <CampaignPanel @changed="emit('changed')"/>
      <FleetPanel v-if="memberApi()"/>
    </template>
    <el-button v-if="module==='members'" @click="seePromos">活动与核销</el-button>
    <el-drawer v-model="promoPanel" title="有效活动与核销" size="min(960px,100vw)">
      <div class="filter-bar">
        <el-input v-model="promoSearch" clearable placeholder="按活动名称或编号筛选"/>
        <span class="filter-summary">当前有效 {{promotions.length}} 项，最多显示 100 项</span>
      </div>
      <el-alert v-if="promoError" :title="promoError" type="error"/>
      <el-table :data="filteredPromos" v-loading="promoLoading" empty-text="暂无符合条件的活动">
        <el-table-column label="活动 / 编号" min-width="185"><template #default="{row}">
          {{displayName('promotion',row.promotion_name,row)}}<div class="table-note">{{row.promotion_id}}</div>
        </template></el-table-column>
        <el-table-column label="优惠规则" min-width="155"><template #default="{row}">
          满 {{money(row.minimum_spend)}} 元<br>{{row.discount_type==='FIXED'?'减 '+money(row.discount_value)+' 元':Number((Number(row.discount_value)*10).toFixed(3))+' 折'}}
          <div class="table-note">{{row.applicability_scope==='ALL'?'全部场站':'指定场站'}}，限领 {{row.per_user_limit}} 张</div>
        </template></el-table-column>
        <el-table-column label="有效期" min-width="163"><template #default="{row}"><template v-if="row.valid_from">{{time(row.valid_from)}}<br></template>至 {{time(row.valid_to)}}</template></el-table-column>
        <el-table-column label="发放 / 核销" width="118"><template #default="{row}">{{row.issued_count}} / {{row.redeemed_count}}</template></el-table-column>
        <el-table-column label="核销率" width="112"><template #default="{row}">
          <el-progress v-if="Number(row.issued_count)" :percentage="Number((100*Number(row.redeemed_count)/Number(row.issued_count)).toFixed(1))" color="#178464"/>
          <span v-else>尚未发放</span>
        </template></el-table-column>
        <el-table-column v-if="canWrite" label="操作" fixed="right" width="83"><template #default="{row}">
          <el-button link type="primary" :disabled="row.total_quantity!=null&&Number(row.issued_count)>=Number(row.total_quantity)" @click="open('coupon.issue',{promotion_id:row.promotion_id})">发券</el-button>
        </template></el-table-column>
      </el-table>
    </el-drawer>
    <el-button v-if="canWrite" type="primary" @click="open()">{{ module === 'members' ? '批量发券' : '结算操作' }}</el-button>
    <el-alert v-if="feedback && !detailVisible" :title="feedback" type="success" show-icon @close="feedback = ''" />
    <el-dialog v-model="visible" append-to-body destroy-on-close :show-close="!saving" :close-on-press-escape="!saving" @closed="delete fields.tax_number;pending=null" :title="module === 'members' ? '会员发券' : locked ? forms[action]?.label : '结算操作'" width="min(640px, 95vw)" :close-on-click-modal="false">
      <el-form label-position="top" :disabled="saving||optionsBusy" v-loading="optionsBusy" @submit.prevent="submit">
        <el-form-item v-if="module === 'settlements'&&!locked" label="操作">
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
              <el-option v-for="item in levels" :key="item.level_id" :value="item.level_id" :label="optionLabel(fieldName(item,'level_name'),item.level_id)"/>
            </el-select></el-form-item>
            <el-form-item label="注册开始"><el-input v-model="registeredStart" type="date"/></el-form-item>
            <el-form-item label="注册截止（不含）"><el-input v-model="registeredEnd" type="date"/></el-form-item>
            <el-button :loading="targeting" @click="loadTargets">查询候选用户</el-button>
            <el-form-item v-if="targetUsers.length" label="候选用户（最多 100 条）"><el-select v-model="checkedTargets" multiple filterable collapse-tags>
              <el-option v-for="item in targetUsers" :key="item.user_id" :value="item.user_id" :label="optionLabel(item.level_name?fieldName(item,'level_name'):'未定级',item.user_id)"/>
            </el-select><el-button :disabled="!checkedTargets.length" @click="fields.user_ids=selectedIds(checkedTargets)">填入发券名单</el-button></el-form-item>
          </el-collapse-item>
        </el-collapse>
        <p v-if="forms[action]?.hint">{{ forms[action]?.hint }}</p>
        <p v-if="module==='members'&&!promotions.length&&!optionsBusy&&!error" class="table-note">暂无可选活动，请核对活动有效期和发放数量。</p>
        <el-form-item v-if="module === 'members' && promotions.length" label="选择当前可发券活动">
          <el-select v-model="fields.promotion_id" filterable no-data-text="暂无处于有效期内的活动">
            <el-option v-for="item in promotions" :key="item.promotion_id" :value="item.promotion_id" :label="`${optionLabel(displayName('promotion',item.promotion_name,item),item.promotion_id)}，截止 ${time(item.valid_to)}`" />
          </el-select>
        </el-form-item>
        <el-form-item v-if="action === 'settlement.generate' && stations.length" label="选场站并填入运营商编号">
          <el-select v-model="fields.station_id" filterable @change="chooseStation">
            <el-option v-for="item in stations" :key="item.station_id" :value="item.station_id" :label="`${optionLabel(displayName('station',item.station_name,item),item.station_id)}，${optionLabel(displayName('operator',item.operator_name,item),item.operator_id)}`" />
          </el-select>
        </el-form-item>
        <p v-if="action==='difference.review'&&request">申请人 {{request.submitted_by}}，差异 {{request.difference_id}}，目标账单 {{request.target_settlement_id}}，调整 {{request.adjustment_amount}} 元，生效时间 {{time(request.effective_at)}}。依据为{{request.description}}</p>
        <p v-if="action==='settlement.evidence'">最早可签署时间为 {{time(detail?.earliest_signature)}}</p>
        <p v-if="action==='invoice.issue'">当前可开 ¥{{money(detail?.statement.invoice_available_amount)}}</p>
        <p v-if="action==='invoice.red'">请按正数填写本次红冲金额，允许分次冲销。</p>
        <el-form-item v-for="field in currentFields" :key="field.key" :label="field.key==='external_value'&&fields.metric?'外部数值（'+units[fields.metric]+'）':field.label" :required="!field.optional">
          <el-select v-if="field.options" v-model="fields[field.key]" :disabled="locked&&field.key in context" @change="clearDependent(field.key)" :clearable="field.optional">
            <el-option v-for="(label, value) in field.options" :key="value" :value="value" :label="label" />
          </el-select>
          <el-input v-else v-model="fields[field.key]" :disabled="locked&&field.key in context" :autocomplete="field.key==='tax_number'?'new-password':'off'" :step="field.type==='datetime-local'?1:undefined" :type="field.type || 'text'" />
        </el-form-item>
        <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" />
      </el-form>
      <template #footer><el-button :disabled="saving" @click="visible = false">取消</el-button><el-button type="primary" :loading="saving" :disabled="targeting||optionsBusy" @click="submit">{{ forms[action]?.label }}</el-button></template>
    </el-dialog>

    <el-drawer v-if="module === 'settlements'" v-model="detailVisible" :title="`结算单 ${detailId}`" size="min(100%, 1000px)">
      <el-alert v-if="feedback" :title="feedback" type="success" show-icon @close="feedback = ''" />
      <el-alert v-if="detailError" :title="detailError" type="error" show-icon :closable="false"><el-button link @click="loadDetail">重新读取</el-button></el-alert>
      <p v-else-if="!detail">正在读取结算明细</p>
      <template v-else>
        <p>{{ displayName('station',detail.statement.station_name,detail.statement) }}，{{ statusLabel(detail.statement.status) }}</p>
        <details class="table-note">
          <summary>查看完整单号和场站信息</summary>
          <p>结算单号 {{ detail.statement.statement_no }}</p>
          <p>场站 {{ displayName('station',detail.statement.station_name,detail.statement) }}（{{ detail.statement.station_id }}）</p>
        </details>
        <p>账期 {{ detail.statement.period_start }} 至 {{ detail.statement.period_end }}（不含），净结算 ¥{{ money(detail.statement.payable_amount) }}，净开票 ¥{{ money(detail.statement.net_invoice_amount) }}</p>
        <p v-if="canWrite" class="table-note">双方同意后才可从差异行发起下期调整。可开金额 ¥{{money(detail.statement.invoice_available_amount)}}</p>
        <el-button v-if="canWrite && (upgraded?detail.can_confirm:detail.statement.status==='GENERATED')" :disabled="Number(detail.statement.unresolved_difference_count)>0" @click="open('settlement.confirm', { settlement_id: detailId })">确认结算单</el-button>
        <el-button v-if="canWrite && (upgraded?detail.can_issue:['CONFIRMED','PAID'].includes(detail.statement.status)&&Number(detail.statement.invoice_available_amount)>0&&!Number(detail.statement.unresolved_difference_count))" type="primary" @click="open('invoice.issue',{settlement_id:detailId})">登记普通发票</el-button>
        <p v-if="detail.truncated.length">{{detail.truncated.map(k=>sections[k]||k).join('、')}}仅显示最近 100 条。</p>
        <el-alert v-if="!upgraded" type="info" :closable="false" title="对账比对、整单凭证及调整审批暂不可用，请联系管理员。"/>
        <h3>订单与结算明细</h3>
        <el-table :data="detail.details" max-height="340">
          <el-table-column prop="settlement_detail_id" label="明细编号" width="95"/>
          <el-table-column v-if="canWrite&&upgraded&&detail.statement.status==='GENERATED'" label="核对" width="98" fixed="right">
            <template #default="{row}"><el-button v-if="row.order_id" link type="primary" @click="open('settlement.compare',{settlement_id:detailId,settlement_detail_id:row.settlement_detail_id})">逐笔比对</el-button></template>
          </el-table-column>
          <el-table-column prop="order_id" label="订单编号" width="115" />
          <el-table-column label="明细类型" min-width="115"><template #default="{row}">{{ settlementLabel('detail', row.detail_type) }}</template></el-table-column>
          <el-table-column prop="detail_discount_amount" label="归集优惠" /><el-table-column prop="success_paid_amount" label="订单成功支付" />
          <el-table-column prop="total_refunded_amount" label="订单累计退款" /><el-table-column prop="detail_payable_amount" label="本明细净结算" />
        </el-table>
        <h3>对账差异</h3>
        <el-table :data="detail.differences" max-height="320">
          <el-table-column prop="difference_id" label="差异编号" /><el-table-column prop="order_id" label="订单编号" />
          <el-table-column label="状态"><template #default="{row}">{{ settlementLabel('difference', row.status) }}</template></el-table-column>
          <el-table-column label="平台结论"><template #default="{row}">{{ settlementLabel('decision', row.platform_result) }}</template></el-table-column>
          <el-table-column label="运营商结论"><template #default="{row}">{{ settlementLabel('decision', row.operator_result) }}</template></el-table-column>
          <el-table-column prop="description" label="核查依据" show-overflow-tooltip />
          <el-table-column v-if="canWrite" label="操作" min-width="172">
            <template #default="{row}">
              <span v-if="pendingAdjustment(detail,row)">调整待审核</span>
              <el-button v-else-if="eligibleAdjustment(row)" link type="primary" @click="open('difference.adjust',{difference_id:row.difference_id})">提交调整申请</el-button>
              <template v-else-if="row.status!=='RESOLVED'&&row.status!=='CONFIRMED'">
                <el-button link @click="open('difference.confirm',{difference_id:row.difference_id})">平台确认</el-button>
                <el-button link @click="open('difference.record-operator',{difference_id:row.difference_id})">运营商凭证</el-button>
              </template>
            </template>
          </el-table-column>
        </el-table>
        <SettlementReview v-if="upgraded" :detail="detail" :role="role" :actor="actor" :can-write="canWrite" @open="open"/>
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
          <el-table-column v-if="upgraded" label="购买方" min-width="145"><template #default="{row}">{{row.buyer_type==='ENTERPRISE'?'企业':'个人'}} {{row.invoice_title}}<br>{{row.tax_number_masked||''}}</template></el-table-column>
          <el-table-column label="原票编号"><template #default="{row}">{{row.original_invoice_id??'—'}}</template></el-table-column><el-table-column prop="invoice_amount" label="金额" />
          <el-table-column label="状态" min-width="105"><template #default="{row}">{{ settlementLabel('invoiceStatus', row.status) }}</template></el-table-column>
          <el-table-column v-if="canWrite" label="操作"><template #default="{ row }"><el-button v-if="row.invoice_type === 'NORMAL' && ['ISSUED', 'RED_FLUSHED'].includes(row.status)" link :disabled="redBalance(detail.invoices,row)<=0n" @click="open('invoice.red', { original_invoice_id: row.invoice_id })">红冲</el-button><small v-if="row.invoice_type==='NORMAL'&&!detail.truncated.includes('invoices')"> 可冲 {{currency(redBalance(detail.invoices,row))}} 元</small></template></el-table-column>
        </el-table>
      </template>
    </el-drawer>
  </div>
</template>
