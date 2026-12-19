<script setup lang="ts">
import {ref,computed,watch} from 'vue'
import {ElMessage,ElMessageBox} from 'element-plus'
import {get,operate,time,fieldErrors,type Row} from '../api'
import {displayText,displayName} from '../settlementLabels'
import {statusLabel} from '../status'
import {groups,buildDraft,checkDraft,options,type Choice,type Field} from '../previewCatalog'
import {arrivalApi,memberApi,today} from '../capabilities'
import PlannedForms from './PlannedForms.vue'

const props=defineProps<{group:string;role:string;inline?:boolean}>()
const emit=defineEmits<{changed:[Row]}>()
const group=computed(()=>groups[props.group])
const allowed=computed(()=>props.role==='ADMIN'||group.value.role===props.role)
const isArrival=computed(()=>['reservations','queues','notices'].includes(props.group))
const live=computed(()=>isArrival.value?arrivalApi():memberApi())
const visible=ref(false),busy=ref(false),loading=ref(false),single=ref(false)
const selected=ref(''),error=ref(''),optionError=ref(''),issues=ref<Record<string,string>>({})
const draft=ref<Row>({}), source=ref<Row>({}), preset=ref<Row>({})
const plans=computed(()=>group.value.plans.filter(p=>!['fleet.orders','promotion.status','promotion.review','promotion.update','promotion.submit'].includes(p.action)||single.value))
const plan=computed(()=>plans.value.find(p=>p.action===selected.value)??plans.value[0]??group.value.plans[0])
const fields=computed(()=>plan.value.fields.filter(f=>!f.show||f.show(draft.value)))
const has=(key:string)=>fields.value.some(f=>f.key===key)
const choices=computed(()=>{
 const data=source.value
 const list=(key:string,id:string,label:(row:Row)=>string,disabled?:(row:Row)=>boolean):Choice[]=>
   (data[key]||[]).map((r:Row)=>({value:String(r[id]),label:label(r),disabled:disabled?.(r)??false}))
 const guns=list('guns','gun_id',r=>[displayName('station',r.station_name),r.serial_no,r.gun_no+' 号枪','车位 '+(r.parking_space_id||'未绑定'),'桩'+statusLabel(r.pile_status),'枪'+statusLabel(r.status)].join(' / '),
   r=>r.pile_status!=='READY'||['FAULT','OFFLINE','DISABLED'].includes(r.status)||!r.parking_space_id)
 return {
  user_id:list('users','user_id',r=>'用户 '+r.user_id+'，'+statusLabel(r.real_name_status)),
  vehicle_id:list('vehicles','vehicle_id',r=>displayText(r.model)+'，'+r.vehicle_id),
  station_id:list('stations','station_id',r=>displayName('station',r.name)+'，'+r.station_id),
  gun_id:guns,new_gun_id:guns,
  occupancy_id:list('occupancies','occupancy_id',r=>'车位 '+r.parking_space_id+'，车辆 '+r.vehicle_id+'，'+time(r.occupied_at)),
  related_outage_plan_id:list('outage_plans','outage_plan_id',r=>displayText(r.reason)+'，'+time(r.starts_at)+'，'+statusLabel(r.status)),
  fleet_id:list('fleets','fleet_id',r=>displayName('fleet',r.fleet_name)+'，'+displayText(r.enterprise_name)+'，'+r.fleet_id)
 } as Record<string,Choice[]>
})
let sequence=0, pending:{signature:string;key:string}|undefined
async function loadChoices(){
 const n=++sequence
 loading.value=false;optionError.value=''
 const query=isArrival.value&&(has('station_id')||has('user_id'))
 if(!query&&!has('fleet_id'))return
 loading.value=true
 try{
  const data=query?await get('/a/options',{station_id:draft.value.station_id,user_id:draft.value.user_id}):await get('/d-operations/member-options')
  if(n===sequence)source.value=data
 }catch(e){if(n===sequence){optionError.value=(e as Error).message;source.value={}}}
 finally{if(n===sequence)loading.value=false}
}
function reset(values:Row={}){
  pending=undefined;error.value='';issues.value={};source.value={};preset.value=values
  draft.value={...values}
  if(has('station_ids'))draft.value.station_ids=[...(values.station_ids||[])]
  void loadChoices()
}
function open(action?:string,values:Row={}){
  if(!live.value||!allowed.value||busy.value)return
  single.value=!!action
  selected.value=action||plans.value[0].action
  visible.value=true
  reset(values)
}
defineExpose({open})
function clear(){
 ++sequence;draft.value={};source.value={};preset.value={};pending=undefined;issues.value={};error.value=''
}
function changed(key:string){
 const d=draft.value
 if(key==='station_id')for(const k of ['gun_id','new_gun_id','occupancy_id','related_outage_plan_id'])delete d[k]
 if(key==='user_id')delete d.vehicle_id
 if(key==='notice_type')delete d.related_outage_plan_id
 if(key==='status')delete d.failure_reason
 if(['user_id','station_id','notice_type'].includes(key))void loadChoices()
}
watch(draft,()=>{issues.value={};error.value=''}, {deep:true})
function selectable(f:Field){return f.kind==='choice'||f.key==='fleet_id'}
function items(f:Field){return choices.value[f.key]??options(f,draft.value)}
function blocked(f:Field){
 if(single.value&&preset.value[f.key]&&(f.kind==='id'||f.key==='target_status'))return true
 if(f.key==='vehicle_id')return !draft.value.user_id
 return ['gun_id','new_gun_id','occupancy_id','related_outage_plan_id'].includes(f.key)&&!draft.value.station_id
}
function feedback(r:Row){
 if(r.replayed)return '已返回原操作结果，未重复办理'
 if(r.affected_count!=null)return '已处理 '+r.affected_count+' 条记录'
 if(r.has_waiting_queue===false)return '该场站当前无人排队'
 if(r.checkin_id)return '已核验，占位 '+r.occupancy_id+'，有效时间 '+time(r.valid_from)+' 至 '+time(r.valid_until)
 if(r.new_reservation_id)return '新预约编号 '+r.new_reservation_id
 if(r.user_id&&r.vehicle_id)return '用户 '+r.user_id+'，车辆 '+r.vehicle_id+(r.coupon_id?'，新人券 '+r.coupon_id:'')
 if(r.recipient_count!=null)return '接收人 '+r.recipient_count+' 位，已生成 '+r.notification_count+' 条通知'
 if(r.ticket_no)return '排队号 '+r.ticket_no+'，排队编号 '+r.queue_id+(r.call_expires_at?'，保留至 '+time(r.call_expires_at):'')
 return plan.value.label+'已办理，编号 '+r.object_id
}
async function submit(){
 if(!allowed.value||!live.value||busy.value||loading.value||optionError.value)return
 const d=draft.value
 issues.value=checkDraft(plan.value,d,choices.value)
 if(has('fleet_id')&&d.fleet_id&&!choices.value.fleet_id.some(o=>o.value===String(d.fleet_id)))issues.value.fleet_id='请重新选择车队'
 if(has('fleet_id')&&d.effective_from<today())issues.value.effective_from='不能追溯设置额度，请选今天或以后的月初'
 if(Object.keys(issues.value).length){error.value='请核对标注的字段';return}
 const body=buildDraft(plan.value,d)
 busy.value=true;error.value=''
 try{
   if(plan.value.batch||['notice.publish','notice.withdraw','notice.recovery','reservation.cancel','queue.cancel','parking.release','promotion.review','promotion.status','customer.verify','fleet.limit'].includes(selected.value)){
     try{await ElMessageBox.confirm(plan.value.batch?'此操作将处理全库符合条件的记录，确认继续？':'请核对所选记录及办理内容。',plan.value.label,{confirmButtonText:'确认办理',cancelButtonText:'返回核对',type:'warning'})}catch{return}
   }
   const signature=JSON.stringify(body)
   if(pending?.signature!==signature)pending={signature,key:crypto.randomUUID()}
   const r=await operate(isArrival.value?'/a/commands':'/d-operations/commands',body,pending.key)
   pending=undefined
   visible.value=false
   ElMessage({type:r.has_waiting_queue===false?'info':'success',message:feedback(r),duration:5500})
   emit('changed',{...r,action:body.action})
 }catch(e){
   error.value=(e as Error).message
   issues.value=fieldErrors(e)
   for(const [word,key] of [['手机号','phone'],['车牌','plate'],['姓名','real_name'],['已有金额额度','effective_from'],['适用场站','station_ids'],['活动结束','valid_to'],['停运计划','related_outage_plan_id']]){
     if(error.value.includes(word)&&has(key))issues.value[key]=error.value
   }
 }finally{busy.value=false}
}
</script>
<template>
 <template v-if="allowed">
  <PlannedForms v-if="!live&&!inline" :group="props.group" :role="role"/>
  <el-button v-if="live&&!inline" @click="open()">{{group.label}}</el-button>
  <el-drawer v-if="live" v-model="visible" :title="single?plan.label:group.label" size="min(620px,100vw)"
    :close-on-click-modal="false" :close-on-press-escape="!busy" :show-close="!busy" destroy-on-close append-to-body @closed="clear">
   <el-form label-position="top" :disabled="busy" autocomplete="off" @submit.prevent="submit">
    <el-form-item v-if="!single&&plans.length>1" label="操作">
      <el-select v-model="selected" @change="reset()"><el-option v-for="p in plans" :key="p.action" :value="p.action" :label="p.label"/></el-select>
    </el-form-item>
    <p v-if="plan.note" class="table-note">{{plan.note}}</p>
    <el-alert v-if="optionError" :title="optionError" type="error" :closable="false"><el-button link @click="loadChoices">重试</el-button></el-alert>
    <div v-loading="loading" :key="selected" class="live-fields">
     <el-form-item v-for="f in fields" :key="f.key" :label="f.label" :error="issues[f.key]" :required="!f.optional"
       :class="{wide:f.kind==='memo'||f.kind==='multi'||['gun_id','new_gun_id','occupancy_id','related_outage_plan_id','fleet_id','reason'].includes(f.key)}">
      <el-select v-if="selectable(f)" v-model="draft[f.key]" filterable :clearable="!!f.optional" :disabled="blocked(f)"
        @change="changed(f.key)" :placeholder="blocked(f)?f.key==='vehicle_id'?'请先选择用户':'请先选择场站':'请选择'" no-data-text="暂无可选记录">
       <el-option v-for="o in items(f)" :key="o.value" :label="o.label" :value="o.value" :disabled="o.disabled"/>
      </el-select>
      <el-select v-else-if="f.kind==='multi'" v-model="draft[f.key]" filterable multiple allow-create default-first-option
        no-data-text="输入编号后按回车" placeholder="输入场站编号并按回车，最多 100 个"/>
      <el-input v-else-if="f.kind==='private'" v-model="draft[f.key]" type="password" show-password autocomplete="new-password" :maxlength="f.key==='phone'?11:f.key==='plate'?12:50"/>
      <el-input v-else v-model="draft[f.key]" :type="f.kind==='datetime'?'datetime-local':f.kind==='date'?'date':f.kind==='memo'?'textarea':'text'"
        :disabled="blocked(f)" :rows="3" :maxlength="f.key==='content'?10000:f.key==='title'?200:f.key==='provider_message_id'?64:['promotion_name','model'].includes(f.key)?100:255" :step="f.kind==='datetime'?1:undefined"/>
     </el-form-item>
    </div>
    <el-form-item v-if="plan.batch" :error="issues.batch"><el-checkbox v-model="draft.acknowledged">确认已核对批量处理范围</el-checkbox></el-form-item>
    <p v-if="fields.some(f=>f.kind==='datetime')" class="table-note">北京时间，精确到秒。结束时间不计入有效期。</p>
    <p v-if="has('station_ids')" class="table-note">送审后须由另一位管理员审核。通过后需单独启用。</p>
   </el-form>
   <template #footer>
    <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" style="margin-bottom:12px;text-align:left"/>
    <el-button :disabled="busy" @click="visible=false">取消</el-button>
    <el-button type="primary" :disabled="loading||!!optionError" :loading="busy" @click="submit">{{plan.label}}</el-button>
   </template>
  </el-drawer>
 </template>
</template>
<style scoped>
.live-fields{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:4px 16px}
.wide{grid-column:1/-1}
.live-fields :deep(.el-form-item__error){position:relative;line-height:1.45}
@media(max-width:620px){.live-fields{grid-template-columns:minmax(0,1fr)}}
</style>
