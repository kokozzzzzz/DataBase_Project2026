<script setup lang="ts">
import {ref,inject,watch} from 'vue'
import {get,money,time,type Row} from '../api'
import {monthRange,today} from '../capabilities'
import {displayName,fieldName} from '../settlementLabels'
import {statusLabel} from '../status'
import LiveForm from './LiveForm.vue'
const user=inject<{value:Row}>('operator')!.value
const visible=ref(false),busy=ref(false),error=ref(''),tab=ref('orders')
const options=ref<Row[]>([]),fleet=ref(''),month=ref(today().slice(0,7)),page=ref(1),data=ref<Row>()
const form=ref<InstanceType<typeof LiveForm>>()
let seq=0
async function open(){
 visible.value=true;error.value='';busy.value=true;data.value=undefined
 try{
  options.value=(await get('/d-operations/member-options')).fleets
  if(!fleet.value&&options.value.length)fleet.value=options.value[0].fleet_id
  else await load()
 }catch(e){busy.value=false;error.value=(e as Error).message}
}
async function load(){
 const n=++seq
 data.value=undefined;error.value=''
 if(!fleet.value||!visible.value||(!month.value&&tab.value==='orders')){busy.value=false;return}
 busy.value=true
 try{
  const res=await get('/d-operations/fleets/'+fleet.value+'/'+tab.value,{
    ...(tab.value==='orders'?monthRange(month.value):{}),page:page.value,page_size:10
  })
  if(n===seq)data.value=res
 }catch(e){if(n===seq)error.value=(e as Error).message}
 finally{if(n===seq)busy.value=false}
}
watch([tab,fleet,month],()=>{page.value=1;void load()})
function move(delta:number){page.value+=delta;void load()}
</script>
<template>
 <el-button @click="open">车队月账</el-button>
 <LiveForm ref="form" group="campaigns" :role="user.role" inline @changed="load"/>
 <el-drawer v-model="visible" title="车队月账与用车人" size="min(980px,100vw)">
  <div class="flow-toolbar">
   <el-select filterable v-model="fleet" placeholder="选择车队" no-data-text="暂无可用车队">
    <el-option v-for="f in options" :key="f.fleet_id" :value="f.fleet_id" :label="displayName('fleet',f.fleet_name,f)+'，'+f.enterprise_name+' #'+f.fleet_id"/>
   </el-select>
   <el-input v-if="tab==='orders'" v-model="month" type="month" aria-label="账单月份"/>
   <el-button :loading="busy" @click="load">刷新</el-button>
   <el-button v-if="['ADMIN','MEMBERSHIP'].includes(user.role)" :disabled="!fleet" type="primary" @click="form?.open('fleet.limit',{fleet_id:fleet})">设置月额度</el-button>
  </div>
  <el-radio-group v-model="tab"><el-radio-button value="orders">月结订单</el-radio-button><el-radio-button value="drivers">当前用车人</el-radio-button></el-radio-group>
  <el-alert v-if="error" :title="error" :closable="false" type="error"/>
  <el-skeleton v-else-if="busy" animated :rows="5"/>
  <template v-else-if="data">
   <template v-if="tab==='orders'">
    <div class="flow-stats">
     <span>已确认订单<b>{{data.total}} 笔</b></span><span>优惠后应付<b>¥ {{money(data.summary.payable_amount)}}</b></span>
     <span>成功支付<b>¥ {{money(data.summary.paid_amount)}}</b></span><span>累计退款<b>¥ {{money(data.summary.refund_amount)}}</b></span>
     <span>净实收<b>¥ {{money(data.summary.net_paid_amount)}}</b></span>
    </div>
    <p>已用额度 ¥ {{money(data.used_amount)}}，{{data.remaining_amount==null?'本月无匹配额度':'剩余额度 ¥ '+money(data.remaining_amount)}}</p>
    <el-alert v-if="data.remaining_amount!=null&&Number(data.remaining_amount)<=0" title="额度已耗尽，后续开单可能被拒绝。额度不限制本单最终金额。" type="warning" :closable="false"/>
    <el-alert v-if="Number(data.unconfirmed_started_count)>0" :title="'另有 '+data.unconfirmed_started_count+' 笔当月开始、已出账但缺少确认时间的订单，未纳入上述合计。'" type="warning" :closable="false"/>
    <p class="table-note">按订单开始时的车辆归属和账单确认时间归集，截止日不计入。</p>
    <el-table :data="data.items" empty-text="本月没有已确认订单">
     <el-table-column prop="order_id" label="订单编号" min-width="106"/>
     <el-table-column prop="vehicle_id" label="车辆编号" min-width="100"/>
     <el-table-column label="场站" min-width="140"><template #default="{row}">{{displayName('station',row.station_name,row)}}</template></el-table-column>
     <el-table-column label="确认时间" min-width="160"><template #default="{row}">{{time(row.confirmed_at)}}</template></el-table-column>
     <el-table-column prop="payable_amount" label="应付" min-width="85"/>
     <el-table-column prop="refund_amount" label="退款" min-width="85"/>
     <el-table-column prop="net_paid_amount" label="净实收" min-width="85"/>
    </el-table>
   </template>
   <template v-else>
    <p class="table-note">按当前有效车辆关联用户，不代表独立司机授权。</p>
    <el-table :data="data.items" empty-text="暂无当前用车人">
     <el-table-column prop="user_id" label="用户编号" min-width="110"/><el-table-column prop="vehicle_id" label="车辆编号" min-width="110"/>
     <el-table-column prop="model" :formatter="(row:Row)=>fieldName(row,'model')" label="车型" min-width="120"/>
     <el-table-column label="实名状态" min-width="105"><template #default="{row}">{{statusLabel(row.real_name_status)}}</template></el-table-column>
     <el-table-column label="入队时间" min-width="170"><template #default="{row}">{{time(row.joined_at)}}</template></el-table-column>
    </el-table>
   </template>
   <div class="flow-toolbar"><el-button :disabled="page===1" @click="move(-1)">上一页</el-button>第 {{page}} 页
    <el-button :disabled="tab==='orders'?page*10>=Number(data.total):data.items.length<10" @click="move(1)">下一页</el-button></div>
  </template>
 </el-drawer>
</template>
