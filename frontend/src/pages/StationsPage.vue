<script setup lang="ts">
import {onMounted,ref} from 'vue'
import {Search,Location,Lightning,ArrowRight,Refresh} from '@element-plus/icons-vue'
import {stationAddress,displayName,fieldName} from '../settlementLabels'
import {get,number,money,time,type Row,type PageResult} from '../api'
import {useRefresh} from '../composables'
import StatusBadge from '../components/StatusBadge.vue'
import FacilitiesManager from '../components/FacilitiesManager.vue'
import TariffManager from '../components/TariffManager.vue'
const data=ref<PageResult>({items:[],total:0,page:1,page_size:9});const loading=ref(false);const error=ref('');const q=ref('');const status=ref('');const page=ref(1)
const detail=ref<Row>();const drawer=ref(false);const detailLoading=ref(false);const detailError=ref('')
let requestNumber=0
const applied=ref('')
async function load(){
  const request=++requestNumber
  loading.value=true
  error.value=''
  try{
    const result=await get<PageResult>('/stations',{q:applied.value,status:status.value,page:page.value,page_size:9})
    if(request!==requestNumber)return
    const lastPage=Math.max(1,Math.ceil(result.total/9))
    if(page.value>lastPage){
      page.value=lastPage
      await load()
      return
    }
    data.value=result
  }catch(e){
    if(request===requestNumber){
      error.value=(e as Error).message
      data.value={items:[],total:0,page:page.value,page_size:9}
    }
  }
  finally{if(request===requestNumber)loading.value=false}
}
function search(){applied.value=q.value.trim();page.value=1;load()}
async function open(id:unknown){drawer.value=true;detail.value=undefined;detailLoading.value=true;detailError.value='';try{detail.value=await get('/stations/'+id)}catch(e){detailError.value=(e as Error).message}finally{detailLoading.value=false}}
function minutes(value:number){return `${Math.floor(value/60).toString().padStart(2,'0')}:${(value%60).toString().padStart(2,'0')}`}
onMounted(load);useRefresh(load)
</script>
<template>
  <div class="page-heading"><div><h1>场站设施</h1><p>查看场站营业时间、充电枪可用情况和停运计划。</p></div><div class="action-strip"><FacilitiesManager @changed="load"/><TariffManager/></div></div>
  <div class="filter-bar panel"><el-input v-model="q" placeholder="搜索场站、地址或运营商" clearable :prefix-icon="Search" @keyup.enter="search" @clear="search" aria-label="搜索场站"/><el-select v-model="status" placeholder="全部场站状态" clearable @change="search" aria-label="场站状态"><el-option label="开放" value="OPEN"/><el-option label="关闭" value="CLOSED"/></el-select><el-button type="primary" @click="search">查询场站</el-button><el-button :icon="Refresh" @click="q='';status='';search()">重置</el-button><span class="filter-summary">共 {{number(data.total)}} 座场站</span></div>
  <el-alert v-if="error" :title="error" type="error" :closable="false" show-icon><el-button size="small" @click="load">重试</el-button></el-alert>
  <el-skeleton v-if="loading&&!data.items.length" :rows="10" animated class="panel"/>
  <div v-else class="station-grid" v-loading="loading"><article v-for="station in data.items" :key="station.station_id" class="station-card"><div class="station-card-top"><h3 :title="displayName('station',station.name,station)">{{displayName('station',station.name,station)}}</h3><span class="status-badge" :class="station.status==='OPEN'?'green':'gray'">{{station.status==='OPEN'?'开放':'关闭'}}</span></div><p class="station-operator">{{displayName('operator',station.operator_name,station)}}</p><p class="station-address"><el-icon><Location/></el-icon><span>{{stationAddress(station)}}</span></p><div class="station-metrics"><div><b>{{station.pile_count}}</b><span>充电桩</span></div><div><b>{{station.gun_count}}</b><span>充电枪</span></div><div><b class="green-text">{{station.ready_count}}</b><span>当前可用</span></div></div><div class="station-capacity"><div class="capacity-track"><span :style="{width:(station.gun_count?station.ready_count/station.gun_count*100:0)+'%'}"></span></div><span>{{station.gun_count?Math.round(station.ready_count/station.gun_count*100):0}}% 可用</span></div><div class="station-card-bottom"><span>营业 {{minutes(station.opens_minute)}}—{{minutes(station.closes_minute)}}</span><button class="text-link" @click="open(station.station_id)">查看设施 <el-icon><ArrowRight/></el-icon></button></div></article></div>
  <el-empty v-if="!loading&&!error&&!data.items.length" description="没有匹配的场站，试试其他关键词"/>
  <div class="pagination-bar"><span>设施可用性已结合营业时间与停运计划</span><el-pagination v-model:current-page="page" :page-size="9" :total="data.total" layout="prev, pager, next" @current-change="load" background/></div>
  <el-drawer v-model="drawer" title="场站设施详情" size="min(780px, 100vw)"><el-skeleton v-if="detailLoading" :rows="12" animated/><el-alert v-if="detailError" :title="detailError" type="error" :closable="false"/>
    <template v-if="detail"><div class="detail-heading"><span class="detail-id">场站编号 {{detail.station.station_id}}</span><h2>{{displayName('station',detail.station.name,detail.station)}}</h2><p>{{stationAddress(detail.station)}}</p></div><el-descriptions :column="2" border><el-descriptions-item label="运营商">{{displayName('operator',detail.station.operator_name,detail.station)}}</el-descriptions-item><el-descriptions-item label="停车费">¥ {{money(detail.station.parking_fee_hour)}} / 小时</el-descriptions-item><el-descriptions-item label="经度">{{detail.station.longitude}}</el-descriptions-item><el-descriptions-item label="纬度">{{detail.station.latitude}}</el-descriptions-item></el-descriptions><h3 class="section-title">充电设施 <small><template v-if="detail.station.space_count!=null">{{detail.station.space_count}} 个车位，</template>{{detail.guns.length}} 把充电枪</small></h3><div class="gun-list"><div v-for="gun in detail.guns" :key="gun.gun_id" class="gun-row"><span class="gun-symbol"><el-icon><Lightning/></el-icon></span><div><b>{{gun.serial_no}} / {{gun.gun_no}}号枪</b><span>{{gun.gun_type==='DC'?'直流快充':'交流充电'}}，{{fieldName(gun,'model')}}</span></div><StatusBadge :value="gun.device_availability"/></div></div><h3 class="section-title">停运计划</h3><el-table :data="detail.outages" empty-text="暂无停运计划"><el-table-column prop="reason" label="原因" min-width="160"/><el-table-column label="开始时间" width="170"><template #default="{row}">{{time(row.starts_at)}}</template></el-table-column><el-table-column label="状态" width="110"><template #default="{row}"><StatusBadge :value="row.status"/></template></el-table-column></el-table></template>
  </el-drawer>
</template>
