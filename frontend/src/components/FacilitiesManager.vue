<script setup lang="ts">
import {confirmAction} from '../confirmAction'
import {computed,onMounted,reactive,ref,watch} from 'vue'
import {statusLabel} from '../status'
import {displayName} from '../settlementLabels'
import {ElMessage} from 'element-plus'
import {fieldErrors,get,operate,type Row} from '../api'
const emit=defineEmits<{changed:[]}>()
const allowed=ref(false);const visible=ref(false);const loading=ref(false);const submitting=ref(false);const error=ref('');const action=ref('station.create');const form=reactive<Row>({});const data=ref<Row>({});const key=ref(crypto.randomUUID())
const codeError=computed(()=>action.value==='space.create'&&error.value.includes('车位编号')?error.value:'')
type F={key:string;label:string;source?:string;kind?:string;value?:unknown}
const schemas:Record<string,{label:string;fields:F[]}>= {
 'operator.create':{label:'登记运营商',fields:[{key:'name',label:'运营商名称'}]},
 'station.create':{label:'登记场站',fields:[]},
 'station.update':{label:'修改场站资料',fields:[]},
 'space.create':{label:'登记车位',fields:[{key:'station_id',label:'场站',source:'stations'},{key:'code',label:'车位编号'}]},
 'pile.create':{label:'登记充电桩',fields:[{key:'station_id',label:'场站',source:'stations'},{key:'serial_no',label:'设备序列号'},{key:'model',label:'型号'},{key:'protocol',label:'通信协议'},{key:'rated_kw',label:'额定功率（kW）'}]},
 'gun.create':{label:'登记充电枪',fields:[{key:'station_id',label:'场站',source:'stations'},{key:'pile_id',label:'所属桩',source:'piles'},{key:'parking_space_id',label:'对应车位',source:'spaces'},{key:'gun_no',label:'枪序号',kind:'integer',value:1},{key:'gun_type',label:'枪型',kind:'gunType',value:'DC'},{key:'interface_type',label:'接口标准'},{key:'max_kw',label:'最大功率（kW）'}]},
 'pile.commission':{label:'办理投运验收',fields:[{key:'pile_id',label:'充电桩',source:'piles'},{key:'warranty_until',label:'质保截止日期',kind:'date'},{key:'protocol_report',label:'协议验收凭证编号（最多 120 字）'}]},
 'gun.enable':{label:'启用充电枪',fields:[{key:'gun_id',label:'充电枪',source:'guns'}]},
 'change.request':{label:'提交型号变更',fields:[{key:'pile_id',label:'充电桩',source:'piles'},{key:'proposed_model',label:'申请新型号'},{key:'reason',label:'变更原因'}]},
 'change.review':{label:'审核型号变更',fields:[{key:'request_id',label:'变更申请',source:'changes'},{key:'approve',label:'审核结论',kind:'boolean',value:true}]},
}
const station:F[]=[{key:'operator_id',label:'运营商',source:'operators'},{key:'name',label:'场站名称'},{key:'address',label:'地址'},{key:'longitude',label:'经度'},{key:'latitude',label:'纬度'},{key:'parking_fee_hour',label:'停车费（元/小时）',value:'0.00'},{key:'opens_minute',label:'营业开始（当天第几分钟）',kind:'integer',value:0},{key:'closes_minute',label:'营业结束（1440为24:00）',kind:'integer',value:1440}]
schemas['station.create'].fields=station;schemas['station.update'].fields=[{key:'station_id',label:'选择场站',source:'stations'},...station]
const fields=computed(()=>schemas[action.value].fields)
const missing=ref<Record<string,string>>({})
function reset(){missing.value={};Object.keys(form).forEach(k=>delete form[k]);for(const f of fields.value)form[f.key]=f.value??'';error.value='';key.value=crypto.randomUUID()}
watch(action,reset)
watch(()=>form.station_id,id=>{if(action.value==='station.update'){const row=(data.value.stations||[]).find((r:Row)=>r.station_id===id);if(row){for(const f of station)form[f.key]=row[f.key];form.expected_revision=row.revision}}else if(action.value==='gun.create'){form.pile_id='';form.parking_space_id=''}})
watch(form,()=>{missing.value={};key.value=crypto.randomUUID();error.value=''},{deep:true})
function choices(field:F){let rows:Row[]=data.value[field.source||'']||[];if(form.station_id&&['piles','spaces'].includes(field.source||''))rows=rows.filter(r=>r.station_id===form.station_id);return rows}
function label(row:Row){
 const site=(data.value.stations||[]).find((s:Row)=>s.station_id===row.station_id)
 if(row.gun_id){
  const pile=(data.value.piles||[]).find((p:Row)=>p.pile_id===row.pile_id)
  const condition=pile?.status==='READY'?statusLabel(row.status):'桩'+statusLabel(pile?.status)+'，枪'+statusLabel(row.status)
  return [site?displayName('station',site.name,site):'场站 #'+row.station_id,pile?.serial_no||'桩 #'+row.pile_id,row.gun_no+' 号枪',condition].join(' / ')
 }
 if(row.serial_no)return [site?displayName('station',site.name,site):'场站 #'+row.station_id,row.serial_no,statusLabel(row.status)].join(' / ')
 if(row.name)return displayName(row.station_id?'station':'operator',row.name,row)
 if(row.code)return row.code
 return [row.old_model+' → '+row.proposed_model,statusLabel(row.state)].join(' / ')
}
const enableHint=computed(()=>{
 if(action.value!=='gun.enable'||!form.gun_id)return ''
 const gun=data.value.guns?.find((g:Row)=>g.gun_id===form.gun_id)
 const pile=data.value.piles?.find((p:Row)=>p.pile_id===gun?.pile_id)
 if(!gun||!pile)return ''
 const current='充电桩 '+pile.serial_no+'（'+statusLabel(pile.status)+'），'+gun.gun_no+' 号枪（'+statusLabel(gun.status)+'）。'
 if(pile.status==='OFFLINE'||gun.status==='OFFLINE')return current+'请联系运维人员检查设备连接，待健康心跳恢复后重新打开设施管理。'
 if(pile.status==='FAULT'||gun.status==='FAULT')return current+'请先处理设备告警并完成维修复核，待设备恢复。'
 if(!pile.commissioned_on||pile.acceptance_status!=='PASSED')return current+'请先完成投运验收。'
 if(pile.status!=='READY'||gun.status!=='DISABLED')return current+'仅可启用可用桩下已禁用的枪，请核对当前设备状态。'
 return ''
})
async function open(){visible.value=true;loading.value=true;reset();data.value={};try{data.value=await get('/facilities/options')}catch(e){error.value=(e as Error).message}finally{loading.value=false}}
async function submit(){if(submitting.value||loading.value)return
 missing.value=Object.fromEntries(fields.value.filter(field=>!String(form[field.key]??'').trim()).map(field=>[field.key,'请填写'+field.label]))
 if(enableHint.value)return
 if(Object.keys(missing.value).length){error.value='请核对标红的必填项';return}
 if(action.value==='space.create'&&data.value.spaces?.some((r:Row)=>r.station_id===form.station_id&&String(r.code).trim().toUpperCase()===String(form.code).trim().toUpperCase())){
   error.value='该场站已存在此车位编号，请核对或更换编号。';return
 }
 submitting.value=true;error.value='';try{
   if(action.value==='change.review'&&!await confirmAction('审核型号变更','确认'+(form.approve?'批准':'驳回')+'变更申请 '+form.request_id+'？审核结论将立即生效。'))return
   const result=await operate('/facilities/commands',{action:action.value,...form},key.value);ElMessage.success(result.replayed?'已返回此前成功结果':schemas[action.value].label+'成功'+(result.object_id?'，编号 #'+result.object_id:''));if(result.note)ElMessage.info(result.note);visible.value=false;emit('changed')}catch(e){missing.value=fieldErrors(e);error.value=(e as Error).message}finally{submitting.value=false}}
