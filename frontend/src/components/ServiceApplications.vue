<script setup lang="ts">
import {validateService,displayMinute,bandName} from '../serviceRules'
import {displayName} from '../settlementLabels'
import {computed,watch,onMounted,ref} from 'vue'
import {ElMessage,ElMessageBox} from 'element-plus'
import OutagePlans from './OutagePlans.vue'
import {get,post,time,money,type Row} from '../api'
const props=defineProps<{role:string;csrf:string;fleets?:Row[];orders?:Row[]}>()
const labels:Row={TARIFF:'调价',RETROFIT:'改造',MOVE:'迁移',RETIRE:'退役',REFUND:'退款申诉',
  INVOICE_APPEAL:'发票申诉',CHARGE:'充电异常',CORPORATE:'对公结算'}
const statuses:Row={PENDING:'待处理',APPROVED:'已通过',REJECTED:'已驳回'}
const choices:Record<string,string[]>={STATION:['停运计划'],ADMIN:['设备申请','停运计划','修改运营商','更新手机号'],MAINTENANCE:['设备申请'],
  MEMBERSHIP:['更新手机号'],OWNER:['订单申诉'],ENTERPRISE:['申请对公结算']}
const modes=choices[props.role]||[]
const mode=ref(modes[0]),form=ref<Row>({}),info=ref<Row>({}),list=ref<Row[]>([]),errors=ref('')
const waiting=ref(false),opinions=ref<Row>({}),bill=ref<Row>(),loading=ref(false)
const issues=ref<Row>({}),search=ref(''),status=ref(''),page=ref(1),looking=ref(false)
const pile=computed(()=>info.value.piles?.find((p:Row)=>p.pile_id===form.value.pile_id))
function stationName(id:unknown){
  const row=info.value.stations?.find((s:Row)=>s.station_id===id)
  return row?displayName('station',row.name,row):'场站 '+id
}
const matches=computed(()=>list.value.filter(r=>(!status.value||status.value===r.status)&&
  [labels[r.kind],r.application_id,r.serial_no,r.station,displayName('station',r.station,r),r.order_id,r.reason,r.fleet_name,displayName('fleet',r.fleet_name,r),r.enterprise_name]
    .join(' ').toLowerCase().includes(search.value.trim().toLowerCase())))
