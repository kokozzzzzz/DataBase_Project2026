<script setup lang="ts">
import {computed,onMounted,reactive,ref,watch} from 'vue'
import {ElMessage} from 'element-plus'
import {get,operate,money,type Row} from '../api'
const props=defineProps<{orderId?:string|number|null}>(),emit=defineEmits<{changed:[]}>()
const role=ref(''),visible=ref(false),loading=ref(false),saving=ref(false),error=ref(''),action=ref('order.open'),key=ref(crypto.randomUUID())
const form=reactive<Row>({}),admissions=ref<Row[]>([]),coupons=ref<Row[]>([]),detail=ref<Row>(),selectedAdmission=ref('')
const configs:Record<string,{label:string;roles:string[];fields:{key:string;label:string;kind?:string;optional?:boolean;value?:unknown}[]}>= {
 'order.open':{label:'核验资格开单',roles:['ADMIN','STATION'],fields:[{key:'initial_kwh',label:'开单累计表读数（kWh）'},{key:'start_soc',label:'开单SOC（0–100）',kind:'integer',optional:true}]},
 'order.readings':{label:'批量追加可信读数',roles:['ADMIN','STATION'],fields:[]},
 'order.finish':{label:'停止并出账',roles:['ADMIN','STATION'],fields:[{key:'ends_at',label:'结束时间',kind:'datetime'},{key:'end_soc',label:'结束SOC（0–100）',kind:'integer',optional:true},{key:'disconnected',label:'是否断连',kind:'boolean',value:false}]},
 'order.review':{label:'异常订单人工复核',roles:['ADMIN','STATION'],fields:[{key:'ends_at',label:'复核结束时间（不得晚于异常停止时间）',kind:'datetime'},{key:'end_soc',label:'结束SOC（0–100）',kind:'integer',optional:true},{key:'review_note',label:'复核依据（必填）'}]},
 'bill.confirm':{label:'确认账单与优惠券',roles:['ADMIN','STATION'],fields:[]},
 'payment.record':{label:'登记外部支付凭证',roles:['ADMIN','FINANCE'],fields:[{key:'channel',label:'外部支付渠道'},{key:'trade_ref',label:'真实或注明测试用途的外部流水号'},{key:'amount',label:'本次金额（元）'},{key:'success',label:'外部支付是否成功',kind:'boolean',value:true}]},
 'refund.record':{label:'登记成功退款凭证',roles:['ADMIN','FINANCE'],fields:[{key:'payment_id',label:'原成功支付编号'},{key:'refund_ref',label:'外部成功退款流水号'},{key:'amount',label:'本次退款金额（元）'},{key:'reason',label:'退款原因'}]},
}
const actions=computed(()=>Object.entries(configs).filter(([,c])=>c.roles.includes(role.value)))
const fields=computed(()=>configs[action.value]?.fields||[])
function blankReading(){return {read_at:'',cumulative_kwh:''}}
function reset(){const orderId=props.orderId?String(props.orderId):String(form.order_id||'');Object.keys(form).forEach(k=>delete form[k]);if(action.value!=='order.open')form.order_id=orderId;for(const f of fields.value)form[f.key]=f.value??null;if(['order.readings','order.review'].includes(action.value))form.readings=action.value==='order.review'?[]:[blankReading()];form.coupon_id='';detail.value=undefined;coupons.value=[];selectedAdmission.value='';error.value='';key.value=crypto.randomUUID()}
watch(action,reset)
watch([form,selectedAdmission],()=>key.value=crypto.randomUUID(),{deep:true})
watch(()=>form.order_id,()=>{detail.value=undefined;coupons.value=[];form.coupon_id=''})
async function loadDetail(){if(!form.order_id)return;loading.value=true;error.value='';try{const [order,candidates]=await Promise.all([get<Row>('/orders/'+form.order_id),get<Row>('/transactions/coupons',{order_id:form.order_id})]);detail.value=order;coupons.value=candidates.items||[]}catch(e){error.value=(e as Error).message}finally{loading.value=false}}
async function open(){visible.value=true;if(!configs[action.value]?.roles.includes(role.value))action.value=actions.value[0]?.[0]||'payment.record';if(props.orderId&&action.value==='order.open')action.value='order.readings';reset();loading.value=true;try{if(['ADMIN','STATION'].includes(role.value)){const response=await get<Row>('/transactions/admissions');admissions.value=response.items||[]}if(form.order_id)await loadDetail()}catch(e){error.value=(e as Error).message}finally{loading.value=false}}
async function submit(){if(saving.value||loading.value)return;saving.value=true;error.value='';try{
 const body:Row={action:action.value};for(const f of fields.value){const v=form[f.key];if(!f.optional||v!==null&&v!==undefined&&v!=='')body[f.key]=v}
 if(action.value==='order.open'){const admission=admissions.value.find(r=>r.channel+':'+r.admission_id===selectedAdmission.value);if(!admission)throw new Error('请先选择已核验资格；暂无资格时，请先完成预约或排队及到场核验');for(const f of ['channel','admission_id','user_id','vehicle_id','gun_id'])body[f]=admission[f]}
 else body.order_id=form.order_id
 if(action.value==='order.readings')body.readings=form.readings
 if(action.value==='order.review')body.reviewed_readings=form.readings
 if(action.value==='bill.confirm')body.coupon_id=form.coupon_id||null
 const result=await operate<Row>('/transactions/commands',body,key.value)
 ElMessage.success(result.replayed?'已返回此前成功结果':result.state==='REVIEW'?'订单已停止，需人工复核':'操作已保存')
 if(result.starts_at)ElMessage.info('订单 #'+result.object_id+'，开单时间 '+result.starts_at)
 visible.value=false;emit('changed')
 }catch(e){error.value=(e as Error).message}finally{saving.value=false}}
