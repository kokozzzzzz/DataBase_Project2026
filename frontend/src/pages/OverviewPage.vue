<script setup lang="ts">
import {computed,onMounted,ref} from 'vue'
import {ArrowRight,Warning,DocumentChecked} from '@element-plus/icons-vue'
import {displayName} from '../settlementLabels'
import {get,money,number,time,type Row} from '../api'
import {useRefresh} from '../composables'
import ChartView from '../components/ChartView.vue'
import StatusBadge from '../components/StatusBadge.vue'
const data=ref<Row>();const loading=ref(true);const error=ref('');const month=ref<string>(import.meta.env.VITE_SCREENSHOT_MONTH || '')
async function load(){loading.value=true;error.value='';try{const value=await get('/overview',{month:month.value});data.value=value;month.value=value.month}catch(e){error.value=(e as Error).message}finally{loading.value=false}}
onMounted(load);useRefresh(load)
const cards=computed(()=>data.value?[
  {title:'成功支付金额',value:money(data.value.money.paid),unit:'元',note:number(data.value.money.payments)+' 笔支付'},
  {title:'出账电量',value:number(data.value.energy.kwh,3),unit:'千瓦时',note:number(data.value.energy.orders)+' 笔出账订单'},
  {title:'运营场站',value:number(data.value.totals.stations),unit:'座',note:number(data.value.totals.guns)+' 把充电枪'},
  {title:'进行中订单',value:number(data.value.totals.active_orders),unit:'笔',note:'当前未结束'},
]:[])
const highest=computed(()=>Math.max(1,...(data.value?.top_stations||[]).map((x:Row)=>Number(x.net_received))))
const line=computed(()=>({animation:false,color:['#09845e'],tooltip:{trigger:'axis',valueFormatter:(v:unknown)=>'¥ '+money(v)},grid:{left:16,right:18,bottom:12,top:24,containLabel:true},xAxis:{type:'category',boundaryGap:false,data:data.value?.trend.map((r:Row)=>Number(r.day.slice(-2))+'日')||[],axisLine:{lineStyle:{color:'#e9eeec'}},axisTick:{show:false},axisLabel:{color:'#597169',hideOverlap:true}},yAxis:{type:'value',axisLabel:{color:'#597169'},splitLine:{lineStyle:{color:'#eef2ef',type:'dashed'}}},series:[{type:'line',smooth:false,symbol:'none',showSymbol:false,lineStyle:{width:3},areaStyle:{color:{type:'linear',x:0,y:0,x2:0,y2:1,colorStops:[{offset:0,color:'rgba(37,139,114,.17)'},{offset:1,color:'rgba(37,139,114,.01)'}]}},data:data.value?.trend.map((r:Row)=>Number(r.amount))||[]}]}))
const names:Record<string,string>={READY:'可用',OCCUPIED:'充电中',FAULT:'故障',OFFLINE:'离线',DISABLED:'已禁用',CLOSED:'未开放',OUTAGE:'计划停运'}
const ready=computed(()=>Number(data.value?.device_states.find((item:Row)=>item.status==='READY')?.count??0))
const ratio=computed(()=>data.value?.totals.guns?Math.min(100,ready.value/Number(data.value.totals.guns)*100):0)
</script>
<template>
  <div class="page-heading"><div><h1>运营概览</h1><p>支付和电量按月统计，场站和订单显示当前数据。</p></div><el-date-picker v-model="month" type="month" value-format="YYYY-MM" format="YYYY年MM月" :clearable="false" placeholder="选择月份" @change="load" aria-label="统计月份"/></div>
  <el-alert v-if="error" :title="error" type="error" show-icon :closable="false"><el-button size="small" @click="load">重新加载</el-button></el-alert>
  <el-skeleton v-if="loading&&!data" :rows="12" animated class="panel"/>
  <template v-if="data">
    <section class="kpi-grid" aria-label="运营指标">
      <article v-for="card in cards" :key="card.title" class="kpi-card">
        <div class="kpi-top">{{card.title}}</div>
        <div class="kpi-number">{{card.value}}<small>{{card.unit}}</small></div>
        <p>{{card.note}}</p>
      </article>
    </section>
    <div class="dashboard-grid">
      <section class="panel revenue-panel">
        <div class="panel-title"><h3>每日支付金额</h3><span>人民币（元）</span></div>
        <ChartView :options="line" height="225px" aria-label="按日期统计成功支付金额"/>
      </section>
      <section class="panel availability">
        <div class="panel-title"><h3>充电枪状态</h3><router-link to="/stations" class="text-link">查看场站</router-link></div>
        <div class="ready-value"><span>可用率</span><b>{{Number(data.totals.guns)?number(ratio,1)+'%':'—'}}</b><span>共 {{data.totals.guns}} 把</span></div>
        <div class="charge-gauge" aria-hidden="true"><div :style="{width:ratio+'%'}"></div></div>
        <dl v-if="data.device_states.length" class="device-list" :class="{compact:data.device_states.length<=2}">
          <div v-for="item in data.device_states" :key="item.status">
            <dt>{{names[item.status]||item.status}}</dt><dd>{{item.count}} 把</dd>
          </div>
        </dl>
        <p v-else class="table-note">暂无充电枪状态记录</p>
      </section>
    </div>
    <div class="dashboard-bottom"><section class="panel"><div class="panel-title"><div><h3>近期订单</h3></div><router-link to="/orders" class="text-link">全部订单</router-link></div><el-table :data="data.recent_orders" style="width:100%"><el-table-column label="订单编号" width="110"><template #default="{row}"><router-link :to="{path:'/orders',query:{order:String(row.order_id)}}" class="table-link">#{{row.order_id}}</router-link></template></el-table-column><el-table-column label="场站" min-width="140" show-overflow-tooltip><template #default="{row}">{{displayName('station',row.station_name,row)}}</template></el-table-column><el-table-column label="应付金额" width="115" align="right"><template #default="{row}">¥ {{money(row.payable)}}</template></el-table-column><el-table-column label="状态" width="110"><template #default="{row}"><StatusBadge :value="row.status"/></template></el-table-column></el-table></section>
      <section class="panel attention-panel"><div class="panel-title"><div><h3>待处理事项</h3></div></div><router-link to="/operations" class="attention-row"><span class="attention-icon amber"><el-icon><Warning/></el-icon></span><span><b>待处理告警</b><small>开放或已受理的设备告警</small></span><strong>{{data.totals.open_alarms}}</strong><el-icon><ArrowRight/></el-icon></router-link><router-link to="/settlements" class="attention-row"><span class="attention-icon blue"><el-icon><DocumentChecked/></el-icon></span><span><b>待解决对账差异</b><small>核对订单与账期结算</small></span><strong>{{data.totals.unresolved_differences}}</strong><el-icon><ArrowRight/></el-icon></router-link><p class="update-note">更新于 {{time(data.server_time)}}</p></section>
    </div>
    <section class="panel station-ranking">
      <div class="panel-title"><div><h3>场站净实收排行</h3><p>按所选月份结束的已出账订单统计前五名</p></div><router-link to="/stations" class="text-link">场站设施</router-link></div>
      <el-table :data="data.top_stations" empty-text="本月暂无已出账订单">
        <el-table-column type="index" label="排名" width="68"/>
        <el-table-column label="场站" min-width="155"><template #default="{row}">{{displayName('station',row.station_name,row)}}</template></el-table-column>
        <el-table-column prop="orders" label="订单数" min-width="85"/>
        <el-table-column label="充电量 (kWh)" min-width="125"><template #default="{row}">{{number(row.kwh,3)}}</template></el-table-column>
        <el-table-column label="净实收 (元)" min-width="154"><template #default="{row}">{{money(row.net_received)}}<el-progress :show-text="false" :percentage="Math.max(0,100*Number(row.net_received)/highest)" :stroke-width="4" color="#288b72"/></template></el-table-column>
      </el-table>
    </section>
  </template>
</template>
