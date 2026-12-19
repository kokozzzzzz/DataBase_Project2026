<script setup lang="ts">
import {confirmAction} from '../confirmAction'
import {computed,onMounted,reactive,ref,watch} from 'vue'
import {useRoute,useRouter} from 'vue-router'
import {displayName} from '../settlementLabels'
import {positiveAmount} from '../portalValidation'
import {statusLabel} from '../status'
import {ElMessage} from 'element-plus'
import {fieldErrors,get,operate,money,type Row} from '../api'
const props=defineProps<{orderId?:string|number|null}>(),emit=defineEmits<{changed:[]}>()
const role=ref(''),visible=ref(false),loading=ref(false),saving=ref(false),error=ref(''),action=ref('order.open'),key=ref(crypto.randomUUID())
const admissionError=ref('')
const issues=ref<Record<string,string>>({})
const form=reactive<Row>({}),admissions=ref<Row[]>([]),coupons=ref<Row[]>([]),detail=ref<Row>(),selectedAdmission=ref('')
const configs:Record<string,{label:string;roles:string[];fields:{key:string;label:string;kind?:string;optional?:boolean;value?:unknown}[]}>= {
 'order.open':{label:'核验资格开单',roles:['ADMIN','STATION'],fields:[{key:'initial_kwh',label:'开单累计表读数（kWh）'},{key:'start_soc',label:'开单SOC（0–100）',kind:'integer',optional:true}]},
 'order.readings':{label:'批量追加可信读数',roles:['ADMIN','STATION'],fields:[]},
 'order.finish':{label:'停止并出账',roles:['ADMIN','STATION'],fields:[{key:'ends_at',label:'结束时间',kind:'datetime'},{key:'end_soc',label:'结束SOC（0–100）',kind:'integer',optional:true},{key:'disconnected',label:'是否断连',kind:'boolean',value:false}]},
 'order.review':{label:'异常订单人工复核',roles:['ADMIN','STATION'],fields:[{key:'ends_at',label:'复核结束时间（不得晚于异常停止时间）',kind:'datetime'},{key:'end_soc',label:'结束SOC（0–100）',kind:'integer',optional:true},{key:'review_note',label:'复核依据（必填）'}]},
 'bill.confirm':{label:'确认账单与优惠券',roles:['ADMIN','STATION'],fields:[]},
 'payment.record':{label:'登记外部支付凭证',roles:['ADMIN','FINANCE'],fields:[{key:'channel',label:'外部支付渠道'},{key:'trade_ref',label:'外部支付流水号'},{key:'amount',label:'本次金额（元）'},{key:'success',label:'外部支付是否成功',kind:'boolean',value:true}]},
 'refund.record':{label:'登记成功退款凭证',roles:['ADMIN','FINANCE'],fields:[{key:'payment_id',label:'原成功支付编号'},{key:'refund_ref',label:'外部成功退款流水号'},{key:'amount',label:'本次退款金额（元）'},{key:'reason',label:'退款原因'}]},
}
const actions=computed(()=>Object.entries(configs).filter(([,c])=>c.roles.includes(role.value)))
const fields=computed(()=>configs[action.value]?.fields||[])
function blankReading(){return {read_at:'',cumulative_kwh:''}}
function reset(){const orderId=props.orderId?String(props.orderId):String(form.order_id||'');Object.keys(form).forEach(k=>delete form[k]);if(action.value!=='order.open')form.order_id=orderId;for(const f of fields.value)form[f.key]=f.value??null;if(['order.readings','order.review'].includes(action.value))form.readings=action.value==='order.review'?[]:[blankReading()];form.coupon_id='';detail.value=undefined;coupons.value=[];selectedAdmission.value='';error.value='';key.value=crypto.randomUUID()}
watch(action,reset)
watch([form,selectedAdmission],()=>{issues.value={};key.value=crypto.randomUUID()},{deep:true})
watch(()=>form.order_id,()=>{detail.value=undefined;coupons.value=[];form.coupon_id=''})
let lookup=0
async function loadDetail(){
 const id=String(form.order_id||'').trim()
 if(!/^[1-9][0-9]{0,19}$/.test(id)){error.value='请填写有效订单编号';return}
 const request=++lookup
 loading.value=true;error.value=''
 try{
  const [order,candidates]=await Promise.all([get<Row>('/orders/'+id),get<Row>('/transactions/coupons',{order_id:id})])
  if(request===lookup&&id===String(form.order_id).trim()){
   detail.value=order
   coupons.value=candidates.items||[]
  }
 }catch(e){if(request===lookup)error.value=(e as Error).message}
 finally{if(request===lookup)loading.value=false}
}
async function admissionOptions(){
 const response=await get<Row>('/transactions/admissions')
 const items:Row[]=response.items||[]
 if(!items.length)return items
 // 设施列表仅返回前 500 条，无法匹配时保留资格原始编号。
 const options=await get<Row>('/facilities/options').catch(()=>null)
 return items.map(a=>{
   const gun=options?.guns?.find((r:Row)=>r.gun_id===a.gun_id)
   const pile=options?.piles?.find((r:Row)=>r.pile_id===gun?.pile_id)
   const site=options?.stations?.find((r:Row)=>r.station_id===a.station_id)
   const station=site?displayName('station',site.name,site):'场站 '+a.station_id
   const device=[station,pile?.serial_no|| (gun?'桩 '+gun.pile_id:''),gun?gun.gun_no+' 号枪（编号 '+a.gun_id+'）':'枪编号 '+a.gun_id,
     pile?'桩'+statusLabel(pile.status):'',gun?'枪'+statusLabel(gun.status):''].filter(Boolean).join(' / ')
   return {...a,device}
 })
}
async function open(){admissions.value=[];admissionError.value='';visible.value=true;if(!configs[action.value]?.roles.includes(role.value))action.value=actions.value[0]?.[0]||'payment.record';if(props.orderId&&action.value==='order.open')action.value='order.readings';reset();loading.value=true;try{if(['ADMIN','STATION'].includes(role.value)){
  try{admissions.value=await admissionOptions()}
  catch(e){admissionError.value='开单资格读取失败。'+(e as Error).message}
 }if(form.order_id)await loadDetail()}catch(e){error.value=(e as Error).message}finally{loading.value=false}}
