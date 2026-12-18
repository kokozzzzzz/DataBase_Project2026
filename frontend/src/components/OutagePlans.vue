<script setup lang="ts">
import {ref} from 'vue'
import {get,post,time,type Row} from '../api'
import {ElMessage,ElMessageBox} from 'element-plus'
const props=defineProps<{stations:Row[];csrf:string}>()
const station=ref(''),data=ref<Row>({}),draft=ref<Row>({}),error=ref(''),busy=ref(false)
let last='',key='',seq=0
async function load(){
  const n=++seq
  error.value='';draft.value={};data.value={}
  try{
    const fresh=await get('/service/outages/'+station.value)
    if(n===seq)data.value=fresh
  }catch(e){error.value=(e as Error).message}
}
async function submit(action='outage',r=draft.value){
  if(busy.value)return
  const body:Row={action,station_id:station.value,outage_plan_id:r.outage_plan_id,revision:r.revision}
  if(action==='outage'){
    if(!station.value||!r.period?.length||!r.reason){error.value='请选择场站、时间并填写原因';return}
    Object.assign(body,{starts_at:r.period[0],ends_at:r.period[1],gun_id:r.gun_id||null,reason:r.reason})
  }
  busy.value=true
  try{
    const text=action==='outage'?(r.gun_id?'仅停运充电枪 #'+r.gun_id:'将停运整个场站'):(action==='cancel-outage'?'取消计划':'结束停运')
    await ElMessageBox.confirm(text+'，确认办理？','停运计划',{confirmButtonText:'确认',cancelButtonText:'返回'})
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
<div v-loading="busy" class="plans">
  <el-select v-model="station" filterable placeholder="选择场站" @change="load">
    <el-option v-for="s in stations" :key="s.station_id" :value="s.station_id" :label="s.name+' #'+s.station_id"/>
  </el-select>
  <p>不选充电枪将停运全站。新增计划后请发布定向停运公告，取消或结束后请通知原接收人。</p>
  <el-alert v-if="error" show-icon type="error" :title="error"/>
  <template v-if="data.plans">
    <el-select v-model="draft.gun_id" clearable filterable placeholder="全站停运">
      <el-option v-for="g in data.guns" :key="g.gun_id" :value="g.gun_id" :label="g.serial_no+' / '+g.gun_no+' 号枪 #'+g.gun_id"/>
    </el-select>
    <el-date-picker v-model="draft.period" type="datetimerange" value-format="YYYY-MM-DDTHH:mm:ss" style="width:100%" start-placeholder="开始时间" end-placeholder="结束时间"/>
    <el-input v-model="draft.reason" maxlength="255" placeholder="停运原因"/>
    <div><el-button type="primary" @click="submit()">{{draft.outage_plan_id?'保存修改 #'+draft.outage_plan_id:'新增停运计划'}}</el-button>
      <el-button @click="load">重置并刷新</el-button></div>
    <article v-for="r in data.plans" :key="r.outage_plan_id">
      <b>#{{r.outage_plan_id}} · {{r.gun_id?'枪 #'+r.gun_id:'全站'}} · {{r.status==='SCHEDULED'?'已安排':r.status==='CANCELLED'?'已取消':'已结束'}}</b>
      <p>{{time(r.starts_at)}} 至 {{time(r.ends_at)}}　{{r.reason}}</p>
      <template v-if="r.status==='SCHEDULED'">
        <el-button @click="draft={...r,period:[r.starts_at,r.ends_at]}">修改</el-button>
        <el-button @click="submit('cancel-outage',r)">取消计划</el-button>
        <el-button @click="submit('complete-outage',r)">结束停运</el-button>
      </template>
    </article>
  </template>
</div>
</template>
<style scoped>.plans{display:grid;gap:12px}.plans article{border-top:1px solid #dde8e1;padding:12px 0}</style>
