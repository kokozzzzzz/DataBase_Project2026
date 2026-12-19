<script setup lang="ts">
import {displayName,displayText} from '../settlementLabels'
import {computed,ref,onMounted} from 'vue'
import {ElMessage} from 'element-plus'
import {get,operate,type Row} from '../api'
import {statusLabel} from '../status'

const props=defineProps<{module:string}>()
const emit=defineEmits<{changed:[]}>()
const role=ref(''), visible=ref(false), busy=ref(false), error=ref('')
const row=ref<Row>({}), form=ref<Row>({}), options=ref<Row>({}), info=ref<Row>({})
const notice=computed(()=>props.module==='notices')
const allowed=computed(()=>role.value==='ADMIN'||role.value===(notice.value?'NOTICE':'STATION'))
const action=ref(''), key=ref(''), loading=ref(false)
const actions:Record<string,string>={
 'reservation.check-in':'预约到场核验','queue.check-in':'排队到场核验',
 'reservation.cancel':'取消预约','queue.cancel':'取消排队',
 'queue.call-next':'叫下一位','parking.release':'释放车位',
 'notice.create':'创建公告草稿','notice.publish':'发布公告','notice.withdraw':'撤回公告',
 'notice.recovery':'发送恢复通知','detail':'公告详情'
}
const writing=computed(()=>['notice.create','notice.recovery'].includes(action.value))
const atStation=computed(()=>['queue.call-next','parking.release','notice.create'].includes(action.value))
let request=0
async function loadOptions(station?:string){
 const seq=++request
 loading.value=true
 error.value=''
 form.value.occupancy_id=undefined
 form.value.related_outage_plan_id=undefined
 options.value={stations:options.value.stations}
 try{
  const data=await get('/a/options',{station_id:station})
  if(seq===request) options.value=data
 }catch(e){if(seq===request)error.value=(e as Error).message}
 finally{if(seq===request)loading.value=false}
}
async function open(name:string,record:Row={}){
 if(busy.value)return
 const seq=++request
 action.value=name; row.value=record; info.value={}; error.value=''; key.value=crypto.randomUUID()
 form.value=name==='notice.create'?{notice_type:'PUBLIC',severity:'INFO'}:{}
 visible.value=true;loading.value=false
 if(atStation.value)await loadOptions()
 if(name==='detail'){
  loading.value=true
  try{const result=await get('/a/notices/'+record.notice_id);if(seq===request)info.value=result}
  catch(e){if(seq===request)error.value=(e as Error).message}
  finally{if(seq===request)loading.value=false}
 }
}
function payload(){
 const a=action.value
 const data:Row={action:a,...form.value}
 if(a.startsWith('reservation.'))data.reservation_id=row.value.reservation_id
 if(a==='queue.check-in'||a==='queue.cancel')data.queue_id=row.value.queue_id
 if(a==='parking.release'){delete data.station_id;data.reason='VEHICLE_LEFT'}
 if(a==='notice.publish'||a==='notice.withdraw')data.notice_id=row.value.notice_id
 if(a==='notice.recovery')data.original_notice_id=row.value.notice_id
 if(data.notice_type==='PUBLIC')delete data.related_outage_plan_id
 if(!data.effective_to)delete data.effective_to
 return data
}
let last=''
async function submit(){
 if(busy.value||loading.value)return
 const data=payload()
 if(atStation.value&&!form.value.station_id){error.value='请选择场站';return}
 if(data.notice_type==='OUTAGE_TARGETED'&&!data.related_outage_plan_id){error.value='请选择对应的停运计划';return}
 if(data.action==='parking.release'&&!data.occupancy_id){error.value='请选择已离场车辆的占用记录';return}
 const current=JSON.stringify(data)
 if(last!==current){key.value=crypto.randomUUID();last=current}
 error.value='';busy.value=true
 try{
  const result=await operate('/a/commands',data,key.value)
  const message=data.action==='queue.call-next'?(result.has_waiting_queue?'已叫号，排队记录 #'+result.queue_id:'该站暂无等候车辆'):
   data.action.endsWith('check-in')?'核验成功，请在有效期内前往充电订单开单':
   data.action==='notice.create'?'草稿已保存，请核对公告后发布':actions[data.action]+'成功'
  ElMessage.success(message);visible.value=false;emit('changed')
 }catch(e){error.value=(e as Error).message}
 finally{busy.value=false}
}
onMounted(async()=>{try{role.value=(await get('/auth/me')).user.role}catch{role.value=''}})
defineExpose({open,allowed})
</script>
<template>
 <div v-if="allowed">
  <el-button v-if="notice" type="primary" @click="open('notice.create')">新建公告</el-button>
  <template v-else>
   <el-button v-if="module==='queues'" type="primary" @click="open('queue.call-next')">叫下一位</el-button>
   <el-button @click="open('parking.release')">释放车位</el-button>
  </template>
  <el-dialog v-model="visible" :title="actions[action]" width="min(560px,94vw)" append-to-body :close-on-click-modal="false" :show-close="!busy" :close-on-press-escape="!busy">
   <p v-if="row.station_name">{{displayName('station',row.station_name)}} · {{row.title || row.ticket_no || '预约 #'+row.reservation_id}}
    <span v-if="row.gun_id"> · 枪 #{{row.gun_id}} · 车辆 #{{row.vehicle_id}}</span></p>
   <div v-if="action==='detail'" v-loading="loading">
    <p style="white-space:pre-wrap;overflow-wrap:anywhere">{{displayText(info.notice?.content)}}</p>
    <p v-for="(count,state) in info.delivery_counts" :key="state">{{statusLabel(String(state))}} {{count}} 条</p>
   </div>
   <el-form v-else label-position="top" :disabled="busy" @submit.prevent>
    <el-form-item v-if="atStation" label="场站" required>
     <el-select v-model="form.station_id" filterable @change="loadOptions">
      <el-option v-for="s in options.stations" :key="s.station_id" :value="s.station_id" :label="displayName('station',s.name)+' #'+s.station_id"/>
     </el-select>
    </el-form-item>
    <el-form-item v-if="action==='parking.release'" label="请确认车辆已离场，充电结束后再释放车位" required>
     <el-select v-model="form.occupancy_id" filterable no-data-text="该站暂无占用记录">
      <el-option v-for="o in options.occupancies" :key="o.occupancy_id" :value="o.occupancy_id" :label="'车辆 #'+o.vehicle_id+' · 枪 #'+o.gun_id+' · 车位 #'+o.parking_space_id"/>
     </el-select>
    </el-form-item>
    <template v-if="action==='notice.create'">
     <el-form-item label="公告范围"><el-radio-group v-model="form.notice_type"><el-radio value="PUBLIC">公开</el-radio><el-radio value="OUTAGE_TARGETED">定向停运</el-radio></el-radio-group></el-form-item>
     <el-form-item v-if="form.notice_type==='OUTAGE_TARGETED'" label="停运计划" required>
      <el-select v-model="form.related_outage_plan_id" no-data-text="请先在业务办理中登记该站停运计划">
       <el-option v-for="o in options.outage_plans" :key="o.outage_plan_id" :value="o.outage_plan_id" :label="'#'+o.outage_plan_id+' · '+o.starts_at+' · '+displayText(o.reason)"/>
      </el-select>
     </el-form-item>
     <el-form-item label="重要程度"><el-radio-group v-model="form.severity"><el-radio value="INFO">普通</el-radio><el-radio value="WARNING">提醒</el-radio><el-radio value="EMERGENCY">紧急</el-radio></el-radio-group></el-form-item>
    </template>
    <template v-if="writing">
     <el-form-item label="标题" required><el-input v-model="form.title" maxlength="200"/></el-form-item>
     <el-form-item label="正文" required><el-input v-model="form.content" type="textarea" :rows="4" maxlength="10000"/></el-form-item>
     <el-form-item label="生效时间（北京时间）" required><el-date-picker v-model="form.effective_from" type="datetime" value-format="YYYY-MM-DDTHH:mm:ss"/></el-form-item>
     <el-form-item label="截止时间"><el-date-picker v-model="form.effective_to" type="datetime" value-format="YYYY-MM-DDTHH:mm:ss"/></el-form-item>
    </template>
    <el-form-item v-if="action.endsWith('.cancel')||action==='notice.withdraw'" label="办理原因" required><el-input v-model="form.reason" maxlength="255"/></el-form-item>
    <p v-if="action.endsWith('check-in')">请核对车辆和充电枪，确认车辆已到场。核验通过后将占用车位。</p>
   </el-form>
   <el-alert v-if="error" type="error" :title="error" show-icon :closable="false"/>
   <template #footer><el-button :disabled="busy" @click="visible=false">关闭</el-button>
    <el-button v-if="action!=='detail'" type="primary" :disabled="loading" :loading="busy" @click="submit">{{actions[action]}}</el-button>
   </template>
  </el-dialog>
 </div>
</template>