onMounted(async()=>{try{role.value=(await get<Row>('/auth/me')).user.role}catch{role.value=''}})
</script>
<template>
 <el-button v-if="actions.length" type="primary" @click="open">{{props.orderId?'办理此订单':'交易操作'}}</el-button>
 <el-dialog v-model="visible" title="充电交易与凭证登记" width="min(900px,96vw)" :close-on-click-modal="!saving" :show-close="!saving">
  <el-alert title="开单需有效的到场核验资格；金额由后端计费。支付/退款仅登记外部凭证，不实际扣款。时间按北京时间填写，禁止未来读数。" type="info" :closable="false"/>
  <el-alert v-if="error" :title="error" type="error" :closable="false" style="margin-top:12px"/>
  <el-form label-position="top" v-loading="loading" @submit.prevent="submit">
   <el-form-item label="操作"><el-select v-model="action" :disabled="saving"><el-option v-for="[value,c] in actions" :key="value" :value="value" :label="c.label"/></el-select></el-form-item>
   <el-form-item v-if="action==='order.open'" label="已完成到场核验且仍有效的资格（最多100条）" required><el-select v-model="selectedAdmission" filterable no-data-text="暂无有效资格，请先完成到场核验" :disabled="saving"><el-option v-for="a in admissions" :key="a.channel+':'+a.admission_id" :value="a.channel+':'+a.admission_id" :label="a.channel+' #'+a.admission_id+' 用户'+a.user_id+' 车辆'+a.vehicle_id+' 枪'+a.gun_id"/></el-select><el-alert v-if="!loading&&!admissions.length" type="info" show-icon :closable="false" title="暂无可开单资格" description="请先到“预约排队”页面完成预约或现场排队并办理到站核验（或由场站运维人员在核验窗口内办理），核验有效后在此选择资格开单；联调时也可运行 python -m scripts.prepare_a_demo 自动准备当前有效资格。开单时还会检查设备、车主和费率条件。"/></el-form-item>
   <el-form-item v-else label="订单编号（退款须属于此订单的原成功支付）" required><el-input v-model="form.order_id" :disabled="saving" placeholder="输入编号或从订单详情进入"><template #append><el-button :disabled="saving||loading" @click="loadDetail">读取详情</el-button></template></el-input></el-form-item>
   <template v-if="detail"><el-descriptions :column="3" border><el-descriptions-item label="状态">{{detail.order.status}}</el-descriptions-item><el-descriptions-item label="应付">{{money(detail.order.payable)}}</el-descriptions-item><el-descriptions-item label="成功支付">{{money(detail.order.paid)}}</el-descriptions-item><el-descriptions-item label="开始时间">{{detail.order.starts_at}}</el-descriptions-item><el-descriptions-item label="结束时间">{{detail.order.ends_at||'尚未停止'}}</el-descriptions-item><el-descriptions-item label="累计退款">{{money(detail.order.refunded)}}</el-descriptions-item></el-descriptions><p>最近表读数：{{detail.readings.at(-1)?.read_at||'无'}} / {{detail.readings.at(-1)?.cumulative_kwh??'无'}} kWh</p><p v-if="action==='refund.record'">原支付：<span v-for="p in detail.payments" :key="p.payment_id">#{{p.payment_id}} {{p.status}} ¥{{p.amount}}；</span></p></template>
   <el-form-item v-for="f in fields" :key="f.key" :label="f.label" :required="!f.optional"><el-date-picker v-if="f.kind==='datetime'" v-model="form[f.key]" type="datetime" value-format="YYYY-MM-DDTHH:mm:ss" :disabled="saving"/><el-input-number v-else-if="f.kind==='integer'" v-model="form[f.key]" :min="0" :max="100" :precision="0" :disabled="saving"/><el-select v-else-if="f.kind==='boolean'" v-model="form[f.key]" :disabled="saving"><el-option label="是" :value="true"/><el-option label="否" :value="false"/></el-select><el-input v-else v-model="form[f.key]" :disabled="saving" maxlength="255"/></el-form-item>
   <template v-if="['order.readings','order.review'].includes(action)"><p>只补充真实可信读数，不覆盖已存在时间点。结束和峰谷边界须有对应读数，缺失会进入复核。</p><el-table :data="form.readings"><el-table-column label="采样时间（北京时间，精确到秒）" min-width="240"><template #default="{row}"><el-date-picker v-model="row.read_at" type="datetime" value-format="YYYY-MM-DDTHH:mm:ss" :disabled="saving"/></template></el-table-column><el-table-column label="累计表读数（kWh）"><template #default="{row}"><el-input v-model="row.cumulative_kwh" :disabled="saving"/></template></el-table-column><el-table-column width="70"><template #default="{$index}"><el-button link type="danger" :disabled="saving" @click="form.readings.splice($index,1)">移除</el-button></template></el-table-column></el-table><el-button :disabled="saving||form.readings.length>=500" @click="form.readings.push(blankReading())">追加读数</el-button></template>
   <el-form-item v-if="action==='bill.confirm'" label="候选优惠券（可不选，须先读取订单详情）"><el-select v-model="form.coupon_id" clearable :disabled="saving"><el-option v-for="c in coupons" :key="c.coupon_id" :value="c.coupon_id" :label="'#'+c.coupon_id+' '+c.status+' 到期 '+c.valid_to"/></el-select><p>候选券仍需通过所属用户、范围、门槛和有效期校验；已锁券须选回原券。</p></el-form-item>
  </el-form>
  <template #footer><el-button :disabled="saving" @click="visible=false">关闭</el-button><el-button type="primary" :loading="saving" :disabled="loading" @click="submit">{{configs[action]?.label||'提交'}}</el-button></template>
 </el-dialog>
</template>
