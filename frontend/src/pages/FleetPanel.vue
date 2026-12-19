<script setup lang="ts">
import {ref,watch} from 'vue'
import {displayText,displayName} from '../settlementLabels'
import {quotaError} from '../portalValidation'
import {today} from '../capabilities'
import {get,money,time,type Row} from '../api'
const props=defineProps<{data:Row;send:(b:Row,msg?:string)=>Promise<boolean>}>()
const id=ref(props.data.fleets[0]?.fleet_id), month=ref<string>(import.meta.env.VITE_SCREENSHOT_MONTH || today().slice(0,7))
const panel=ref<Row>(), err=ref(''), selected=ref<string[]>([]), page=ref(1)
const tab=ref("drivers"),loading=ref(false)
const quotaIssue=ref('')
const price=ref(''),limit=ref(''),reason=ref('')
let serial=0
async function refresh(){
  const n=++serial
  panel.value=undefined;selected.value=[];err.value=''
  if(!id.value||!month.value)return
  loading.value=true
  try{
    const result=await get('/portal/fleet/'+id.value,{month:month.value,page:page.value})
    if(n===serial)panel.value=result
  }catch(e){if(n===serial)err.value=(e as Error).message}
  finally{if(n===serial)loading.value=false}
}
watch([id,month],()=>{page.value=1;quotaIssue.value='';price.value='';limit.value='';reason.value=''})
watch([()=>props.data,id,month,page],refresh,{immediate:true})
function changeMonth(offset:number){
  const [year,m]=month.value.split('-').map(Number)
  month.value=new Date(Date.UTC(year!,m!-1+offset,1)).toISOString().slice(0,7)
}
function setQuota(){
  if(panel.value?.quota||month.value+'-01'<today())return
  const error=quotaError(limit.value,reason.value)
  quotaIssue.value=error
  if(error)return
  return act('limit',{effective_from:month.value+'-01',limit_amount:limit.value,reason:reason.value},
    '确认设置 '+month.value+' 月额度 '+limit.value+' 元？设置后本月不能重复办理。')
}
function act(action:string,args:Row,msg?:string){
  return props.send({action,fleet_id:id.value,...args},msg)
}
</script>
<template>
<h3>{{displayText(data.profile.enterprise_name)}}</h3>
<el-empty v-if="!data.fleets.length" description="暂无有效车队，请联系平台登记"/>
<div v-else class="line">
  <el-select v-model="id"><el-option v-for="r in data.fleets" :key="r.fleet_id" :value="r.fleet_id" :label="displayName('fleet',r.fleet_name)+' #'+r.fleet_id"/></el-select>
  <el-button :disabled="month<='2000-01'" @click="changeMonth(-1)">上月</el-button>
  <el-date-picker v-model="month" :clearable="false" type="month" value-format="YYYY-MM"/>
  <el-button :disabled="month>='2099-12'" @click="changeMonth(1)">下月</el-button>