async function submit(){if(saving.value||loading.value)return;saving.value=true;error.value='';try{
 issues.value=Object.fromEntries(fields.value.filter(f=>!f.optional&&!String(form[f.key]??'').trim()).map(f=>[f.key,'请填写'+f.label]))
 if(action.value==='order.open'&&!selectedAdmission.value)issues.value.admission_id='请先选择到场核验资格'
 if(action.value!=='order.open'&&!/^[1-9][0-9]{0,19}$/.test(String(form.order_id??'')))issues.value.order_id='请填写有效的订单编号'
 if(Object.keys(issues.value).length)throw new Error('请核对标红的字段')
 const body:Row={action:action.value};for(const f of fields.value){const v=form[f.key];if(!f.optional||v!==null&&v!==undefined&&v!=='')body[f.key]=v}
 if(action.value==='order.open'){const admission=admissions.value.find(r=>r.channel+':'+r.admission_id===selectedAdmission.value);if(!admission)throw new Error('请先选择已核验资格；暂无资格时，请先完成预约或排队及到场核验');for(const f of ['channel','admission_id','user_id','vehicle_id','gun_id'])body[f]=admission[f]}
 else body.order_id=form.order_id
 if(action.value==='order.readings')body.readings=form.readings
 if(action.value==='order.review')body.reviewed_readings=form.readings
 if(action.value==='bill.confirm')body.coupon_id=form.coupon_id||null
 if(action.value==='refund.record'||action.value==='payment.record'){
   if(!positiveAmount(body.amount)){issues.value.amount='请填写大于零的金额，最多两位小数';return}
   const refund=action.value==='refund.record'
   if(refund&&!/^[1-9][0-9]{0,19}$/.test(String(body.payment_id??''))){issues.value.payment_id='请填写原成功支付编号';return}
   const text=refund?'按原成功支付 '+body.payment_id+' 登记退款':(body.success?'登记成功支付':'登记失败支付')
   if(!await confirmAction(configs[action.value]!.label,'为订单 '+body.order_id+' '+text+' '+body.amount+' 元？仅登记外部凭证。'))return
 }
 if(action.value==='bill.confirm'&&!await confirmAction('确认账单','确认订单 '+body.order_id+' 的账单？确认后无法更换优惠券。'))return
 const result=await operate<Row>('/transactions/commands',body,key.value)
 ElMessage.success(result.replayed?'已返回此前成功结果':result.state==='REVIEW'?'订单已停止，需人工复核':configs[action.value].label+'完成，编号 #'+result.object_id)
 if(result.starts_at)ElMessage.info('订单 #'+result.object_id+'，开单时间 '+result.starts_at)
 visible.value=false;emit('changed')
 }catch(e){Object.assign(issues.value,fieldErrors(e));error.value=(e as Error).message}finally{saving.value=false}}
