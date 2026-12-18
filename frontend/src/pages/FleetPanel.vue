<script setup lang="ts">
import {ref,watch} from 'vue'
import {get,money,time,type Row} from '../api'
const props=defineProps<{data:Row;send:(b:Row,msg?:string)=>Promise<boolean>}>()
const id=ref(props.data.fleets[0]?.fleet_id), month=ref(new Intl.DateTimeFormat('sv-SE',{year:'numeric',month:'2-digit',timeZone:'Asia/Shanghai'}).format(new Date()))
const panel=ref<Row>(), err=ref(''), selected=ref<string[]>([]), page=ref(1)
const price=ref(''),limit=ref(''),reason=ref('')
let serial=0
async function refresh(){
  const n=++serial
  panel.value=undefined;selected.value=[];err.value=''
  if(!id.value||!month.value)return
  try{
    const result=await get('/portal/fleet/'+id.value,{month:month.value,page:page.value})
    if(n===serial)panel.value=result
  }catch(e){if(n===serial)err.value=(e as Error).message}
}
watch([id,month],()=>{page.value=1;price.value='';limit.value='';reason.value=''})
watch([()=>props.data,id,month,page],refresh,{immediate:true})
function act(action:string,args:Row,msg?:string){
  return props.send({action,fleet_id:id.value,...args},msg)
}
</script>
<template>
<h3>{{data.profile.enterprise_name}}</h3>
<el-empty v-if="!data.fleets.length" description="暂无有效车队，请联系平台登记"/>
<div v-else class="line">
  <el-select v-model="id"><el-option v-for="r in data.fleets" :key="r.fleet_id" :value="r.fleet_id" :label="r.fleet_name+' #'+r.fleet_id"/></el-select>
  <el-date-picker v-model="month" :clearable="false" type="month" value-format="YYYY-MM"/>
</div>
<el-alert v-if="err" type="error" :title="err"/>
<template v-if="panel">
  <div class="summary">
    {{month}}　已确认 {{panel.summary.order_count}} 单　{{panel.summary.total_kwh}} kWh　应付 ¥{{money(panel.summary.payable_amount)}}　支付 ¥{{money(panel.summary.paid_amount)}}　退款 ¥{{money(panel.summary.refund_amount)}}　净支付 ¥{{money(panel.summary.net_paid_amount)}}
    <br>{{panel.quota?'月额度 ¥'+money(panel.quota.quota_limit)+'　剩余 ¥'+money(panel.quota.remaining_value):'当月尚未设置金额额度'}}
  </div>
  <el-tabs>
    <el-tab-pane label="车辆与用车人">
      <div v-for="a in panel.pending" :key="a.application_id" class="line">
        车主 #{{a.user_id}} 申请加入车辆 #{{a.vehicle_id}}　{{time(a.applied_at)}}
        <el-button @click="act('accept',{application_id:a.application_id},'确认该车主和车辆属于本车队？')">同意入队</el-button>
        <el-button @click="act('reject',{application_id:a.application_id},'确认拒绝此申请？')">拒绝</el-button>
      </div>
      <div class="line"><el-button type="primary" :disabled="!selected.length" @click="act('issue',{assignments:selected},'确认为所选 '+selected.length+' 辆车开卡？')">批量开卡</el-button>
        <el-button :disabled="!selected.length" @click="act('disable',{assignments:selected},'停卡后所选车辆无法新开充电订单，确认停卡？')">批量停卡</el-button>
        <span>已选 {{selected.length}} / 100</span></div>
      <el-table :data="panel.drivers" @selection-change="(rows:Row[])=>selected=rows.map(r=>r.fleet_vehicle_id)">
        <el-table-column type="selection"/><el-table-column prop="vehicle_id" label="车辆编号" width="110"/>
        <el-table-column prop="user_id" label="用车人编号" width="120"/>
        <el-table-column label="车辆" min-width="140"><template #default="{row}">{{row.model}} {{row.plate}}</template></el-table-column>
        <el-table-column label="企业卡" min-width="200"><template #default="{row}">{{row.card_disabled_at?'已停卡':row.card_no||'未开卡'}}</template></el-table-column>
        <el-table-column width="110"><template #default="{row}"><el-button link type="danger" @click="act('remove',{fleet_vehicle_id:row.fleet_vehicle_id},'确认将车辆 #'+row.vehicle_id+' 移出车队并停卡？')">移出车队</el-button></template></el-table-column>
      </el-table>
    </el-tab-pane>
    <el-tab-pane label="月结对账">
      <p v-if="!panel.closed">当前账期尚未结束，次月起可确认月账。</p>
      <p v-else-if="panel.history.some((h:Row)=>h.summary_hash===panel?.summary_hash)">本期金额已确认</p>
      <el-button v-else-if="Number(panel.summary.order_count)" type="primary"
        @click="act('reconcile',{month,summary_hash:panel.summary_hash},'确认 '+month+' 的账单汇总？本次仅记录对账结果，不转账。')">确认月账</el-button>
      <p v-for="h in panel.history" :key="h.reconciliation_id">确认记录 #{{h.reconciliation_id}}　{{time(h.confirmed_at)}}</p>
      <p>按账单确认月份统计，仅包含开单时属于本车队的车辆。</p>
      <el-table :data="panel.items">
        <el-table-column prop="order_id" label="订单编号"/><el-table-column prop="vehicle_id" label="车辆编号"/>
        <el-table-column prop="station_name" label="场站" min-width="160"/><el-table-column prop="total_kwh" label="电量 kWh"/>
        <el-table-column prop="payable_amount" label="应付（元）"/><el-table-column prop="paid_amount" label="已付（元）"/>
        <el-table-column prop="refund_amount" label="退款（元）"/><el-table-column prop="net_paid_amount" label="净支付（元）"/>
      </el-table>
      <el-pagination v-model:current-page="page" :page-size="20" :total="Number(panel.summary.order_count)" layout="prev,pager,next"/>
    </el-tab-pane>
    <el-tab-pane label="额度与价格">
      <p>请在上方选择月份。额度从所选月 1 日生效，不能追溯设置或重复设置。</p>
      <div class="line"><el-input v-model="limit" placeholder="车队月额度（元）"/><el-input v-model="reason" placeholder="设置原因"/>
        <el-button type="primary" :disabled="!!panel.quota" @click="act('limit',{effective_from:month+'-01',limit_amount:limit,reason},'确认设置 '+month+' 月额度 '+limit+' 元？')">设置月额度</el-button></div>
      <p>专属价格由平台审核，处理意见可在服务记录查看。</p>
      <div class="line"><el-input type="textarea" maxlength="500" v-model="price" placeholder="请说明期望价格、适用场站及期限"/>
        <el-button @click="act('price',{content:price}).then(ok=>{if(ok)price=''})">申请专属价格</el-button></div>
    </el-tab-pane>
  </el-tabs>
</template>
</template>