</div>
<el-alert v-if="err" type="error" :title="err"><el-button link @click="refresh">重试</el-button></el-alert>
<el-skeleton v-if="loading" animated :rows="4"/>
<template v-if="panel">
  <div class="customer-overview">
    <div><span>已确认订单</span><strong>{{panel.summary.order_count}} 笔</strong></div>
    <div><span>应付金额</span><strong>¥ {{money(panel.summary.payable_amount)}}</strong></div>
    <div><span>退款金额</span><strong>¥ {{money(panel.summary.refund_amount)}}</strong></div>
    <div><span>净支付</span><strong>¥ {{money(panel.summary.net_paid_amount)}}</strong></div>
  </div>
  <div class="summary">
    {{month}}　充电量 {{panel.summary.total_kwh}} kWh　支付 ¥{{money(panel.summary.paid_amount)}}
    <br>{{panel.quota?'月额度 ¥'+money(panel.quota.quota_limit)+'　剩余 ¥'+money(panel.quota.remaining_value):'当月尚未设置金额额度'}}
  </div>
  <el-tabs v-model="tab">
    <el-tab-pane label="车辆与用车人" name="drivers">
      <div v-for="a in panel.pending" :key="a.application_id" class="line">
        车主 #{{a.user_id}} 申请加入车辆 #{{a.vehicle_id}}　{{time(a.applied_at)}}
        <el-button @click="act('accept',{application_id:a.application_id},'确认该车主和车辆属于本车队？')">同意入队</el-button>
        <el-button @click="act('reject',{application_id:a.application_id},'确认拒绝此申请？')">拒绝</el-button>
      </div>
      <div class="line"><el-button type="primary" :disabled="!selected.length||selected.length>100" @click="act('issue',{assignments:selected},'确认为所选 '+selected.length+' 辆车开卡？')">批量开卡</el-button>
        <el-button :disabled="!selected.length||selected.length>100" @click="act('disable',{assignments:selected},'停卡后所选车辆无法新开充电订单，确认停卡？')">批量停卡</el-button>
        <span>已选 {{selected.length}} 辆，单次最多 100 辆</span></div>
      <el-table :data="panel.drivers" @selection-change="(rows:Row[])=>selected=rows.map(r=>r.fleet_vehicle_id)">
        <el-table-column type="selection"/><el-table-column prop="vehicle_id" label="车辆编号" width="110"/>
        <el-table-column prop="user_id" label="用车人编号" width="120"/>
        <el-table-column label="车辆" min-width="140"><template #default="{row}">{{displayText(row.model)}} {{row.plate}}</template></el-table-column>
        <el-table-column label="企业卡" min-width="200"><template #default="{row}">{{row.card_disabled_at?'已停卡':row.card_no||'未开卡'}}</template></el-table-column>
        <el-table-column width="110"><template #default="{row}"><el-button link type="danger" @click="act('remove',{fleet_vehicle_id:row.fleet_vehicle_id},'确认将车辆 #'+row.vehicle_id+' 移出车队并停卡？')">移出车队</el-button></template></el-table-column>
      </el-table>
    </el-tab-pane>
    <el-tab-pane label="月结对账" name="bills">
      <p v-if="!panel.closed">当前账期尚未结束，次月起可确认月账。</p>
      <p v-else-if="panel.history.some((h:Row)=>h.summary_hash===panel?.summary_hash)">本期金额已确认</p>
      <el-button v-else-if="Number(panel.summary.order_count)" type="primary"
        @click="act('reconcile',{month,summary_hash:panel.summary_hash},'确认 '+month+' 的账单汇总？本次仅记录对账结果，不转账。')">确认月账</el-button>
      <p v-for="h in panel.history" :key="h.reconciliation_id">确认记录 #{{h.reconciliation_id}}　{{time(h.confirmed_at)}}</p>
      <p>按账单确认月份统计，仅包含开单时属于本车队的车辆。</p>
      <div class="bill-list">
        <div v-for="row in panel.items" :key="row.order_id" class="ticket">
          <strong>{{displayName('station',row.station_name)}}</strong>
          <p>订单 {{row.order_id}}　车辆 {{row.vehicle_id}}　{{row.total_kwh}} kWh</p>
          <p>应付 ¥{{money(row.payable_amount)}}　已付 ¥{{money(row.paid_amount)}}</p>
          <p>退款 ¥{{money(row.refund_amount)}}　<strong>净支付 ¥{{money(row.net_paid_amount)}}</strong></p>
        </div>
        <p v-if="!panel.items.length">本月暂无已确认订单。</p>
      </div>
      <el-table empty-text="本月暂无已确认订单，可切换月份查询" class="bill-table" :data="panel.items">
        <el-table-column prop="order_id" label="订单编号"/><el-table-column prop="vehicle_id" label="车辆编号"/>
        <el-table-column label="场站" min-width="160"><template #default="{row}">{{displayName('station',row.station_name)}}</template></el-table-column><el-table-column prop="total_kwh" label="电量 kWh"/>
        <el-table-column prop="payable_amount" label="应付（元）"/><el-table-column prop="paid_amount" label="已付（元）"/>
        <el-table-column prop="refund_amount" label="退款（元）"/><el-table-column prop="net_paid_amount" label="净支付（元）"/>
      </el-table>
      <el-pagination v-model:current-page="page" :page-size="20" :total="Number(panel.summary.order_count)" layout="prev,pager,next"/>
    </el-tab-pane>
    <el-tab-pane label="额度与价格" name="price">
      <p>请在上方选择月份。额度从所选月 1 日生效，不能追溯设置或重复设置。</p>
      <el-form class="business-form" label-position="top" @submit.prevent="setQuota" @input="quotaIssue=''" :disabled="!!panel.quota||month+'-01'<today()">
        <el-form-item required label="月额度（元）" :error="quotaIssue.includes('额度')?quotaIssue:''"><el-input v-model.trim="limit" inputmode="decimal" maxlength="15" placeholder="车队月额度（元）"/></el-form-item>
        <el-form-item required label="设置原因" :error="quotaIssue.includes('原因')?quotaIssue:''"><el-input v-model.trim="reason" maxlength="255" placeholder="设置原因"/></el-form-item>
        <div class="full flow-toolbar"><el-button type="primary" native-type="submit">设置月额度</el-button>
          <span v-if="panel.quota">本月已设置额度</span><span v-else-if="month+'-01'<today()">请选择尚未开始的月份</span>
        </div>
      </el-form>
      <p>专属价格由平台审核，处理意见可在服务记录查看。</p>
      <div class="line"><el-input type="textarea" maxlength="500" v-model="price" placeholder="请说明期望价格、适用场站及期限"/>
        <el-button :disabled="!price.trim()" @click="act('price',{content:price}).then(ok=>{if(ok)price=''})">申请专属价格</el-button></div>
    </el-tab-pane>
  </el-tabs>
</template>
</template>

<style scoped>
.bill-list{display:none}
@media(max-width:760px){
  .bill-table{display:none}
  .bill-list{display:block;overflow-wrap:anywhere}
}
</style>
