<script setup lang="ts">
import {onMounted,ref} from 'vue'
import {ElMessage,ElMessageBox} from 'element-plus'
import OutagePlans from './OutagePlans.vue'
import {get,post,time,money,type Row} from '../api'
const props=defineProps<{role:string;csrf:string;fleets?:Row[]}>()
const labels:Row={TARIFF:'调价',RETROFIT:'改造',MOVE:'迁移',RETIRE:'退役',REFUND:'退款申诉',
  INVOICE_APPEAL:'发票申诉',CHARGE:'充电异常',CORPORATE:'对公结算'}
const statuses:Row={PENDING:'待处理',APPROVED:'已通过',REJECTED:'已驳回'}
const choices:Record<string,string[]>={STATION:['停运计划'],ADMIN:['设备申请','停运计划','修改运营商','更新手机号'],MAINTENANCE:['设备申请'],
  MEMBERSHIP:['更新手机号'],OWNER:['订单申诉'],ENTERPRISE:['申请对公结算']}
const modes=choices[props.role]||[]
const mode=ref(modes[0]),form=ref<Row>({}),info=ref<Row>({}),list=ref<Row[]>([]),errors=ref('')
const waiting=ref(false),opinions=ref<Row>({}),bill=ref<Row>(),loading=ref(false)
let revision=0,last='',key=''
function error(e:unknown){
  errors.value=(e as Error).message
  ElMessage.error(errors.value)
}
async function refresh(){
  loading.value=true
  errors.value=''
  try{
    if(props.role!=='MEMBERSHIP')list.value=(await get('/service/applications')).items
    if(['ADMIN','MAINTENANCE','STATION'].includes(props.role))info.value=await get('/facilities/options')
  }catch(e){error(e)}finally{loading.value=false}
}
async function lookup(){
  const n=++revision
  bill.value=undefined
  if(!form.value.fleet_id||!form.value.month)return
  try{
    const data=await get('/portal/fleet/'+form.value.fleet_id,{month:form.value.month})
    if(n===revision)bill.value=data.history.find((v:Row)=>v.summary_hash===data.summary_hash)||{}
  }catch(e){error(e)}
}
async function submit(action?:string,id?:string,approve?:boolean){
  if(waiting.value)return
  const f=form.value
  let body:Row
  if(action==='review')body={action,application_id:id,approve,conclusion:opinions.value[id!]}
  else if(mode.value==='修改运营商')body={action:'rename',operator_id:f.operator_id,name:f.name,
      previous_name:info.value.operators?.find((r:Row)=>r.operator_id===f.operator_id)?.name}
  else if(mode.value==='更新手机号')body={action:'phone',user_id:f.user_id,phone:f.phone}
  else if(mode.value==='申请对公结算')body={action:'corporate',fleet_id:f.fleet_id,reconciliation_id:bill.value?.reconciliation_id,reason:f.reason}
  else if(mode.value==='设备申请')body={action:'equipment',kind:f.kind,pile_id:f.pile_id,station_id:f.kind==='MOVE'?f.station_id:null,reason:f.reason}
  else body={action:'complaint',kind:f.kind,order_id:f.order_id,reason:f.reason}
  if(Object.values(body).some(v=>v===undefined||v===''))return error(new Error('请填全所选业务的资料和说明'))
  waiting.value=true
  try{
    await ElMessageBox.confirm(id?'确认'+(approve?'通过':'驳回')+'申请 #'+id+'？':'请核对所选对象和填写内容，确认提交？','确认办理',{confirmButtonText:'确认',cancelButtonText:'取消'})
    const signature=JSON.stringify(body)
    if(signature!==last){last=signature;key=crypto.randomUUID()}
    const saved=await post('/service/commands',body,props.csrf,{'Idempotency-Key':key})
    last=''
    ElMessage.success(saved.rule_id?'已发布费率 #'+saved.rule_id:'已保存，编号 #'+saved.object_id)
    if(!id){form.value={};bill.value=undefined}
    else delete opinions.value[id]
    await refresh()
  }catch(e){if(e!=='cancel'&&e!=='close')error(e)}finally{waiting.value=false}
}
onMounted(refresh)
</script>
<template>
<section class="service" v-loading="waiting||loading">
  <el-alert v-if="errors" type="error" :title="errors" show-icon @close="errors=''"/>
  <el-form v-if="modes.length" label-position="top" @submit.prevent="submit()">
    <el-radio-group v-model="mode" @change="form={}"><el-radio-button v-for="x in modes" :key="x" :value="x">{{x}}</el-radio-button></el-radio-group>
    <OutagePlans v-if="mode==='停运计划'" :stations="info.stations||[]" :csrf="csrf"/>
    <template v-else-if="mode==='设备申请'">
      <el-select v-model="form.kind" placeholder="选择申请类型"><el-option v-for="k in ['RETROFIT','MOVE','RETIRE']" :key="k" :label="labels[k]" :value="k"/></el-select>
      <el-select filterable v-model="form.pile_id" placeholder="选择充电桩"><el-option v-for="r in info.piles" :key="r.pile_id" :label="r.serial_no+' · #'+r.pile_id" :value="r.pile_id"/></el-select>
      <el-select v-if="form.kind==='MOVE'" filterable v-model="form.station_id" placeholder="迁移目标场站"><el-option v-for="r in info.stations" :key="r.station_id" :label="r.name+' · #'+r.station_id" :value="r.station_id"/></el-select>
    </template>
    <template v-else-if="mode==='修改运营商'">
      <el-select filterable v-model="form.operator_id" placeholder="选择运营商"><el-option v-for="r in info.operators" :key="r.operator_id" :label="r.name+' · #'+r.operator_id" :value="r.operator_id"/></el-select>
      <el-input v-model="form.name" placeholder="新的运营商名称" maxlength="100"/>
    </template>
    <template v-else-if="mode==='更新手机号'">
      <el-input v-model="form.user_id" placeholder="已核对身份的用户编号"/>
      <el-input v-model="form.phone" maxlength="11" autocomplete="off" placeholder="新手机号（11 位）"/>
    </template>
    <template v-else-if="mode==='订单申诉'">
      <el-select v-model="form.kind" placeholder="选择问题类型"><el-option v-for="k in ['CHARGE','INVOICE_APPEAL','REFUND']" :key="k" :value="k" :label="labels[k]"/></el-select>
      <el-input v-model="form.order_id" placeholder="本人订单编号，不含 #"/>
    </template>
    <template v-else>
      <el-select v-model="form.fleet_id" placeholder="选择已确认月账的车队" @change="lookup"><el-option v-for="r in fleets" :key="r.fleet_id" :label="r.fleet_name" :value="r.fleet_id"/></el-select>
      <el-date-picker type="month" value-format="YYYY-MM" v-model="form.month" placeholder="选择账期" @change="lookup"/>
      <p v-if="bill">{{bill.reconciliation_id?'已确认月账 #'+bill.reconciliation_id:'请先到月结对账页确认最新账单'}}</p>
    </template>
    <el-input v-if="!['停运计划','修改运营商','更新手机号'].includes(mode)" type="textarea" v-model="form.reason" maxlength="500" show-word-limit placeholder="请填写申请原因和具体情况，请勿填写密码或银行卡号"/>
    <el-button v-if="mode!=='停运计划'" type="primary" native-type="submit">提交</el-button>
  </el-form>
  <template v-if="role!=='MEMBERSHIP'">
    <p>优先显示待处理申请，最多 200 条。调价通过后按生效日执行。其他申请记录处理结论，设备变更、开票或资金操作须另行办理。</p>
    <el-button @click="refresh">刷新记录</el-button>
    <el-empty v-if="!list.length" description="暂无申请"/>
    <article v-for="r in list" :key="r.application_id">
      <b>{{labels[r.kind]}} #{{r.application_id}} · {{statuses[r.status]}}</b>　{{time(r.created_at)}}
      <p>{{r.serial_no}} {{r.station}} {{r.order_id?'订单 #'+r.order_id:''}}　{{r.reason}}</p>
      <p v-if="r.reconciliation_id">{{r.enterprise_name}} · {{r.fleet_name}} · {{r.month_start}}　应付 ¥{{money(r.payable_amount)}}　净支付 ¥{{money(r.net_paid)}}</p>
      <template v-if="r.tariff_snapshot">
        <p>{{r.tariff_snapshot.valid_from}} 至 {{r.tariff_snapshot.valid_until}}（不含）　起步 ¥{{r.tariff_snapshot.minimum_fee}}　免服务费 {{r.tariff_snapshot.free_minutes}} 分钟　{{r.tariff_snapshot.previous_rule_id?'接续 #'+r.tariff_snapshot.previous_rule_id:''}}</p>
        <p v-for="s in r.tariff_snapshot.bands" :key="s.starts_minute">{{s.starts_minute}}–{{s.ends_minute}} 分钟　{{s.label}}　电价 ¥{{s.energy_price}}/kWh　服务费 ¥{{s.service_price}}/{{s.service_basis==='KWH'?'kWh':'分钟'}}</p>
      </template>
      <p v-if="r.conclusion">处理意见　{{r.conclusion}} {{r.rule_id?' · 新版本 #'+r.rule_id:''}}</p>
      <template v-if="['ADMIN','FINANCE'].includes(role)&&r.status==='PENDING'&&!r.own">
        <el-input v-model="opinions[r.application_id]" placeholder="填写审核结论及依据" maxlength="500"/>
        <el-button type="primary" @click="submit('review',r.application_id,true)">通过</el-button>
        <el-button @click="submit('review',r.application_id,false)">驳回</el-button>
      </template>
    </article>
  </template>
</section>
</template>
<style scoped>
.service{color:#234438;line-height:1.7;font-size:14px;overflow-wrap:anywhere}
.service form{display:grid;gap:14px;max-width:520px;margin:12px 0 22px}
.service article{padding:18px 0;border-bottom:1px solid #dce8e0}
.service p{margin:10px 0;color:#49675a}
.service article .el-input{margin-bottom:12px}
</style>