onMounted(async()=>{try{const session=await get('/auth/me');allowed.value=['ADMIN','STATION'].includes(session.user.role)}catch{allowed.value=false}})
</script>
<template>
 <el-button v-if="allowed" type="primary" @click="open">设施管理</el-button>
 <el-dialog v-model="visible" title="设施登记与维护" width="min(680px, 95vw)" :close-on-click-modal="!submitting" :show-close="!submitting" :close-on-press-escape="!submitting">
  <el-alert title="投运登记不会直接恢复故障或离线设备；型号变更需另一运营账号审核。" type="info" :closable="false"/>
  <el-form label-position="top" @submit.prevent="submit" v-loading="loading">
   <el-form-item label="操作"><el-select v-model="action" :disabled="submitting"><el-option v-for="(schema,value) in schemas" :key="value" :value="value" :label="schema.label"/></el-select></el-form-item>
   <el-form-item v-for="field in fields" :key="field.key" :label="field.label" required :error="missing[field.key]||(field.key==='code'?codeError:field.key==='gun_id'?enableHint:'')">
    <el-select v-if="field.source" v-model="form[field.key]" filterable :disabled="submitting" style="width:100%"><el-option v-for="row in choices(field)" :key="row[field.key]" :value="row[field.key]" :label="label(row)+' (#'+row[field.key]+')'"/></el-select>
    <el-select v-else-if="field.kind==='gunType'" v-model="form[field.key]" :disabled="submitting"><el-option label="直流DC" value="DC"/><el-option label="交流AC" value="AC"/></el-select>
    <el-select v-else-if="field.kind==='boolean'" v-model="form[field.key]" :disabled="submitting"><el-option label="通过" :value="true"/><el-option label="驳回" :value="false"/></el-select>
    <el-date-picker v-else-if="field.kind==='date'" v-model="form[field.key]" type="date" value-format="YYYY-MM-DD" :disabled="submitting"/>
    <el-input-number v-else-if="field.kind==='integer'" v-model="form[field.key]" :min="field.key==='opens_minute'?0:1" :max="field.key==='gun_no'?65535:field.key==='opens_minute'?1439:1440" :precision="0" :disabled="submitting"/>
    <el-input v-else v-model="form[field.key]" :disabled="submitting" :maxlength="field.key==='protocol_report'?120:255"/>
   </el-form-item>
   <el-alert v-if="error&&!codeError" :title="error" type="error" :closable="false" show-icon/>
  </el-form>
  <template #footer><el-button @click="visible=false" :disabled="submitting">取消</el-button><el-button type="primary" :loading="submitting" :disabled="loading||!!enableHint" @click="submit">提交操作</el-button></template>
 </el-dialog>
</template>
