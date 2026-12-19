<script setup lang="ts">
import {computed,nextTick,onMounted,reactive,ref,watch} from 'vue'
import {ElMessage} from 'element-plus'
import {fieldErrors,get,operate,type Row} from '../api'
import {displayName} from '../settlementLabels'
import {validateTimeBands,validateBandPrices,type BandProblem} from '../tariffValidation'
const visible=ref(false),allowed=ref(false),loading=ref(false),saving=ref(false),error=ref('')
const stations=ref<Row[]>([]),rules=ref<Row[]>([]),key=ref(crypto.randomUUID())
const form=reactive({station_id:'',valid_from:'',valid_until:'',free_minutes:0,minimum_fee:'0.00',previous_rule_id:'',bands:[blankBand()]})
const issues=ref<Record<string,string>>({})
const priceProblem=ref<ReturnType<typeof validateBandPrices>>(null)
function priceError(index:number,field:string) {
 const problem=priceProblem.value
 return problem && problem.index===index && problem.field===field ? problem.message : ''
}
const bandProblem=ref<BandProblem|null>(null),bandSection=ref<HTMLElement|null>(null)
function bandRowClass({rowIndex}:{rowIndex:number}){return bandProblem.value?.rows.includes(rowIndex)?'invalid-band':''}
function blankBand(){return {starts_minute:0,ends_minute:1440,label:'FLAT',energy_price:'',service_price:'',service_basis:'KWH'}}
const previous=computed(()=>rules.value.find(r=>r.rule_id===form.previous_rule_id))
let sequence=0
watch(()=>form.station_id,async id=>{const current=++sequence;rules.value=[];form.previous_rule_id='';loading.value=!!id;error.value='';if(!id)return;try{const response=await get<{items:Row[]}>('/facilities/tariffs',{station_id:id});if(current===sequence)rules.value=response.items}catch(e){if(current===sequence)error.value=(e as Error).message}finally{if(current===sequence)loading.value=false}})
watch(form,()=>{issues.value={};key.value=crypto.randomUUID();bandProblem.value=null;priceProblem.value=null},{deep:true})
async function open(){issues.value={};bandProblem.value=null;priceProblem.value=null;visible.value=true;error.value='';loading.value=true;try{const response=await get<Row>('/facilities/options');stations.value=response.stations||[]}catch(e){error.value=(e as Error).message}finally{loading.value=false}}
async function submit(){if(saving.value||loading.value)return
 error.value=''
 issues.value={}
 bandProblem.value=validateTimeBands(form.bands)
 priceProblem.value=bandProblem.value?null:validateBandPrices(form.bands)
 if(bandProblem.value||priceProblem.value){
   await nextTick()
   const target=bandSection.value?.querySelector<HTMLInputElement>('.price-invalid input, .invalid-band .end-minute input')??bandSection.value
   target?.scrollIntoView({behavior:'smooth',block:'center'});
   target?.focus({preventScroll:true})
   return
 }
 if(!form.valid_from)issues.value.valid_from='请选择生效日'
 if(!form.valid_until)issues.value.valid_until='请选择截止日'
 else if(form.valid_from&&form.valid_until<=form.valid_from)issues.value.valid_until='截止日须晚于生效日'
 if(Object.keys(issues.value).length){error.value='请核对标红的日期';return}
 saving.value=true;error.value='';try{const result=await operate('/facilities/commands',{action:'tariff.publish',station_id:form.station_id,valid_from:form.valid_from,valid_until:form.valid_until,free_minutes:form.free_minutes,minimum_fee:form.minimum_fee,bands:form.bands,previous_rule_id:form.previous_rule_id||null,expected_previous_until:previous.value?.valid_until||null},key.value);ElMessage.success(result.pending?'调价申请 #'+result.object_id+' 已提交，须由另一名管理员审核后生效':result.replayed?'已返回此前发布结果':'费率已发布');visible.value=false;form.station_id=''}catch(e){issues.value=fieldErrors(e);error.value=(e as Error).message}finally{saving.value=false}}