const route=useRoute(), router=useRouter()
onMounted(async()=>{
  try{role.value=(await get<Row>('/auth/me')).user.role}catch{role.value='';return}
  const admission=route.query.admission
  if(props.orderId||route.path!=='/orders'||typeof admission!=='string'||
     !/^(QUEUE|RESERVATION):[1-9][0-9]*$/.test(admission)||!configs['order.open'].roles.includes(role.value))return
  await router.replace({path:'/orders'})
  await open()
  if(admissions.value.some(a=>a.channel+':'+a.admission_id===admission))selectedAdmission.value=admission
  else if(!error.value&&!admissionError.value)error.value='这条资格当前不可开单。请核对预约开始时间、有效期和使用状态。'
})
</script>
<template>
 <el-button v-if="actions.length" type="primary" @click="open">{{props.orderId?'办理此订单':'交易操作'}}</el-button>
 <el-dialog v-model="visible" title="充电交易与凭证登记" width="min(900px,96vw)" :close-on-click-modal="!saving" :show-close="!saving" :close-on-press-escape="!saving">
  <el-alert title="开单前请先完成到场核验。系统根据读数计费，采样时间不能晚于当前时间。支付与退款仅登记外部凭证，不发起资金划转。" type="info" :closable="false"/>
  <el-alert v-if="error" :title="error" type="error" :closable="false" style="margin-top:12px"/>
  <el-form label-position="top" v-loading="loading" @submit.prevent="submit">
   <el-form-item label="操作"><el-select v-model="action" :disabled="saving"><el-option v-for="[value,c] in actions" :key="value" :value="value" :label="c.label"/></el-select></el-form-item>
   <el-form-item v-if="action==='order.open'" :error="issues.admission_id" label="已完成到场核验且仍有效的资格（最多100条）" required><el-select v-model="selectedAdmission" filterable no-data-text="暂无有效资格，请先完成到场核验" :disabled="saving"><el-option v-for="a in admissions" :key="a.channel+':'+a.admission_id" :value="a.channel+':'+a.admission_id" :label="(a.channel==='RESERVATION'?'预约':'排队')+' #'+a.admission_id+' 用户'+a.user_id+' 车辆'+a.vehicle_id+' / '+a.device"/></el-select><el-alert v-if="admissionError" type="error" :title="admissionError" :closable="false"/>
     <el-alert v-else-if="!loading&&!admissions.length" type="info" show-icon :closable="false" title="暂无可开单资格" description="请到「预约排队」找到预约记录，或在「现场排队」叫号后点击「到场核验」，再重新打开交易操作。开单时还会检查设备、车主和费率条件。"/>
     <el-button v-if="!loading&&!admissions.length&&!admissionError" link type="primary" @click="router.push('/reservations')">查看预约排队</el-button></el-form-item>
   <el-form-item v-else :error="issues.order_id" label="订单编号（退款须属于此订单的原成功支付）" required><el-input v-model="form.order_id" :disabled="saving" placeholder="输入编号或从订单详情进入"><template #append><el-button :disabled="saving||loading" @click="loadDetail">读取详情</el-button></template></el-input></el-form-item>
   <template v-if="detail"><el-descriptions :column="3" border><el-descriptions-item label="状态">{{statusLabel(detail.order.status)}}</el-descriptions-item><el-descriptions-item label="应付">{{money(detail.order.payable)}}</el-descriptions-item><el-descriptions-item label="成功支付">{{money(detail.order.paid)}}</el-descriptions-item><el-descriptions-item label="开始时间">{{detail.order.starts_at}}</el-descriptions-item><el-descriptions-item label="结束时间">{{detail.order.ends_at||'尚未停止'}}</el-descriptions-item><el-descriptions-item label="累计退款">{{money(detail.order.refunded)}}</el-descriptions-item></el-descriptions><p>最近表读数：{{detail.readings.at(-1)?.read_at||'无'}} / {{detail.readings.at(-1)?.cumulative_kwh??'无'}} kWh</p><p v-if="action==='refund.record'">原支付：<span v-for="p in detail.payments" :key="p.payment_id">#{{p.payment_id}} {{statusLabel(p.status)}} ¥{{p.amount}}；</span></p></template>
   <el-form-item v-for="f in fields" :key="f.key" :label="f.label" :required="!f.optional" :error="issues[f.key]"><el-date-picker v-if="f.kind==='datetime'" v-model="form[f.key]" type="datetime" value-format="YYYY-MM-DDTHH:mm:ss" :disabled="saving"/><el-input-number v-else-if="f.kind==='integer'" v-model="form[f.key]" :min="0" :max="100" :precision="0" :disabled="saving"/><el-select v-else-if="f.kind==='boolean'" v-model="form[f.key]" :disabled="saving"><el-option label="是" :value="true"/><el-option label="否" :value="false"/></el-select><el-input v-else v-model="form[f.key]" :disabled="saving" maxlength="255"/></el-form-item>
   <template v-if="['order.readings','order.review'].includes(action)"><p>只补充真实可信读数，不覆盖已存在时间点。结束和峰谷边界须有对应读数，缺失会进入复核。</p><el-table :data="form.readings"><el-table-column label="采样时间（北京时间，精确到秒）" min-width="240"><template #default="{row}"><el-date-picker v-model="row.read_at" type="datetime" value-format="YYYY-MM-DDTHH:mm:ss" :disabled="saving"/></template></el-table-column><el-table-column label="累计表读数（kWh）"><template #default="{row}"><el-input v-model="row.cumulative_kwh" :disabled="saving"/></template></el-table-column><el-table-column width="70"><template #default="{$index}"><el-button link type="danger" :disabled="saving" @click="form.readings.splice($index,1)">移除</el-button></template></el-table-column></el-table><el-button :disabled="saving||form.readings.length>=500" @click="form.readings.push(blankReading())">追加读数</el-button></template>
   <el-form-item v-if="action==='bill.confirm'" label="候选优惠券（可不选，须先读取订单详情）"><el-select v-model="form.coupon_id" clearable :disabled="saving"><el-option v-for="c in coupons" :key="c.coupon_id" :value="c.coupon_id" :label="'#'+c.coupon_id+' '+statusLabel(c.status)+' 到期 '+c.valid_to"/></el-select><p>候选券仍需通过所属用户、范围、门槛和有效期校验；已锁券须选回原券。</p></el-form-item>
  </el-form>
  <template #footer><el-button :disabled="saving" @click="visible=false">关闭</el-button><el-button type="primary" :loading="saving" :disabled="loading||(action==='order.open'&&!selectedAdmission)" @click="submit">{{configs[action]?.label||'提交'}}</el-button></template>
 </el-dialog>
</template>
