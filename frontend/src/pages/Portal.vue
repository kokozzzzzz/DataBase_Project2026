<script setup lang="ts">
import {computed,onMounted,ref} from 'vue'
import {ElMessage,ElMessageBox} from 'element-plus'
import {get,post,money,time,type Row} from '../api'
import {statusLabels} from '../status'
import OwnerPanel from './OwnerPanel.vue'
import ServiceApplications from '../components/ServiceApplications.vue'
import FleetPanel from './FleetPanel.vue'

const props=defineProps<{role:string;username:string;csrf:string}>()
defineEmits(['logout'])
const admin=props.role==='ADMIN', owner=props.role==='OWNER'
const heading=admin?'客户服务':owner?'车主服务':'企业车队'
const busy=ref(false), error=ref(''), data=ref<Row>(), query=ref(''), page=ref(1)
const title=computed(()=>owner?'我的充电':admin?'分配账号':'车辆与月账')
const tab=ref('main')
const form=ref<Row>({kind:'OWNER'})
const kinds:Row={INVOICE:'模拟发票',RATING:'服务评价',REPORT:'报障',PRICE:'专属价格申请'}
const labels:Row={...statusLabels,DONE:'已处理',REJECTED:'未通过'}
const choices=computed(()=>form.value.kind==='OWNER'?data.value?.owners:data.value?.enterprises)
const subject=(r:Row)=>r.enterprise_id||r.user_id
const feedback=ref<Row>()
let revision=0, last='', key=''
function fail(e:unknown){
  error.value=e instanceof Error?e.message:'加载失败，请刷新后重试'
  ElMessage.error(error.value)
}
async function load(q=query.value,p=page.value){
  const id=++revision
  error.value=''
  try{
    const fresh=await get('/portal/home',{q,page:p})
    if(id===revision){data.value=fresh;query.value=q;page.value=p}
  }catch(e){if(id===revision){data.value=undefined;fail(e)}}
}
async function send(body:Row,confirmText?:string){
  if(busy.value)return false
  busy.value=true
  try{
    if(confirmText)await ElMessageBox.confirm(confirmText,'请确认',{confirmButtonText:'确认',cancelButtonText:'取消'})
    const current=JSON.stringify(body)
    if(current!==last){last=current;key=crypto.randomUUID()}
    const response=await post('/portal/commands',body,props.csrf,{'Idempotency-Key':key})
    last=''
    ElMessage.success(response.start_receipt?'模拟充电已启动，回执 '+response.start_receipt:response.replayed?'已核对上次保存结果':'已保存')
    await load(query.value,body.action==='start'?1:page.value)
    return true
  }catch(e){if(e!=='cancel'&&e!=='close')fail(e);return false}
  finally{busy.value=false}
}
async function create(){
  if(!form.value.subject_id||!form.value.username||!form.value.password)return fail(new Error('请选择绑定对象，填写账号和密码'))
  if(await send({action:'account',...form.value},'请再次核对账号和绑定对象，开户后不可改绑。'))form.value={kind:form.value.kind}
}
async function respond(approve:boolean){
  if(await send({action:'reply',request_id:feedback.value?.request_id,approve,reply:feedback.value?.reply}))
    feedback.value=undefined
}
onMounted(()=>load())
</script>
<template>
<section class="portal">
  <header>
    <div><small>充衡 &nbsp; CHARGEFLOW</small><h1>{{heading}}</h1></div>
    <div class="line"><span>{{username}}</span><el-button plain @click="load()">刷新</el-button>
      <el-button v-if="!admin" plain @click="$emit('logout')">退出</el-button></div>
  </header>
  <article v-loading="busy">
    <el-alert v-if="error" type="error" :title="error" show-icon @close="error=''"/>
    <template v-if="data">
      <el-tabs v-model="tab">
        <el-tab-pane :label="title" name="main">
          <OwnerPanel v-if="owner" :data="data" :page="page" :send="send" @load="load"/>
          <FleetPanel v-else-if="!admin" :data="data" :send="send"/>
          <el-form v-else label-position="top" style="max-width:480px" @submit.prevent="create">
            <el-form-item label="账号类型"><el-radio-group v-model="form.kind" @change="form.subject_id=undefined">
              <el-radio-button value="OWNER">车主</el-radio-button><el-radio-button value="ENTERPRISE">企业</el-radio-button>
            </el-radio-group></el-form-item>
            <el-form-item label="绑定已登记的车主或企业"><el-select v-model="form.subject_id" filterable>
              <el-option v-for="r in choices" :key="subject(r)" :value="subject(r)" :label="(r.enterprise_name||'车主')+' #'+subject(r)"/>
            </el-select></el-form-item>
            <el-form-item label="登录账号"><el-input v-model="form.username" autocomplete="off" maxlength="64"/></el-form-item>
            <el-form-item label="初始密码（8 至 128 个字符）"><el-input type="password" autocomplete="new-password" show-password v-model="form.password" maxlength="128"/></el-form-item>
            <el-button native-type="submit" type="primary">创建账号</el-button>
          </el-form>
        </el-tab-pane>
        <el-tab-pane v-if="!admin" :label="owner?'订单申诉':'对公结算'" name="applications" lazy>
          <ServiceApplications :role="role" :csrf="csrf" :fleets="data.fleets"/>
        </el-tab-pane>
        <el-tab-pane :label="admin?'处理申请':'服务记录'" name="service">
          <p>最多显示 100 条记录。发票仅作课设演示，专属价格申请由平台回复，回复后不会自动改价。</p>
          <div v-for="r in data.requests" :key="r.request_id" class="ticket">
            <b>{{kinds[r.kind]}} #{{r.request_id}} · {{r.fleet_id?'车队 #'+r.fleet_id:'订单 #'+r.order_id}}</b>
            <el-tag>{{labels[r.status]}}</el-tag>
            <p>{{time(r.created_at)}}　{{r.rating?r.rating+' 星':''}} {{r.content}}</p>
            <p v-if="r.reply">平台回复　{{r.reply}}</p>
            <b v-if="r.invoice_no">模拟发票　{{r.invoice_no}}　¥{{money(r.invoice_amount)}}</b>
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
small{letter-spacing:3px;color:#d7f5ad}h1{margin:8px 0 0;font-size:25px}
article{background:white;margin-top:16px;border-radius:16px;padding:clamp(12px,2.2vw,30px);min-height:350px}
.portal :deep(.line){display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin:10px 0}
.portal :deep(.line .el-button){margin:0}
.portal :deep(.line .el-select),.portal :deep(.line .el-input){width:min(100%,215px)}
.portal :deep(p){line-height:1.7;color:#47655b;margin:10px 0;overflow-wrap:anywhere}
.portal :deep(.ticket){padding:16px 0;border-bottom:1px solid #e2ebe6}
.portal :deep(.summary){background:#eff6e8;border-radius:12px;padding:16px;margin:12px 0;line-height:2}
.ticket b{margin-right:12px}.response{position:sticky;bottom:0;padding:16px;background:#edf6ef}.response .el-input{margin:12px 0}
</style>
