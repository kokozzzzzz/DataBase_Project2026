<script setup lang="ts">
import {computed,onMounted,ref} from 'vue'
import {ElMessage,ElMessageBox} from 'element-plus'
import {get,post,money,time,type Row} from '../api'
import {statusLabels} from '../status'
import OwnerPanel from './OwnerPanel.vue'
import {hasPath} from '../capabilities'
import ServiceApplications from '../components/ServiceApplications.vue'
import FleetPanel from './FleetPanel.vue'

const props=defineProps<{role:string;username:string;csrf:string}>()
defineEmits(['logout'])
const admin=props.role==='ADMIN', owner=props.role==='OWNER'
const heading=admin?'客户服务':owner?'车主服务':'企业车队'
const loading=ref(false), busy=ref(false), error=ref(''), data=ref<Row>(), query=ref(''), page=ref(1)
const title=computed(()=>owner?'我的充电':admin?'分配账号':'车辆与月账')
const tab=ref('main')
const form=ref<Row>({kind:'OWNER'})
const kinds:Row={INVOICE:'发票申请',RATING:'服务评价',REPORT:'报障',PRICE:'专属价格申请'}
const labels:Row={...statusLabels,DONE:'已处理',REJECTED:'未通过'}
const choices=computed(()=>form.value.kind==='OWNER'?data.value?.owners:data.value?.enterprises)
const subject=(r:Row)=>r.enterprise_id||r.user_id
const feedback=ref<Row>()
let revision=0, last='', key=''
function fail(e:unknown){
  const message=e instanceof Error?e.message:'加载失败，请刷新后重试'
  const messages:Record<string,string>={
    '模拟充电至少需要 5 秒，请稍后再结束':'充电满 5 秒后才可结束，请稍后再试',
    '模拟到站、充电及支付仅在演示环境开放':'当前服务暂不支持在线到站、充电和支付',
  }
  error.value=Object.hasOwn(messages,message)?messages[message]:message
  ElMessage.error(error.value)
}
async function load(q=query.value,p=page.value,gunPage=data.value?.gun_page??1){
  loading.value=true
  const id=++revision
  error.value=''
  try{
    const fresh=await get('/portal/home',{q,page:p,...(owner?{gun_page:gunPage,gun_page_size:12}:{})})
    if(id===revision){data.value=fresh;query.value=q;page.value=p}
  }catch(e){if(id===revision){data.value=undefined;fail(e)}}
  finally{if(id===revision)loading.value=false}
}
async function send(body:Row,confirmText?:string){
  if(busy.value||loading.value)return false
  busy.value=true
  try{
    const current=JSON.stringify(body)
    if(confirmText)await ElMessageBox.confirm(confirmText,'请确认',{confirmButtonText:'确认',cancelButtonText:'取消'})
    if(current!==last){last=current;key=crypto.randomUUID()}
    const response=await post('/portal/commands',JSON.parse(current),props.csrf,{'Idempotency-Key':key})
    if(!response?.object_id||!('replayed' in response))throw new Error('请刷新核对办理结果')
    last=''
    ElMessage.success(response.replayed?'已核对上次保存结果':success[body.action]||'办理完成')
    await load(query.value,body.action==='start'?1:page.value)
    return true
  }catch(e){if(e!=='cancel'&&e!=='close')fail(e);return false}
  finally{busy.value=false}
}
const success:Record<string,string>={
 'vehicle.bind':'车辆已绑定','vehicle.unbind':'车辆已解绑',apply:'入队申请已提交',withdraw:'已撤回入队申请',
 reserve:'预约已提交，请在预约排队中查看',queue:'已加入现场排队',arrive:'到场核验完成',cancel:'已取消预约或排队',
 start:'充电已启动',finish:'充电已结束，请查看订单状态',confirm:'账单已确认',pay:'已登记支付，未实际扣款',
 rating:'服务评价已提交',invoice:'发票申请已提交',report:'报障已提交',account:'账号已创建',reply:'已回复申请',
 reconcile:'月账已确认',accept:'入队申请已通过',reject:'入队申请已驳回',remove:'车辆已移出车队',
 issue:'已完成开卡',disable:'已完成停卡',price:'专属价格申请已提交',limit:'额度已更新',
}
const invalid=ref<Row>({})
async function create(){
  invalid.value={}
  if(!form.value.subject_id)invalid.value.subject_id='请选择已登记的车主或企业'
  if(!/^[a-zA-Z0-9_.-]{1,64}$/.test(form.value.username||''))invalid.value.username='请填写账号，仅限字母、数字、点、下划线和短横线'
  if(!form.value.password||form.value.password.length<8)invalid.value.password='密码至少需要 8 个字符'
  if(Object.keys(invalid.value).length)return
  if(await send({action:'account',...form.value},'请再次核对账号和绑定对象，开户后不可改绑。'))form.value={kind:form.value.kind}
}
async function respond(approve:boolean){
  if(!feedback.value?.reply?.trim())return fail(new Error('请填写处理意见'))
  if(await send({action:'reply',request_id:feedback.value?.request_id,approve,reply:feedback.value?.reply},approve?'确认办结这条申请并发送回复？':'确认驳回这条申请并发送回复？'))
    feedback.value=undefined
}
onMounted(()=>load())
</script>
<template>
<section class="portal" :class="{embedded:admin}">
  <header>
    <div class="portal-brand"><img src="../assets/mark.svg" alt="充衡"><h1>{{heading}}</h1></div>
    <div class="line"><span class="portal-name">{{username}}</span><el-button plain :disabled="busy||loading" @click="load()">刷新</el-button>
      <el-button v-if="!admin" plain @click="$emit('logout')">退出</el-button></div>
  </header>
  <article v-loading="busy||loading">
    <el-alert v-if="error" type="error" :title="error" show-icon @close="error=''"/>
    <template v-if="data">
      <el-tabs v-model="tab">
        <el-tab-pane :label="title" name="main">
          <OwnerPanel v-if="owner" :visible="tab==='main'" :data="data" :page="page" :send="send" @load="load"/>
          <FleetPanel v-else-if="!admin" :data="data" :send="send"/>
          <el-form v-else label-position="top" class="business-form" @submit.prevent="create">
            <el-form-item label="账号类型" class="full"><el-radio-group v-model="form.kind" @change="form.subject_id=undefined;invalid={}">
              <el-radio-button value="OWNER">车主</el-radio-button><el-radio-button value="ENTERPRISE">企业</el-radio-button>
            </el-radio-group></el-form-item>
            <el-form-item label="绑定已登记的车主或企业" required :error="invalid.subject_id" class="full"><el-select v-model="form.subject_id" @change="delete invalid.subject_id" filterable>
              <el-option v-for="r in choices" :key="subject(r)" :value="subject(r)" :label="(r.enterprise_name||'车主')+' #'+subject(r)"/>
            </el-select></el-form-item>
            <el-form-item label="登录账号" required :error="invalid.username"><el-input v-model="form.username" @input="delete invalid.username" autocomplete="off" maxlength="64"/></el-form-item>
            <el-form-item label="初始密码（8 至 128 个字符）" required :error="invalid.password"><el-input type="password" autocomplete="new-password" show-password v-model="form.password" @input="delete invalid.password" maxlength="128"/></el-form-item>
            <p class="full">车主只可绑定一个账号，企业可绑定多个账号。开户后不能直接改绑。</p><el-button native-type="submit" :loading="busy" type="primary">创建账号</el-button>
          </el-form>
        </el-tab-pane>
        <el-tab-pane v-if="!admin&&hasPath('/service/commands')" :label="owner?'订单申诉':'对公结算'" name="applications" lazy>
          <ServiceApplications :role="role" :csrf="csrf" :fleets="data.fleets" :orders="data.orders"/>
        </el-tab-pane>
        <el-tab-pane :label="admin?'处理申请':'服务记录'" name="service">
          <p>最近 100 条记录。<template v-if="!owner">价格申请由平台回复，处理后不会自动更改费率。</template></p>
          <div v-for="r in data.requests" :key="r.request_id" class="ticket">
            <b>{{kinds[r.kind]}} #{{r.request_id}}，{{r.fleet_id?'车队 #'+r.fleet_id:'订单 #'+r.order_id}}</b>
            <el-tag>{{labels[r.status]}}</el-tag>
            <p>{{time(r.created_at)}}　{{r.rating?r.rating+' 星':''}} {{r.content}}</p>
            <p v-if="r.reply">平台回复　{{r.reply}}</p>
            <b v-if="r.invoice_no">发票 {{r.invoice_no}}　¥{{money(r.invoice_amount)}}</b>
            <el-button v-if="admin&&r.status==='PENDING'" @click="feedback={request_id:r.request_id,reply:''}">处理</el-button>
          </div>
          <el-empty v-if="!data.requests.length" description="暂无服务记录"/>
          <div v-if="feedback" class="response">
            <b>回复申请 #{{feedback.request_id}}</b><el-input v-model="feedback.reply" maxlength="500" placeholder="填写处理意见"/>
            <el-button type="primary" @click="respond(true)">办结</el-button><el-button @click="respond(false)">驳回</el-button>
            <el-button @click="feedback=undefined">取消</el-button>
          </div>
        </el-tab-pane>
      </el-tabs>
    </template>
  </article>