watch([search,status,list],()=>page.value=1)
watch(mode,()=>{form.value={};issues.value={};errors.value='';bill.value=undefined;++revision;looking.value=false})
function reviewable(r:Row){
  return r.status==='PENDING'&&!r.own&&(props.role==='ADMIN'||(props.role==='FINANCE'&&['REFUND','INVOICE_APPEAL','CHARGE','CORPORATE'].includes(r.kind)))
}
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
  errors.value='';looking.value=false;delete issues.value.month;delete issues.value.fleet_id
  if(!form.value.fleet_id||!form.value.month)return
  looking.value=true
  try{
    const data=await get('/portal/fleet/'+form.value.fleet_id,{month:form.value.month})
    if(n===revision)bill.value=data.history.find((v:Row)=>v.summary_hash===data.summary_hash)||{}
  }catch(e){if(n===revision)error(e)}finally{if(n===revision)looking.value=false}
}
async function submit(action?:string,id?:string,approve?:boolean){
  if(waiting.value||loading.value||looking.value||mode.value==='停运计划'&&!id)return
  errors.value=''
  if(id){
    if(!opinions.value[id]?.trim()){issues.value[id]='请填写审核结论及依据';return}
  }else{
    issues.value=validateService(mode.value||'',form.value,bill.value,pile.value)
    if(Object.keys(issues.value).length)return
  }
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
    const outcome=saved.replayed?'已返回此前办理结果':saved.rule_id?'已发布费率':id?(approve?'已通过申请':'已驳回申请'):mode.value+'已提交'
    ElMessage.success(outcome+' #'+(saved.rule_id||saved.object_id))
    issues.value={}
    if(!id){form.value={};bill.value=undefined}
    else delete opinions.value[id]
    await refresh()
  }catch(e){if(e!=='cancel'&&e!=='close')error(e)}finally{waiting.value=false}
}
onMounted(refresh)
</script>
<template>
<section class="service" v-loading="waiting||loading">
  <el-alert v-if="errors" type="error" :title="errors" show-icon @close="errors=''"><el-button link @click="refresh">重新加载</el-button></el-alert>
  <el-radio-group v-if="modes.length>1" v-model="mode" aria-label="业务类型">
    <el-radio-button v-for="x in modes" :key="x" :value="x">{{x}}</el-radio-button>
  </el-radio-group>
  <OutagePlans :guns="info.guns||[]" :piles="info.piles||[]" v-if="mode==='停运计划'" :stations="info.stations||[]" :csrf="csrf"/>
  <el-form v-else-if="modes.length" class="business-form" label-position="top" @submit.prevent="submit()" @input="issues={}" @change="issues={}">
    <template v-if="mode==='设备申请'">
      <el-form-item label="申请类型" required :error="issues.kind"><el-select v-model="form.kind" placeholder="选择申请类型" @change="form.station_id=undefined;issues={}"><el-option v-for="k in ['RETROFIT','MOVE','RETIRE']" :key="k" :label="labels[k]" :value="k"/></el-select></el-form-item>
      <el-form-item label="所属场站与充电桩" required :error="issues.pile_id"><el-select v-model="form.pile_id" filterable placeholder="搜索场站、桩序列号或编号" @change="issues={};form.station_id=undefined"><el-option v-for="r in info.piles" :key="r.pile_id" :label="stationName(r.station_id)+' / '+r.serial_no+'（桩 '+r.pile_id+'）'" :value="r.pile_id"/></el-select></el-form-item>
      <el-form-item v-if="form.kind==='MOVE'" label="迁移目标场站" required :error="issues.station_id"><el-select v-model="form.station_id" filterable placeholder="选择目标场站" @change="delete issues.station_id"><el-option v-for="r in info.stations" :key="r.station_id" :disabled="r.station_id===pile?.station_id" :label="stationName(r.station_id)+' #'+r.station_id" :value="r.station_id"/></el-select></el-form-item>
    </template>
    <template v-else-if="mode==='修改运营商'">
      <el-form-item label="运营商" required :error="issues.operator_id"><el-select filterable v-model="form.operator_id" placeholder="搜索名称或编号" @change="delete issues.operator_id"><el-option v-for="r in info.operators" :key="r.operator_id" :label="displayName('operator',r.name,r)+' #'+r.operator_id" :value="r.operator_id"/></el-select></el-form-item>
      <el-form-item label="新名称" required :error="issues.name"><el-input v-model.trim="form.name" placeholder="填写运营商名称" maxlength="100"/></el-form-item>
    </template>
    <template v-else-if="mode==='更新手机号'">
      <el-form-item label="用户编号" required :error="issues.user_id"><el-input v-model.trim="form.user_id" inputmode="numeric" maxlength="20" placeholder="填写已核对身份的用户编号"/></el-form-item>
      <el-form-item label="新手机号" required :error="issues.phone"><el-input v-model.trim="form.phone" maxlength="11" inputmode="tel" autocomplete="off" placeholder="11 位手机号"/></el-form-item>
    </template>
    <template v-else-if="mode==='订单申诉'">
      <el-form-item label="申诉类型" required :error="issues.kind"><el-select v-model="form.kind" placeholder="选择问题类型" @change="delete issues.kind"><el-option v-for="k in ['CHARGE','INVOICE_APPEAL','REFUND']" :key="k" :value="k" :label="labels[k]"/></el-select></el-form-item>
      <el-form-item label="本人订单" required :error="issues.order_id"><el-select filterable allow-create default-first-option v-model="form.order_id" placeholder="选择订单或输入编号后回车" @change="delete issues.order_id"><el-option v-for="r in orders" :key="r.order_id" :value="r.order_id" :label="'#'+r.order_id+' / '+displayName('station',r.name,r)+' / '+time(r.starts_at)"/></el-select></el-form-item>
    </template>
    <template v-else>
      <el-form-item label="车队" required :error="issues.fleet_id"><el-select filterable v-model="form.fleet_id" placeholder="选择已确认月账的车队" @change="lookup"><el-option v-for="r in fleets" :key="r.fleet_id" :label="displayName('fleet',r.fleet_name,r)+' #'+r.fleet_id" :value="r.fleet_id"/></el-select></el-form-item>
      <el-form-item label="账期" required :error="issues.month"><el-date-picker type="month" value-format="YYYY-MM" v-model="form.month" placeholder="选择账期" @change="lookup"/></el-form-item>
      <div class="full" v-if="bill||looking">{{looking?'正在核对月账…':bill?.reconciliation_id?'已确认月账 #'+bill.reconciliation_id:'请先到「车辆与月账」确认该月最新账单。'}}</div>
    </template>
    <el-form-item class="full" v-if="!['修改运营商','更新手机号'].includes(mode)" label="申请说明" required :error="issues.reason">
      <el-input type="textarea" v-model="form.reason" :rows="3" maxlength="500" show-word-limit placeholder="填写原因和具体情况，请勿填写密码或银行卡号"/>
    </el-form-item>
    <div class="full"><el-button type="primary" native-type="submit" :disabled="looking">{{mode==='更新手机号'||mode==='修改运营商'?'保存修改':'提交申请'}}</el-button></div>
  </el-form>
  <template v-if="role!=='MEMBERSHIP'">
    <h3>业务申请记录</h3>
    <p><template v-if="role==='OWNER'">在这里跟踪申诉和处理意见。申请获批后，退款或开票仍需单独办理。</template><template v-else-if="role==='ENTERPRISE'">对公结算申请获批后，实际转账需另行办理。</template><template v-else>优先显示待处理申请，最多 200 条。调价通过后按生效日执行，设备变更、开票和资金操作须另行办理。</template></p>
    <div class="flow-toolbar">
      <el-input v-model="search" clearable placeholder="搜索类型、场站、编号或原因" aria-label="搜索申请"/>
      <el-select v-model="status" clearable placeholder="全部状态" aria-label="筛选申请状态"><el-option v-for="(text,k) in statuses" :key="k" :value="k" :label="text"/></el-select>
      <el-button @click="refresh">刷新记录</el-button>
    </div>
    <el-empty v-if="!matches.length&&!loading&&!errors" :image-size="64" :description="list.length?'没有符合条件的申请':'暂无业务申请'"/>
    <article v-for="r in matches.slice((page-1)*6,page*6)" :key="r.application_id">
      <div class="record-title"><strong>{{labels[r.kind]||'业务申请'}} #{{r.application_id}}</strong>
        <el-tag :type="r.status==='APPROVED'?'success':r.status==='REJECTED'?'danger':'warning'">{{statuses[r.status]}}</el-tag>
        <small>{{time(r.created_at)}}</small>
      </div>
      <p>{{r.serial_no}} {{r.station?displayName('station',r.station,r):''}} {{r.order_id?'订单 #'+r.order_id:''}}　{{r.reason}}</p>
      <p v-if="r.reconciliation_id">{{r.enterprise_name}} / {{displayName('fleet',r.fleet_name,r)}} / {{r.month_start}}　应付 ¥{{money(r.payable_amount)}}　净支付 ¥{{money(r.net_paid)}}</p>
      <template v-if="r.tariff_snapshot">
        <p>{{r.tariff_snapshot.valid_from}} 至 {{r.tariff_snapshot.valid_until}}（不含）　起步 ¥{{r.tariff_snapshot.minimum_fee}}　免服务费 {{r.tariff_snapshot.free_minutes}} 分钟　{{r.tariff_snapshot.previous_rule_id?'接续 #'+r.tariff_snapshot.previous_rule_id:''}}</p>
        <p v-for="s in r.tariff_snapshot.bands" :key="s.starts_minute">{{displayMinute(s.starts_minute)}} 至 {{displayMinute(s.ends_minute)}}　{{bandName(s.label)}}　电价 ¥{{s.energy_price}}/kWh　服务费 ¥{{s.service_price}}/{{s.service_basis==='KWH'?'kWh':'分钟'}}</p>
      </template>
      <p v-if="r.conclusion">处理意见　{{r.conclusion}} {{r.rule_id?' / 新版本 #'+r.rule_id:''}}</p>
      <template v-if="reviewable(r)">
        <el-form label-position="top"><el-form-item label="审核依据" required :error="issues[r.application_id]"><el-input @input="delete issues[r.application_id]" v-model="opinions[r.application_id]" placeholder="填写审核结论及依据" maxlength="500"/></el-form-item></el-form>
        <el-button type="primary" @click="submit('review',r.application_id,true)">通过</el-button>
        <el-button @click="submit('review',r.application_id,false)">驳回</el-button>
      </template>
      <p v-if="r.own&&r.status==='PENDING'">本人提交，等待其他有权限的人员审核。</p>
    </article>
    <el-pagination v-if="matches.length>6" v-model:current-page="page" :page-size="6" :total="matches.length" :pager-count="5" layout="prev,pager,next"/>
  </template>
</section>
</template>
<style scoped>
.service{color:#234438;line-height:1.7;font-size:14px;overflow-wrap:anywhere}
.service h3{margin:24px 0 4px;font-size:17px}
.service article{padding:18px 0;border-bottom:1px solid #dce8e0}
.service p{margin:10px 0;color:#49675a}
.service .flow-toolbar .el-input{width:260px}.service .flow-toolbar .el-select{width:150px}
</style>
