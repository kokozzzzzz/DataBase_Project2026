<script setup lang="ts">
import {computed,ref} from 'vue'
import {useRouter} from 'vue-router'
import {get,time,type Row} from '../api'
import {statusLabel} from '../status'
import {displayText,displayName} from '../settlementLabels'
import LiveForm from './LiveForm.vue'
import {arrivalApi} from '../capabilities'
import StatusBadge from './StatusBadge.vue'

const props=defineProps<{entity:string;role:string}>()
const router=useRouter()
const isQueue=computed(()=>props.entity==='queues')
const isNotice=computed(()=>props.entity==='notices')
const row=ref<Row>({}), detail=ref(false)
const emit=defineEmits<{changed:[]}>()
const editor=ref<InstanceType<typeof LiveForm>>()
const info=ref<Row>(),loading=ref(false),error=ref(''),ready=ref<Row>()
const canWrite=computed(()=>arrivalApi()&&(props.role==='ADMIN'||props.role===(isNotice.value?'NOTICE':'STATION')))
const revisionNames:Record<string,string>={CREATE:'新建',UPDATE:'修改',PUBLISH:'发布',WITHDRAW:'撤回',EXPIRE:'过期',RECOVERY:'恢复'}
let request=0
async function show(record:Row){
 row.value=record;detail.value=true;info.value=undefined;error.value=''
 const n=++request
 if(!isNotice.value||!arrivalApi())return
 loading.value=true
 try{
   const res=await get('/a/notices/'+record.notice_id)
   if(n===request){info.value=res;row.value={...record,...res.notice}}
 }catch(e){if(n===request)error.value=(e as Error).message}
 finally{if(n===request)loading.value=false}
}
function handle(action:string){
 const r=row.value
 const fields:Row=isNotice.value?action==='notice.recovery'?{original_notice_id:r.notice_id}:{notice_id:r.notice_id}:
   isQueue.value?{queue_id:r.queue_id}:{reservation_id:r.reservation_id}
 if(action==='notice.update'&&info.value){
  const {title,content,severity,effective_to}=info.value.notice
  Object.assign(fields,{title,content,severity,effective_to})
 }
 if(['reservation.reschedule','reservation.change-gun'].includes(action)){
  Object.assign(fields,{starts_at:r.starts_at,ends_at:r.ends_at})
  if(action==='reservation.change-gun')fields.station_id=r.station_id
 }
 editor.value?.open(action,fields)
}
async function changed(r:Row){
 emit('changed');ready.value=undefined;error.value=''
 if(isNotice.value&&(r.notice_id||detail.value)){
   await show(r.notice_id&&String(r.notice_id)!==String(row.value.notice_id)?{notice_id:r.notice_id}:row.value)
   return
 }
 detail.value=false
 if(!r.checkin_id)return
 try{
  const res=await get('/transactions/admissions')
  const match=res.items.find((item:Row)=>item.channel===r.channel&&String(item.admission_id)===String(r.admission_id))
  ready.value=match??{waiting:true,valid_from:r.valid_from}
 }catch(e){error.value='核验已保存，读取开单资格失败。'+(e as Error).message}
}
function jump(){
 const r=ready.value
 if(r&&!r.waiting)router.push({path:'/orders',query:{admission:r.channel+':'+r.admission_id}})
}
defineExpose({show})
function startOrder(){
  const admission=isQueue.value?'QUEUE:'+row.value.queue_id:'RESERVATION:'+row.value.reservation_id
  router.push({path:'/orders',query:{admission}})
}
</script>
<template>
  <LiveForm ref="editor" :group="entity" :role="role" @changed="changed"/>
  <el-alert v-if="!detail&&error" type="warning" :title="error" @close="error=''"/>
  <el-alert v-if="ready" :type="ready.waiting?'info':'success'" :title="ready.waiting?'核验已保存，暂未出现在有效资格中。开始时间 '+time(ready.valid_from):'核验通过，已重新取得有效资格'" @close="ready=undefined">
    <el-button v-if="!ready.waiting" type="primary" @click="jump">核对并开单</el-button>
  </el-alert>
  <el-drawer v-model="detail" size="min(560px,100vw)" :title="isNotice?'公告详情':isQueue?'排队详情':'预约详情'">
    <div class="record-heading"><strong>{{isNotice?row.title:displayName('station',row.station_name)}}</strong><StatusBadge :value="row.status"/></div>
    <el-descriptions border :column="1">
      <el-descriptions-item label="记录编号">{{row.notice_id??row.reservation_id??row.queue_id}}</el-descriptions-item>
      <template v-if="isNotice">
        <el-descriptions-item label="场站">{{displayName('station',row.station_name)}}</el-descriptions-item>
        <el-descriptions-item label="公告类型">{{statusLabel(row.notice_type)}}</el-descriptions-item>
        <el-descriptions-item label="发布时间">{{time(row.published_at)}}</el-descriptions-item>
        <el-descriptions-item label="生效时间">{{time(row.effective_from)}} 至 {{row.effective_to?time(row.effective_to):'长期'}}</el-descriptions-item>
      </template>
      <template v-else>
        <el-descriptions-item label="用户 / 车辆">{{row.user_id}} / {{row.vehicle_id}}</el-descriptions-item>
        <el-descriptions-item label="充电枪">{{row.gun_id}}</el-descriptions-item>
        <el-descriptions-item v-if="isQueue" label="排队日期 / 号码">{{row.queue_date}} / {{row.ticket_no}}</el-descriptions-item>
        <el-descriptions-item v-else label="预约时段">{{time(row.starts_at)}} 至 {{time(row.ends_at)}}</el-descriptions-item>
        <el-descriptions-item :label="isQueue?'排队类别':'预约来源'">{{statusLabel(isQueue?row.priority_class:row.source)}}</el-descriptions-item>
      </template>
    </el-descriptions>
    <template v-if="isNotice">
      <el-skeleton v-if="loading" :rows="3" animated/>
      <el-alert v-if="error" :title="error" type="error" :closable="false"><el-button link @click="show(row)">重试</el-button></el-alert>
      <template v-if="info">
        <h3>公告正文</h3><p style="white-space:pre-wrap;overflow-wrap:anywhere">{{displayText(info.notice.content)}}</p>
        <div v-if="canWrite" class="flow-toolbar">
          <el-button v-if="row.status==='DRAFT'" @click="handle('notice.update')">编辑</el-button>
          <el-button v-if="row.status==='DRAFT'" type="primary" @click="handle('notice.publish')">发布</el-button>
          <el-button v-if="row.status==='PUBLISHED'" @click="handle('notice.withdraw')">撤回</el-button>
          <el-button v-if="row.notice_type==='OUTAGE_TARGETED'&&['PUBLISHED','EXPIRED'].includes(row.status)" @click="handle('notice.recovery')">恢复通知</el-button>
        </div>
        <h3>修订历史</h3>
        <el-table :data="info.revisions" empty-text="暂无修订记录" max-height="230">
          <el-table-column prop="revision_no" label="版本" width="64"/>
          <el-table-column label="操作"><template #default="{row:r}">{{revisionNames[r.action]||statusLabel(r.action)}}</template></el-table-column>
          <el-table-column label="修订内容" min-width="145"><template #default="{row:r}"><details><summary>{{r.title}}</summary>{{displayText(r.content)}}</details></template></el-table-column>
          <el-table-column label="时间" min-width="165"><template #default="{row:r}">{{time(r.changed_at)}}</template></el-table-column>
        </el-table>
        <h3>通知跟踪</h3>
        <div class="flow-stats"><span v-for="k in ['PENDING','SENT','READ','FAILED']" :key="k">{{k==='PENDING'?'待发送':statusLabel(k)}}<b>{{info.delivery_counts[k]||0}}</b></span></div>
        <p class="table-note">计数覆盖全部通知，修订与通知各显示最近 100 条。已发送不等于已读。</p>
        <el-table :data="info.notifications" empty-text="暂无定向通知" max-height="280">
          <el-table-column label="渠道"><template #default="{row:r}">{{statusLabel(r.channel)}}</template></el-table-column>
          <el-table-column label="回执"><template #default="{row:r}">{{r.status==='PENDING'?'待发送':statusLabel(r.status)}}</template></el-table-column>
          <el-table-column prop="failure_reason" label="失败原因"/>
          <el-table-column v-if="canWrite" label="操作"><template #default="{row:r}"><el-button link @click="editor?.open('notification.status',{notification_id:r.notification_id})">登记回执</el-button></template></el-table-column>
        </el-table>
      </template>
      <p v-else-if="!arrivalApi()" class="table-note">当前服务仅提供公告列表。</p>
    </template>
    <template v-else-if="row.status==='CHECKED_IN'">
      <p class="table-note">实际可开单时间以交易页重新读取的有效资格为准。</p>
      <el-button v-if="['STATION','ADMIN'].includes(role)" type="primary" @click="startOrder">核对资格并开单</el-button>
      <p v-else>请联系场站人员核对资格并开单。</p>
    </template>
    <div v-if="canWrite&&!isNotice" class="flow-toolbar">
      <el-button v-if="['BOOKED','CALLED'].includes(row.status)" type="primary" @click="handle(isQueue?'queue.check-in':'reservation.check-in')">到站核验</el-button>
      <template v-if="!isQueue&&row.status==='BOOKED'">
        <el-button @click="handle('reservation.reschedule')">改约</el-button>
        <el-button @click="handle('reservation.change-gun')">换枪</el-button>
      </template>
      <el-button v-if="['BOOKED','WAITING','CALLED','CHECKED_IN'].includes(row.status)" @click="handle(isQueue?'queue.cancel':'reservation.cancel')">{{isQueue?'取消排队':'取消预约'}}</el-button>
    </div>
  </el-drawer>
</template>
