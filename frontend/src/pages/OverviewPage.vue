<script setup lang="ts">
import {computed,onMounted,ref} from 'vue'
import {ArrowRight,TrendCharts,Lightning,Coin,OfficeBuilding,Warning,DocumentChecked} from '@element-plus/icons-vue'
import {get,money,number,time,type Row} from '../api'
import {useRefresh} from '../composables'
import ChartView from '../components/ChartView.vue'
import StatusBadge from '../components/StatusBadge.vue'
const data=ref<Row>();const loading=ref(true);const error=ref('');const month=ref('')
async function load(){loading.value=true;error.value='';try{const value=await get('/overview',{month:month.value});data.value=value;month.value=value.month}catch(e){error.value=(e as Error).message}finally{loading.value=false}}
onMounted(load);useRefresh(load)
const cards=computed(()=>data.value?[
  {title:'成功支付额',value:money(data.value.money.paid),unit:'元',note:`本月 ${number(data.value.money.payments)} 笔成功支付`,icon:Coin,tone:'mint'},
  {title:'出账充电量',value:number(data.value.energy.kwh,3),unit:'kWh',note:`本月 ${number(data.value.energy.orders)} 笔已出账订单`,icon:Lightning,tone:'blue'},
  {title:'运营场站',value:number(data.value.totals.stations),unit:'座',note:`共 ${number(data.value.totals.guns)} 把充电枪`,icon:OfficeBuilding,tone:'purple'},
  {title:'进行中订单',value:number(data.value.totals.active_orders),unit:'笔',note:'当前尚未结束的充电订单',icon:TrendCharts,tone:'amber'},
]:[])
const line=computed(()=>({color:['#258b72'],tooltip:{trigger:'axis',valueFormatter:(v:unknown)=>'¥ '+money(v)},grid:{left:16,right:18,bottom:12,top:24,containLabel:true},xAxis:{type:'category',boundaryGap:false,data:data.value?.trend.map((r:Row)=>r.day.slice(5))||[],axisLine:{lineStyle:{color:'#e9eeec'}},axisTick:{show:false},axisLabel:{color:'#87928c',interval:5}},yAxis:{type:'value',axisLabel:{color:'#87928c'},splitLine:{lineStyle:{color:'#eef2ef',type:'dashed'}}},series:[{type:'line',smooth:.25,symbol:'circle',symbolSize:5,showSymbol:false,lineStyle:{width:3},areaStyle:{color:{type:'linear',x:0,y:0,x2:0,y2:1,colorStops:[{offset:0,color:'rgba(37,139,114,.17)'},{offset:1,color:'rgba(37,139,114,.01)'}]}},data:data.value?.trend.map((r:Row)=>Number(r.amount))||[]}]}))
const names:Record<string,string>={READY:'可用',OCCUPIED:'充电中',FAULT:'故障',OFFLINE:'离线',DISABLED:'已禁用',CLOSED:'未开放',OUTAGE:'计划停运'}
const colors:Record<string,string>={READY:'#2b967c',OCCUPIED:'#7598d5',FAULT:'#e47a72',OFFLINE:'#bdc9c4',DISABLED:'#8d9299',CLOSED:'#e6c18c',OUTAGE:'#b6a3d7'}
const ring=computed(()=>({tooltip:{trigger:'item',formatter:'{b}：{c} 把'},series:[{type:'pie',radius:['66%','84%'],center:['50%','50%'],avoidLabelOverlap:true,label:{show:false},itemStyle:{borderColor:'#fff',borderWidth:4,borderRadius:6},data:(data.value?.device_states||[]).map((r:Row)=>({name:names[r.status]||r.status,value:r.count,itemStyle:{color:colors[r.status]||'#bccbc3'}}))}]}))
</script>
<template>
  <div class="page-heading"><div><div class="eyebrow">OPERATION OVERVIEW</div><h1>运营概览</h1><p>从充电现场到资金流转，掌握每一环的运营状态。</p></div><el-date-picker v-model="month" type="month" value-format="YYYY-MM" format="YYYY年MM月" :clearable="false" placeholder="选择月份" @change="load" aria-label="统计月份"/></div>
  <el-alert v-if="error" :title="error" type="error" show-icon :closable="false"><el-button size="small" @click="load">重新加载</el-button></el-alert>
  <el-skeleton v-if="loading&&!data" :rows="12" animated class="panel"/>
  <template v-if="data">
    <section class="overview-banner"><div><span class="banner-kicker"><i></i> 运营脉搏</span><h2>每一次连接，都有清晰的答案。</h2><p>设备可用、交易可查、异常可追溯。把复杂的运营，放在同一个工作台。</p><router-link to="/stations">查看场站网络 <el-icon><ArrowRight/></el-icon></router-link></div><div class="banner-illustration" aria-hidden="true"><div class="orbit orbit-a"></div><div class="orbit orbit-b"></div><div class="charger-unit"><span class="charger-light"></span><div class="charger-screen"><svg viewBox="0 0 24 32"><path d="M14 1 2 18h9L9 31l13-19h-9Z" fill="currentColor"/></svg></div><span class="charger-port"></span><small>CHARGEFLOW</small></div><div class="charger-cable"></div><span class="floating-tag"><i></i> 每一度电，有迹可循</span></div></section>
    <div class="kpi-grid"><article v-for="card in cards" :key="card.title" class="kpi-card"><div class="kpi-top"><span>{{card.title}}</span><span class="kpi-icon" :class="card.tone"><el-icon><component :is="card.icon"/></el-icon></span></div><div class="kpi-number">{{card.value}}<small>{{card.unit}}</small></div><p>{{card.note}}</p></article></div>
    <div class="dashboard-grid"><section class="panel revenue-panel"><div class="panel-title"><div><h3>支付趋势</h3><p>按支付发生日汇总成功支付金额，不含失败流水</p></div><span class="subtle-pill">{{month}}</span></div><ChartView :options="line" height="260px"/></section>
      <section class="panel"><div class="panel-title"><div><h3>充电枪状态</h3><p>当前状态，结合场站营业与停运计划</p></div><router-link to="/stations" class="text-link">查看 <el-icon><ArrowRight/></el-icon></router-link></div><div class="donut-container"><ChartView :options="ring" height="185px"/><div class="donut-center"><b>{{data.totals.guns}}</b><span>充电枪总数</span></div></div><div class="device-legend"><div v-for="item in data.device_states" :key="item.status"><span><i :style="{background:colors[item.status]||'#bccbc3'}"></i>{{names[item.status]||item.status}}</span><b>{{item.count}}</b></div></div></section>
    </div>
    <div class="dashboard-bottom"><section class="panel"><div class="panel-title"><div><h3>近期订单</h3><p>查看充电、计费和资金流转</p></div><router-link to="/orders" class="text-link">全部订单 <el-icon><ArrowRight/></el-icon></router-link></div><el-table :data="data.recent_orders" style="width:100%"><el-table-column label="订单编号" width="110"><template #default="{row}"><router-link :to="{path:'/orders',query:{order:String(row.order_id)}}" class="table-link">#{{row.order_id}}</router-link></template></el-table-column><el-table-column prop="station_name" label="场站" min-width="160" show-overflow-tooltip/><el-table-column label="应付金额" width="115" align="right"><template #default="{row}">¥ {{money(row.payable)}}</template></el-table-column><el-table-column label="状态" width="110"><template #default="{row}"><StatusBadge :value="row.status"/></template></el-table-column></el-table></section>
      <section class="panel attention-panel"><div class="panel-title"><div><h3>运营关注</h3><p>从异常出发，找到下一步</p></div></div><router-link to="/operations" class="attention-row"><span class="attention-icon amber"><el-icon><Warning/></el-icon></span><span><b>待处理告警</b><small>开放或已受理的设备告警</small></span><strong>{{data.totals.open_alarms}}</strong><el-icon><ArrowRight/></el-icon></router-link><router-link to="/settlements" class="attention-row"><span class="attention-icon blue"><el-icon><DocumentChecked/></el-icon></span><span><b>待解决对账差异</b><small>核对订单与账期结算</small></span><strong>{{data.totals.unresolved_differences}}</strong><el-icon><ArrowRight/></el-icon></router-link><p class="update-note">数据读取时间：{{time(data.server_time)}}</p></section>
    </div>
  </template>
</template>
