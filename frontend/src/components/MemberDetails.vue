<script setup lang="ts">
import {confirmAction} from '../confirmAction'
import { computed, ref, watch } from 'vue'
import { get, money, operate, optionLabel, time, type Row } from '../api'
import {memberApi} from '../capabilities'
import LiveForm from './LiveForm.vue'
import StatusBadge from './StatusBadge.vue'
import {displayName,shortNumber,fieldName} from '../settlementLabels'

const props=defineProps<{userId:string|null}>()
const emit=defineEmits<{close:[],changed:[]}>()
type Detail={member:Row,vehicles:Row[],history:Row[],coupons:Row[],orders:Row[]}
type Options={levels:Row[],fleets:Row[]}
const detail=ref<Detail>(), options=ref<Options>(), role=ref('')
const loading=ref(false), saving=ref(false), error=ref(''), feedback=ref('')
const level=ref(''), reason=ref(''), fleet=ref(''), vehicle=ref('')
const month=ref(''), summary=ref<Row>(), summaryError=ref(''), summaryLoading=ref(false)
const manage=computed(()=>['ADMIN','MEMBERSHIP'].includes(role.value) && detail.value?.member.user_status==='ACTIVE')
const selectedVehicle=computed(()=>detail.value?.vehicles.find(row=>row.vehicle_id===vehicle.value))
const bind=ref<InstanceType<typeof LiveForm>>(),verify=ref<InstanceType<typeof LiveForm>>()
function refresh(){if(props.userId)void load(props.userId);emit('changed')}
let pending:{data:string,key:string}|undefined
function closeDrawer(visible: boolean) { if(!visible) emit('close') }

async function load(id:string) {
  loading.value=true
  try {
    const value=await get<Detail>(`/d-operations/members/${id}`)
    if (props.userId===id) detail.value=value
  } catch(e) { if (props.userId===id) error.value=(e as Error).message }
  finally { if (props.userId===id) loading.value=false }
}

watch(()=>props.userId, async id=>{
  pending=undefined
  detail.value=undefined; options.value=undefined; role.value=''; error.value=''; feedback.value=''
  level.value=''; reason.value=''; vehicle.value=''; fleet.value=''; month.value=''; summary.value=undefined; summaryError.value=''
  if (!id) return
  await Promise.all([load(id), (async()=>{
    try {
      const [session,data]=await Promise.all([get<Row>('/auth/me'),get<Options>('/d-operations/member-options')])
      if (props.userId===id) { role.value=session.user.role; options.value=data }
    } catch(e) { if (props.userId===id) error.value=(e as Error).message }
  })()])
})

async function submit(command:Record<string,string>, success:string) {
  const id=props.userId
  if (saving.value || !id) return
  const body={...command,user_id:id}
  const data=JSON.stringify(body)
  if(pending?.data!==data) pending={data,key:crypto.randomUUID()}
  error.value=''; feedback.value=''; saving.value=true
  try {
    if(command.action==='fleet.leave'&&!await confirmAction('退出车队','确认车辆 '+command.vehicle_id+' 退出车队 '+command.fleet_id+'？'))return
    const result=await operate('/d-operations/commands',body,pending.key)
    pending=undefined; feedback.value=result.replayed?'已返回原操作结果，正在刷新会员详情':success
    await load(id)
    emit('changed')
  } catch(e) { error.value=(e as Error).message }
  finally { saving.value=false }
}

async function queryMonth() {
  if(!fleet.value || !month.value || summaryLoading.value) return
  const fleetId=fleet.value, selected=month.value
  const [year, monthNumber]=selected.split('-').map(Number)
  if (!year || !monthNumber) return
  const end=monthNumber===12 ? `${year+1}-01-01` : `${year}-${String(monthNumber+1).padStart(2,'0')}-01`
  summaryLoading.value=true; summaryError.value=''; summary.value=undefined
  try {
    const result=await get<Row>(`/d-operations/fleets/${fleetId}/summary`,{period_start:`${selected}-01`,period_end:end})
    if(fleet.value===fleetId && month.value===selected) summary.value=result
  } catch(e) { if(fleet.value===fleetId && month.value===selected) summaryError.value=(e as Error).message }
  finally { summaryLoading.value=false }
}

watch([fleet,month],()=>{summary.value=undefined; summaryError.value=''})
</script>