onMounted(async()=>{try{const response=await get<Row>('/auth/me');allowed.value=['ADMIN','STATION'].includes(response.user.role)}catch{allowed.value=false}})
</script>
<template>
 <el-button v-if="allowed" @click="open">费率发布</el-button>
 <el-dialog v-model="visible" title="场站费率版本" width="min(1080px,96vw)" :close-on-click-modal="!saving" :show-close="!saving" :close-on-press-escape="!saving">
  <el-alert type="info" :closable="false" title="新版本须从明天或之后生效；日期左闭右开。接续已有版本会将其截止日期调整到新生效日，不改写旧价格及已出账金额。"/>
  <el-alert v-if="error" type="error" :title="error" :closable="false" style="margin:12px 0"/>
  <el-form label-position="top" v-loading="loading" @submit.prevent="submit">
   <el-form-item :error="issues.station_id" label="场站" required><el-select v-model="form.station_id" filterable :disabled="saving"><el-option v-for="s in stations" :key="s.station_id" :value="s.station_id" :label="displayName('station',s.name,s)+' (#'+s.station_id+')'"/></el-select></el-form-item>
   <el-table :data="rules" empty-text="该场站暂无费率版本" max-height="230"><el-table-column prop="rule_id" label="版本编号"/><el-table-column prop="valid_from" label="生效日（含）"/><el-table-column prop="valid_until" label="截止日（不含）"/><el-table-column label="时段"><template #default="{row}"><div v-for="b in row.bands" :key="b.band_id">{{b.starts_minute}}–{{b.ends_minute}} 分：电价{{b.energy_price}}，服务价{{b.service_price}} / {{b.service_basis}}</div></template></el-table-column></el-table>
   <p>显示最近100个版本。时段按当天第几分钟填写，0为00:00、1440为24:00；须连续覆盖全天。</p>
   <el-form-item :error="issues.valid_from" label="新版本生效日（含）" required><el-date-picker v-model="form.valid_from" type="date" value-format="YYYY-MM-DD" :disabled="saving"/></el-form-item>
   <el-form-item :error="issues.valid_until" label="新版本截止日（不含）" required><el-date-picker v-model="form.valid_until" type="date" value-format="YYYY-MM-DD" :disabled="saving"/></el-form-item>
   <el-form-item label="明确接续的旧版本（不接续则留空）"><el-select v-model="form.previous_rule_id" clearable :disabled="saving"><el-option v-for="r in rules" :key="r.rule_id" :value="r.rule_id" :label="'#'+r.rule_id+' '+r.valid_from+' 至 '+r.valid_until"/></el-select></el-form-item>
   <el-form-item :error="issues.free_minutes" label="免费服务分钟（只免服务费）"><el-input-number v-model="form.free_minutes" :min="0" :max="65535" :precision="0" :disabled="saving"/></el-form-item>
   <el-form-item :error="issues.minimum_fee" label="优惠前最低费用（元）"><el-input v-model="form.minimum_fee" :disabled="saving"/></el-form-item>
   <section ref="bandSection" tabindex="-1" aria-label="费率时段设置"><el-alert v-if="bandProblem" :title="bandProblem.message" type="error" show-icon :closable="false" role="alert" style="margin:12px 0"/><el-table :data="form.bands" :row-class-name="bandRowClass"><el-table-column label="开始分钟" min-width="100"><template #default="{row}"><el-input-number v-model="row.starts_minute" :min="0" :max="1439" :precision="0" :controls="false" :disabled="saving" style="width:100%"/></template></el-table-column><el-table-column label="结束分钟" class-name="end-minute" min-width="165"><template #default="{row,$index}"><el-input-number v-model="row.ends_minute" aria-label="结束分钟" :min="1" :max="1440" :precision="0" :controls="false" :disabled="saving" style="width:100%"/><p v-if="bandProblem?.rows.includes($index)" class="band-error">{{bandProblem.message}}</p></template></el-table-column><el-table-column label="峰平谷" min-width="110"><template #default="{row}"><el-select v-model="row.label" :disabled="saving"><el-option label="谷" value="VALLEY"/><el-option label="平" value="FLAT"/><el-option label="峰" value="PEAK"/></el-select></template></el-table-column><el-table-column label="电价（元/kWh）" min-width="135"><template #default="{row,$index}">
     <div :class="{'price-invalid':priceError($index,'energy_price')}">
       <el-input v-model="row.energy_price" :disabled="saving"/>
       <p v-if="priceError($index,'energy_price')" class="band-error" role="alert">{{priceError($index,'energy_price')}}</p>
     </div>
   </template></el-table-column><el-table-column label="服务价（元）" min-width="135"><template #default="{row,$index}">
     <div :class="{'price-invalid':priceError($index,'service_price')}">
       <el-input v-model="row.service_price" :disabled="saving"/>
       <p v-if="priceError($index,'service_price')" class="band-error" role="alert">{{priceError($index,'service_price')}}</p>
     </div>
   </template></el-table-column><el-table-column label="服务计价单位" min-width="135"><template #default="{row}"><el-select v-model="row.service_basis" :disabled="saving"><el-option label="每kWh" value="KWH"/><el-option label="每分钟" value="MINUTE"/></el-select></template></el-table-column><el-table-column width="75"><template #default="{ $index }"><el-button link type="danger" :disabled="saving||form.bands.length===1" @click="form.bands.splice($index,1)">移除</el-button></template></el-table-column></el-table>
   <el-button :disabled="saving||form.bands.length>=48" @click="form.bands.push(blankBand())">添加时段</el-button></section>
  </el-form>
  <template #footer><el-button :disabled="saving" @click="visible=false">关闭</el-button><el-button type="primary" :loading="saving" :disabled="loading||!form.station_id" @click="submit">{{rules.length?'提交调价审核':'发布初始费率'}}</el-button></template>
 </el-dialog>
</template>

<style scoped>
:deep(.invalid-band td.el-table__cell){background:var(--el-color-danger-light-9)}
.price-invalid :deep(.el-input__wrapper), :deep(.invalid-band .end-minute .el-input__wrapper){box-shadow:0 0 0 1px var(--el-color-danger) inset}
</style>
