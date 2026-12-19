<script setup lang="ts">
import {outageErrors} from '../serviceRules'
import {statusLabel} from '../status'
import {displayName} from '../settlementLabels'
import {ref,computed} from 'vue'
import {get,post,time,type Row} from '../api'
import {ElMessage,ElMessageBox} from 'element-plus'
const props=defineProps<{stations:Row[];guns:Row[];piles:Row[];csrf:string}>()
const issues=ref<Row>({}),loading=ref(false),page=ref(1),filter=ref('')
const station=ref(''),data=ref<Row>({}),draft=ref<Row>({}),error=ref(''),busy=ref(false)
const plans=computed<Row[]>(()=>(data.value.plans||[]).filter((r:Row)=>!filter.value||filter.value===r.status))
const siteRow=computed(()=>props.stations.find(s=>s.station_id===station.value))
const site=computed(()=>displayName('station',siteRow.value?.name,siteRow.value))
function gunName(id:unknown){
  if(!id)return '全站'
  const g=data.value.guns?.find((row:Row)=>row.gun_id===id)
  if(!g)return '枪编号 '+id
  const current=props.guns.find(x=>x.gun_id===id)
  const pile=props.piles.find(x=>x.pile_id===current?.pile_id)
  const state=current?'枪'+statusLabel(current.status):'枪状态待查'
  return g.serial_no+' / '+g.gun_no+' 号枪（编号 '+id+'） / '+(pile?'桩'+statusLabel(pile.status)+'，':'')+state
}
function edit(row:Row){
  issues.value={};error.value='';draft.value={...row}
  document.querySelector('.plans')?.scrollIntoView({block:'start',behavior:'smooth'})
}
const seconds=(s:string)=>s.length===16?s+':00':s
let last='',key='',seq=0
async function load(){
  const n=++seq
  error.value='';draft.value={};data.value={};issues.value={};page.value=1;filter.value='';loading.value=true
  try{
    const fresh=await get('/service/outages/'+station.value)
    if(n===seq)data.value=fresh
  }catch(e){if(n===seq)error.value=(e as Error).message}finally{if(n===seq)loading.value=false}
}
async function submit(action='outage',r=draft.value){
  if(busy.value||loading.value)return
  error.value=''
  const body:Row={action,station_id:station.value,outage_plan_id:r.outage_plan_id,revision:r.revision}
  if(action==='outage'){
    issues.value=outageErrors(station.value,r)
    if(Object.keys(issues.value).length)return
    Object.assign(body,{starts_at:seconds(r.starts_at),ends_at:seconds(r.ends_at),gun_id:r.gun_id||null,reason:r.reason})
  }
  busy.value=true
  try{
    const text=action==='outage'?(r.gun_id?'仅停运充电枪 #'+r.gun_id:'将停运整个场站'):(action==='cancel-outage'?'取消计划':'结束停运')
    await ElMessageBox.confirm(site.value+'，'+text+'。'+time(r.starts_at)+' 至 '+time(r.ends_at)+'，确认办理？','停运计划',{confirmButtonText:'确认',cancelButtonText:'返回'})
    const signature=JSON.stringify(body)
    if(signature!==last){last=signature;key=crypto.randomUUID()}
    const saved=await post('/service/commands',body,props.csrf,{'Idempotency-Key':key})
    last=''
    ElMessage.success('计划 #'+saved.object_id+' 已保存，请核对公告和受影响的预约')
    await load()
  }catch(e){if(e instanceof Error)error.value=e.message}finally{busy.value=false}
}
</script>
<template>
<section class="plans" v-loading="busy">
  <el-form label-position="top" class="business-form" @submit.prevent="submit()">
    <el-form-item class="full" required label="停运场站" :error="issues.station">
      <el-select v-model="station" filterable placeholder="搜索场站名称或编号" @change="load">
        <el-option v-for="s in stations" :key="s.station_id" :value="s.station_id" :label="displayName('station',s.name,s)+' #'+s.station_id"/>
      </el-select>
    </el-form-item>
    <template v-if="data.plans">
      <el-form-item class="full" label="停运范围">
        <el-select v-model="draft.gun_id" clearable filterable placeholder="全站停运">
          <el-option v-for="g in data.guns" :key="g.gun_id" :value="g.gun_id" :label="site+' / '+gunName(g.gun_id)"/>
        </el-select>
      </el-form-item>
      <el-form-item label="开始时间（北京时间）" required :error="issues.starts_at"><el-input type="datetime-local" step="1" v-model="draft.starts_at" @input="issues={}"/></el-form-item>
      <el-form-item label="结束时间（北京时间）" required :error="issues.ends_at"><el-input type="datetime-local" step="1" v-model="draft.ends_at" @input="issues={}"/></el-form-item>
      <el-form-item label="停运原因" required class="full" :error="issues.reason"><el-input v-model.trim="draft.reason" maxlength="255" placeholder="请填写具体原因" @input="delete issues.reason"/></el-form-item>
      <div class="full flow-toolbar">
        <el-button type="primary" native-type="submit">{{draft.outage_plan_id?'保存修改 #'+draft.outage_plan_id:'新增停运计划'}}</el-button>
        <el-button @click="load">重置并刷新</el-button>
        <el-tag v-if="!draft.gun_id" type="warning">范围为整个场站</el-tag>
      </div>
    </template>
  </el-form>
  <el-skeleton v-if="loading" :rows="3" animated/>
  <el-alert v-if="error" show-icon type="error" :title="error" @close="error=''"><el-button link @click="load">重新加载</el-button></el-alert>
  <p>不选充电枪将停运全站。新增计划后请发布定向公告，取消或结束后请通知原接收人。</p>
  <template v-if="data.plans">
    <div class="flow-toolbar"><strong>停运计划记录</strong>
      <el-select v-model="filter" aria-label="筛选停运状态" style="width:145px" clearable placeholder="全部停运状态" @change="page=1"><el-option v-for="k in ['SCHEDULED','CANCELLED','COMPLETED']" :key="k" :value="k" :label="statusLabel(k)"/></el-select>
    </div>
    <el-empty v-if="!plans.length" :image-size="52" description="暂无符合条件的停运计划"/>
    <article v-for="r in plans.slice((page-1)*5,page*5)" :key="r.outage_plan_id">
      <div class="record-title"><strong>计划 #{{r.outage_plan_id}}</strong>{{gunName(r.gun_id)}}<el-tag>{{statusLabel(r.status)}}</el-tag></div>
      <p>{{time(r.starts_at)}} 至 {{time(r.ends_at)}}　{{r.reason}}</p>
      <div class="flow-toolbar" v-if="r.status==='SCHEDULED'">
        <el-button @click="edit(r)">修改</el-button>
        <el-button @click="submit('cancel-outage',r)">取消计划</el-button>
        <el-button @click="submit('complete-outage',r)">结束停运</el-button>
      </div>
    </article>
    <el-pagination v-if="plans.length>5" v-model:current-page="page" :page-size="5" :total="plans.length" :pager-count="5" layout="prev,pager,next"/>
  </template>
</section>
</template>
<style scoped>.plans article{border-top:1px solid #dde8e1;padding:12px 0}</style>