</section>
</template>
<style scoped>
.portal{max-width:1190px;margin:auto;padding:clamp(10px,3vw,36px);color:#193f34;font-size:14px}
header{display:flex;gap:12px;align-items:center;justify-content:space-between;flex-wrap:wrap;background:#133e34;color:white;border-radius:18px;padding:24px 28px}
h1{font-size:24px}
.portal-brand{display:flex;align-items:center;gap:12px}
.portal-brand img{width:35px}
.portal-name{overflow-wrap:anywhere}
.embedded{padding:0}
.embedded article{padding:0}
.embedded header{border-radius:10px;padding:12px 18px}
.portal :deep(.el-tabs__item){font-size:15px}
.portal :deep(.el-tabs__content){overflow:visible}
.portal :deep(.summary){overflow-wrap:anywhere}
.portal :deep(.line .el-select),.portal :deep(.line .el-input){max-width:100%}
@media(max-width:600px){
  .portal header{padding:14px;gap:8px;border-radius:12px}
  .portal .portal-name{display:none}
  .portal .portal-brand{gap:6px}
  .portal .portal-brand img{width:28px}
  .portal h1{font-size:20px}
  .portal header .line{margin:0}
  .portal .portal-name{max-width:110px}
  .portal :deep(.el-radio-group){row-gap:8px}
  .portal :deep(.el-radio-button__inner){padding:9px 8px;font-size:13px}
  .portal :deep(.line .el-select),.portal :deep(.line .el-input){flex:1 1 100%}
}
@media(min-width:900px) and (max-height:820px){
  .portal:not(.embedded){padding:16px 24px}
  .portal:not(.embedded) header{padding:10px 24px}
  .portal:not(.embedded) article{margin-top:12px;padding:14px 24px}
  .portal:not(.embedded) :deep(.customer-overview){margin:8px 0}
}
article{background:white;margin-top:16px;border-radius:16px;padding:clamp(12px,2.2vw,30px);min-height:350px}
.portal :deep(.line){display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin:10px 0}
.portal :deep(.line .el-button){margin:0}
.portal :deep(.line .el-select),.portal :deep(.line .el-input){width:min(100%,215px)}
.portal :deep(p){line-height:1.7;color:#47655b;margin:10px 0;overflow-wrap:anywhere}
.portal :deep(.ticket){padding:16px 0;border-bottom:1px solid #e2ebe6}
.portal :deep(.summary){background:#eff6e8;border-radius:12px;padding:16px;margin:12px 0;line-height:2}
.ticket b{margin-right:12px}.response{position:sticky;bottom:0;padding:16px;background:#edf6ef}.response .el-input{margin:12px 0}
</style>