<template>
  <el-drawer :model-value="!!userId" :title="`用户 ${userId ?? ''} 详情`" size="min(100%, 900px)"
    :show-close="!saving" :close-on-click-modal="!saving" :close-on-press-escape="!saving" @update:model-value="closeDrawer">
    <div v-loading="loading || saving">
      <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" />
      <el-alert v-if="feedback" :title="feedback" type="success" show-icon @close="feedback=''" />
      <template v-if="detail">
        <el-descriptions :column="2" border>
          <el-descriptions-item label="当前等级">{{detail.member.level_name?fieldName(detail.member,'level_name'):'未定级'}}</el-descriptions-item>
          <el-descriptions-item label="余额（元）">{{money(detail.member.balance)}}</el-descriptions-item>
          <el-descriptions-item label="账号状态"><StatusBadge :value="detail.member.user_status==='ACTIVE'?'NORMAL':detail.member.user_status"/></el-descriptions-item>
          <el-descriptions-item label="实名状态">{{({VERIFIED:'已认证',PENDING:'待认证',REJECTED:'未通过'} as Row)[detail.member.real_name_status]}}</el-descriptions-item>
          <el-descriptions-item v-if="memberApi()" label="手机">{{detail.member.phone_masked||'暂无脱敏值'}}</el-descriptions-item>
        </el-descriptions>
        <div v-if="manage && memberApi()" class="flow-toolbar">
          <LiveForm ref="bind" group="members" :role="role" inline @changed="refresh"/>
          <LiveForm ref="verify" group="identity" :role="role" inline @changed="refresh"/>
          <el-button @click="bind?.open('vehicle.bind',{user_id:userId})">追加绑车</el-button>
          <el-button v-if="role==='ADMIN'&&detail.member.real_name_status!=='VERIFIED'" @click="verify?.open('customer.verify',{user_id:userId})">实名核验</el-button>
        </div>
        <el-tabs>
          <el-tab-pane label="等级与历史">
            <el-form v-if="manage" label-position="top" :disabled="saving" @submit.prevent="submit({action:'membership.change',target_level_id:level,change_reason:reason},'会员等级已更新')">
              <el-form-item label="目标等级"><el-select v-model="level" filterable no-data-text="暂无可用等级">
                <el-option v-for="item in options?.levels" :key="item.level_id" :value="item.level_id" :label="optionLabel(fieldName(item,'level_name'),item.level_id)" :disabled="item.level_id===detail.member.level_id"/>
              </el-select></el-form-item>
              <el-form-item label="变更原因"><el-input v-model="reason" maxlength="255"/></el-form-item>
              <el-button native-type="submit" type="primary" :disabled="!level || !reason.trim() || level===detail.member.level_id">保存会员等级</el-button>
            </el-form>
            <el-table :data="detail.history" empty-text="暂无等级变更记录">
              <el-table-column prop="level_name" :formatter="(row:Row)=>fieldName(row,'level_name')" label="新等级"/>
              <el-table-column prop="change_reason" label="原因" show-overflow-tooltip/>
              <el-table-column label="生效时间" min-width="160"><template #default="{row}">{{time(row.effective_at)}}</template></el-table-column>
            </el-table>
          </el-tab-pane>
          <el-tab-pane label="车辆与车队">
            <el-table :data="detail.vehicles" empty-text="暂无关联车辆">
              <el-table-column prop="vehicle_id" label="车辆编号"/><el-table-column prop="model" :formatter="(row:Row)=>fieldName(row,'model')" label="车型"/>
              <el-table-column v-if="memberApi()" label="车牌"><template #default="{row}">{{row.plate_masked||'暂无脱敏值'}}</template></el-table-column>
              <el-table-column label="状态"><template #default="{row}"><StatusBadge :value="row.vehicle_status==='ACTIVE'?'NORMAL':row.vehicle_status"/></template></el-table-column>
              <el-table-column label="当前车队"><template #default="{row}">{{displayName('fleet',row.fleet_name,row)}}</template></el-table-column>
              <el-table-column v-if="manage" label="操作"><template #default="{row}">
                <el-popconfirm v-if="memberApi()&&row.vehicle_status==='ACTIVE'" title="确认解绑该车辆？将停用该车并保留历史归属。"
                  @confirm="submit({action:'vehicle.unbind',vehicle_id:row.vehicle_id},'车辆已解绑，历史归属保留')">
                  <template #reference><el-button link type="primary" :disabled="saving">解绑</el-button></template>
                </el-popconfirm>
                <el-popconfirm v-else :title="`确认${row.vehicle_status==='ACTIVE'?'停用':'启用'}车辆 ${row.vehicle_id}？`"
                    @confirm="submit({action:'vehicle.status',vehicle_id:row.vehicle_id,target_status:row.vehicle_status==='ACTIVE'?'DISABLED':'ACTIVE'},'车辆状态已更新')">
                  <template #reference><el-button link type="primary" :disabled="saving">{{row.vehicle_status==='ACTIVE'?'停用':'启用'}}</el-button></template>
                </el-popconfirm>
              </template></el-table-column>
            </el-table>
            <el-form label-position="top" :disabled="saving" @submit.prevent>
              <el-form-item v-if="manage" label="选择车辆"><el-select v-model="vehicle" placeholder="请选择该用户的车辆">
                <el-option v-for="row in detail.vehicles" :key="row.vehicle_id" :value="row.vehicle_id" :label="optionLabel(fieldName(row,'model'),row.vehicle_id)"/>
              </el-select></el-form-item>
              <el-form-item label="选择车队"><el-select v-model="fleet" filterable no-data-text="暂无可用车队">
                <el-option v-for="row in options?.fleets" :key="row.fleet_id" :value="row.fleet_id" :label="`${optionLabel(displayName('fleet',row.fleet_name,row),row.fleet_id)}，${row.enterprise_name}`"/>
              </el-select></el-form-item>
              <template v-if="manage && selectedVehicle">
                <el-button :disabled="!fleet || !!selectedVehicle.fleet_id || selectedVehicle.vehicle_status!=='ACTIVE'"
                  @click="submit({action:'fleet.join',vehicle_id:vehicle,fleet_id:fleet},'已加入车队')">加入所选车队</el-button>
                <el-button v-if="selectedVehicle.fleet_id" @click="submit({action:'fleet.leave',vehicle_id:vehicle,fleet_id:selectedVehicle.fleet_id},'已退出原车队')">退出原车队</el-button>
              </template>
              <el-form-item label="月结月份"><el-input v-model="month" type="month"/></el-form-item>
              <el-button :disabled="!fleet || !month" :loading="summaryLoading" @click="queryMonth">查看车队月结</el-button>
            </el-form>
            <el-alert v-if="summaryError" :title="summaryError" type="error" :closable="false"/>
            <el-descriptions v-if="summary" :column="2" border>
              <el-descriptions-item label="关联订单">{{summary.order_count}} 笔</el-descriptions-item>
              <el-descriptions-item label="应付（元）">{{money(summary.payable_amount)}}</el-descriptions-item>
              <el-descriptions-item label="退款（元）">{{money(summary.refund_amount)}}</el-descriptions-item>
              <el-descriptions-item label="净实收（元）">{{money(summary.net_paid_amount)}}</el-descriptions-item>
            </el-descriptions>
            <template v-if="summary?.items">
              <h3>月结订单</h3>
              <p v-if="Number(summary.order_count)>summary.items.length">仅展示前 100 笔，合计包含当月全部订单。</p>
              <el-table :data="summary.items" empty-text="当月无已出账订单">
                <el-table-column prop="order_id" label="订单编号" min-width="98"/>
                <el-table-column prop="vehicle_id" label="车辆编号" min-width="98"/>
                <el-table-column label="场站" min-width="145"><template #default="{row}">{{displayName('station',row.station_name,row)}}</template></el-table-column>
                <el-table-column label="确认时间" min-width="162"><template #default="{row}">{{time(row.confirmed_at)}}</template></el-table-column>
                <el-table-column prop="payable_amount" label="应付" min-width="80"/>
                <el-table-column prop="refund_amount" label="退款" min-width="80"/>
                <el-table-column prop="net_paid_amount" label="净实收" min-width="84"/>
              </el-table>
            </template>
          </el-tab-pane>
          <el-tab-pane label="优惠券">
            <el-table :data="detail.coupons" empty-text="该用户暂无优惠券">
              <el-table-column prop="coupon_id" label="券编号"/><el-table-column label="活动"><template #default="{row}">{{displayName('promotion',row.promotion_name,row)}}</template></el-table-column>
              <el-table-column label="状态"><template #default="{row}"><StatusBadge :value="row.status"/></template></el-table-column>
              <el-table-column label="有效期截止" min-width="160"><template #default="{row}">{{time(row.valid_to)}}</template></el-table-column>
            </el-table>
          </el-tab-pane>
          <el-tab-pane label="近期充电">
            <el-table :data="detail.orders" empty-text="暂无充电订单">
              <el-table-column prop="order_id" label="订单编号"/><el-table-column label="场站"><template #default="{row}">{{displayName('station',row.station_name,row)}}</template></el-table-column>
              <el-table-column prop="payable" label="应付（元）"/><el-table-column prop="net_received" label="净实收（元）"/>
              <el-table-column label="运营商结算单" min-width="190"><template #default="{row}"><span :title="row.statement_no">{{shortNumber(row.statement_no)}}</span></template></el-table-column>
            </el-table>
          </el-tab-pane>
        </el-tabs>
      </template>
    </div>
  </el-drawer>
</template>
