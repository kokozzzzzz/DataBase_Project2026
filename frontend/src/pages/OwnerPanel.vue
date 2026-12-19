<script setup lang="ts">
import {ref,computed,onUnmounted,watch} from 'vue'
import {ElMessage} from 'element-plus'
import {get,time,money,type Row} from '../api'
import {joinError,vehicleError,reservationError} from '../portalValidation'
import {stationAddress,displayName,fieldName} from '../settlementLabels'
import {statusLabels} from '../status'
const p=defineProps<{data:Row;page:number;visible:boolean;send:(b:Row,msg?:string)=>Promise<boolean>}>()
const emit=defineEmits(['load'])
const active=ref('找站预约'), q=ref(''),car=ref(''),gun=ref<Row>(),range=ref<string[]>([])
const binding=ref(false),applying=ref(false)
const vehicle=ref<Row>({fast_charge_supported:true}), join=ref<Row>({})
const bindingError=computed(()=>binding.value?vehicleError(vehicle.value):'')
const applicationError=computed(()=>applying.value?joinError(join.value):'')
const cars=computed(()=>p.data.vehicles.filter((v:Row)=>v.vehicle_status==='ACTIVE'))
const labels:Row={...statusLabels,APPROVED:'已入队',REJECTED:'未通过'}
const detail=ref<Row>(), coupon=ref<Row>({}), form=ref<Row>()
const types:Row={invoice:'申请发票',report:'设备报障',rating:'服务评价'}
const tick=ref(0)
const timer=setInterval(()=>tick.value++,1000)
watch(()=>p.data,()=>{
  tick.value=0
  if(!cars.value.some((v:Row)=>v.vehicle_id===car.value))car.value=''
  if(gun.value)gun.value=p.data.guns.find((r:Row)=>r.gun_id===gun.value?.gun_id&&!unavailable(r))
})
const video=ref<HTMLVideoElement>()
const scanning=ref(false)
let scanId=0
let stream:MediaStream|undefined
function stop(){
  ++scanId
  stream?.getTracks().forEach(t=>t.stop())
  stream=undefined
  scanning.value=false
}
onUnmounted(()=>{clearInterval(timer);stop()})
watch([active,()=>p.visible],stop)
function unavailable(row:Row){
  return ['FAULT','DISABLED','OFFLINE','OUTAGE','CLOSED'].includes(row.status)
}
function gunLabel(row:Row){
  const pile=row.serial_no||row.pile_no||row.pile_id
  return (pile?'桩 '+pile+'，':'')+(row.gun_no?'第 '+row.gun_no+' 枪，':'')+'编号 '+row.gun_id
}
function choose(row:Row){
  if(unavailable(row)){
    gun.value=undefined
    ElMessage.warning('当前设备不可用，请更换充电枪')
    return
  }
  gun.value=row
}
async function scan(){
  const Reader=(window as any).BarcodeDetector
  if(!Reader||!navigator.mediaDevices)return ElMessage.warning('当前浏览器无法扫码，请输入枪编号查询')
  const id=++scanId
  scanning.value=true
  try{
    const reader=new Reader({formats:['qr_code']})
    const camera=await navigator.mediaDevices.getUserMedia({video:{facingMode:'environment'}})
    if(id!==scanId||!video.value){camera.getTracks().forEach(t=>t.stop());return}
    stream=camera
    video.value.srcObject=stream
    await video.value.play()
    while(id===scanId&&video.value){
      const [code]=await reader.detect(video.value)
      if(id!==scanId)return
      if(code){
        const match=/^(?:CF-GUN-)?([1-9][0-9]{0,19})$/.exec(code.rawValue)
        if(!match)throw new Error()
        const fresh=await get('/portal/home',{q:match[1]})
        if(id!==scanId)return
        const selected=fresh.guns.find((r:Row)=>String(r.gun_id)===match[1])
        if(!selected)throw new Error()
        choose(selected)
        if(!gun.value){stop();return}
        q.value=match[1]
        stop()
        ElMessage.success('已选中充电枪，请核对场站和编号')
        return
      }
      await new Promise(resolve=>setTimeout(resolve,250))
    }
  }catch{if(id===scanId){stop();ElMessage.warning('无法识别枪码或摄像头不可用，请输入枪编号查询')}}
}
function search(){
  gun.value=undefined
  emit('load',q.value,undefined,1)
}
async function bind(){
  binding.value=true
  if(bindingError.value)return
  if(await p.send({action:'vehicle.bind',vehicle:vehicle.value})){binding.value=false;vehicle.value={fast_charge_supported:true}}
}
async function apply(){
  applying.value=true
  if(applicationError.value)return
  if(await p.send({action:'apply',...join.value})){applying.value=false;join.value={}}
}
async function book(action:string){
  if(!car.value||!gun.value)return ElMessage.warning('请先选择车辆和充电枪')
  const b:Row={action,vehicle_id:car.value,gun_id:gun.value.gun_id}
  if(action==='reserve'){
    const error=reservationError(range.value[0]||'',range.value[1]||'')
    if(error)return ElMessage.warning(error)
    Object.assign(b,{starts_at:range.value[0].length===16?range.value[0]+':00':range.value[0],ends_at:range.value[1].length===16?range.value[1]+':00':range.value[1]})
  }
  if(await p.send(b))active.value='预约排队'
}
async function visit(action:string,r:Row){
  if(await p.send({action,channel:r.channel,admission_id:r.admission_id},action==='cancel'?'确认取消这次预约或排队？':action==='start'&&p.data.demo?'确认开始充电？本次操作仅生成充电记录，不会启动实际设备。':undefined)&&action==='start')active.value='订单'
}
async function inspect(id:string){
  try{detail.value=await get('/portal/orders/'+id)}catch(e){ElMessage.error((e as Error).message)}
}
async function submit(){
  if(!form.value?.content?.trim())return ElMessage.warning('请填写申请或反馈内容')
  if(await p.send({...form.value}))form.value=undefined
}
</script>
<template>
<div class="customer-overview">
  <div><span>车主 {{data.profile.user_id}}</span><strong>{{data.profile.level_name||'普通车主'}}</strong></div>
  <div><span>实名状态</span><strong>{{data.profile.real_name_status==='VERIFIED'?'已实名':data.profile.real_name_status==='REJECTED'?'未通过':'待实名'}}</strong></div>
  <div><span>账户余额</span><strong>¥ {{money(data.profile.balance)}}</strong></div>
  <div><span>可用优惠券</span><strong>{{data.coupons.length}} 张</strong></div>
</div>
<el-alert v-if="data.alerts?.length" type="warning" :closable="false" show-icon :title="'请查看订单　'+data.alerts.map((a:Row)=>'#'+a.order_id+(a.state==='REVIEW'?' 待复核':' 待确认')).join('、')"/>
<el-radio-group v-model="active" class="owner-tabs"><el-radio-button v-for="t in ['找站预约','预约排队','订单','车辆','优惠券','公告']" :key="t" :value="t">{{t}}</el-radio-button></el-radio-group>
<div v-if="active==='找站预约'">
  <div class="line"><el-input v-model.trim="q" maxlength="80" clearable @clear="search" placeholder="场站、地址、运营商或枪编号" @keyup.enter="search"/>
    <el-button type="primary" @click="search">查询场站</el-button>
    <el-button @click="scanning?stop():scan()">{{scanning?'停止扫码':'扫码选枪'}}</el-button>
    <el-button @click="q='';search()">重置</el-button>
    <span>共 {{data.gun_total ?? data.guns.length}} 把充电枪</span></div>
  <video v-if="scanning" ref="video" muted playsinline style="width:min(100%,360px)"></video>
  <div class="station-list" aria-label="可选充电枪">
    <button v-for="row in data.guns" :key="row.gun_id" type="button" :disabled="unavailable(row)"
      :aria-pressed="gun?.gun_id===row.gun_id" @click="choose(row)">
      <strong>{{displayName('station',row.name,row)}}</strong><b>{{labels[row.status]||'状态未知'}}</b>
      <span>{{stationAddress(row)}}</span>
      <span v-if="row.operator_name">{{displayName('operator',row.operator_name,row)}}</span>
      <span>{{gunLabel(row)}}　{{row.gun_type==='DC'?'直流':'交流'}} {{row.max_kw}} kW</span>
    </button>
    <p v-if="!data.guns.length">没有匹配的充电枪，请更换查询条件。</p>
  </div>
  <el-table class="station-table" :data="data.guns" max-height="300" highlight-current-row @row-click="choose">
    <el-table-column label="场站" min-width="165"><template #default="{row}">{{displayName('station',row.name,row)}}</template></el-table-column><el-table-column label="地址" min-width="210"><template #default="{row}">{{stationAddress(row)}}<div v-if="row.operator_name" class="table-note">{{displayName('operator',row.operator_name,row)}}</div></template></el-table-column>
    <el-table-column label="充电枪" width="165"><template #default="{row}">{{row.gun_type==='DC'?'直流':'交流'}} {{row.max_kw}} kW<br>{{gunLabel(row)}}</template></el-table-column>
    <el-table-column label="设备状态" width="105"><template #default="{row}">{{labels[row.status]||"状态未知"}}</template></el-table-column>
    <el-table-column width="90" fixed="right"><template #default="{row}"><el-button link type="primary" :disabled="unavailable(row)" @click.stop="choose(row)">{{gun?.gun_id===row.gun_id?'已选':'选择'}}</el-button></template></el-table-column>
  </el-table>
  <el-pagination v-if="data.gun_total>data.gun_page_size" small layout="prev, pager, next"
    :current-page="data.gun_page" :page-size="data.gun_page_size" :total="data.gun_total" :pager-count="5"
    @current-change="(n:number)=>emit('load',undefined,undefined,n)"/>
  <p v-if="gun">{{displayName('station',gun.name,gun)}}　{{gunLabel(gun)}}　停车费 ¥{{money(gun.parking_fee_hour)}} / 小时</p>
  <p v-if="!cars.length">请先在「车辆」中添加可用车辆。</p>
  <div class="line"><el-select v-model="car" placeholder="选择我的车辆"><el-option v-for="r in cars" :key="r.vehicle_id" :value="r.vehicle_id" :label="(r.plate||fieldName(r,'model'))+' #'+r.vehicle_id"/></el-select>
    <el-button :disabled="!car||!gun" @click="book('queue')">现场排队</el-button></div>
  <div class="line">
    <label>预约开始<el-input v-model="range[0]" type="datetime-local" step="1"/></label>
    <label>预约结束<el-input v-model="range[1]" type="datetime-local" step="1"/></label>
    <el-button type="primary" :disabled="!car||!gun" @click="book('reserve')">提交预约</el-button></div>
  <p>预约时长 5 分钟至 24 小时。排队无需填写时间。</p>
</div>
<div v-else-if="active==='预约排队'">
  <p>最近 100 条记录。排队请等待场站叫号，刷新查看进度。</p>
  <div v-for="r in data.admissions" :key="r.channel+r.admission_id" class="ticket">
    <b>{{r.channel==='QUEUE'?'排队':'预约'}} #{{r.admission_id}}　{{labels[r.status]||"状态未知"}}</b>
    <p>车辆 #{{r.vehicle_id}}　充电枪 #{{r.gun_id}}　{{time(r.starts_at)}} {{r.ends_at?'至 '+time(r.ends_at):''}}</p>
    <el-button v-if="['BOOKED','WAITING','CALLED'].includes(r.status)" @click="visit('cancel',r)">取消</el-button>
    <el-button v-if="data.demo&&['BOOKED','CALLED'].includes(r.status)" @click="visit('arrive',r)">确认到站</el-button>
    <el-button v-if="data.demo&&r.status==='CHECKED_IN'" type="primary" @click="visit('start',r)">开始充电</el-button>
  </div>
  <el-empty v-if="!data.admissions.length" description="暂无预约或排队"/>
</div>
<div v-else-if="active==='车辆'">
  <div class="line" v-for="v in cars" :key="v.vehicle_id">
    <b>{{fieldName(v,'model')}}　{{v.plate}} #{{v.vehicle_id}}</b>
    <el-button @click="applying=false;join={vehicle_id:v.vehicle_id}">申请入队</el-button>
    <el-button @click="send({action:'vehicle.unbind',vehicle_id:v.vehicle_id},'确认停用该车？历史记录会保留。')">停用车辆</el-button>
  </div>
  <div v-if="join.vehicle_id" class="summary">
    车辆 #{{join.vehicle_id}} 入队后，企业可查看入队期间的充电消费和用车人编号。
    <el-form class="business-form" label-position="top" @submit.prevent="apply">
      <el-form-item label="企业全称" required :error="applicationError.includes('企业')?applicationError:''"><el-input v-model.trim="join.enterprise_name" maxlength="150" placeholder="企业全称"/></el-form-item>
      <el-form-item label="车队编号" required :error="applicationError.includes('车队')?applicationError:''"><el-input v-model.trim="join.fleet_id" maxlength="20" inputmode="numeric" placeholder="车队编号"/></el-form-item>
      <div class="full"><el-button type="primary" native-type="submit">提交入队申请</el-button><el-button @click="join={}">取消</el-button></div>
    </el-form>
  </div>
  <p v-for="r in data.applications" :key="r.application_id">车辆 #{{r.vehicle_id}}，{{r.enterprise_name}} / {{displayName('fleet',r.fleet_name,r)}}，申请结果 {{labels[r.status]}}
    <el-button v-if="r.status==='PENDING'" link @click="send({action:'withdraw',application_id:r.application_id},'确认撤回这次入队申请？')">撤回</el-button></p>
  <el-empty v-if="!cars.length" :image-size="56" description="暂无可用车辆，请在下方添加"/>
  <h3>添加车辆</h3>
  <el-form class="business-form" label-position="top" @submit.prevent="bind">
    <el-form-item label="车牌号" required :error="bindingError.includes('车牌')?bindingError:''"><el-input v-model.trim="vehicle.plate" maxlength="12" placeholder="车牌号"/></el-form-item>
    <el-form-item label="车型" required :error="bindingError.includes('车型')?bindingError:''"><el-input v-model.trim="vehicle.model" maxlength="100" placeholder="车型"/></el-form-item>
    <el-form-item label="电池容量（kWh）" required :error="bindingError.includes('电池')?bindingError:''"><el-input v-model.trim="vehicle.battery_capacity_kwh" maxlength="9" inputmode="decimal" placeholder="电池容量（kWh）"/></el-form-item>
    <el-form-item label="最大充电功率（kW）" required :error="bindingError.includes('功率')?bindingError:''"><el-input v-model.trim="vehicle.max_charging_power_kw" maxlength="9" inputmode="decimal" placeholder="最大充电功率（kW）"/></el-form-item>
    <div class="full flow-toolbar"><el-checkbox v-model="vehicle.fast_charge_supported">支持快充</el-checkbox>
      <el-button type="primary" native-type="submit">添加车辆</el-button></div>
  </el-form>
</div>
<div v-else-if="active==='公告'">
  <article class="ticket" v-for="n in data.notices" :key="n.notice_id">
    <el-tag effect="plain">{{n.notice_type==='PUBLIC'?'公开公告':'定向通知'}}</el-tag>
    <b>{{n.title}}</b><p>{{displayName('station',n.name,n)}}　{{time(n.effective_from)}}</p>
    <p style="white-space:pre-wrap">{{n.content}}</p>
  </article>
  <el-empty v-if="!data.notices?.length" description="暂无生效公告"/>
</div>
<div v-else-if="active==='优惠券'">
  <p v-for="r in data.coupons" :key="r.coupon_id">{{displayName('promotion',r.promotion_name,r)}} #{{r.coupon_id}}　满 ¥{{money(r.minimum_spend)}} 可用　{{time(r.valid_to)}} 到期</p>
  <el-empty v-if="!data.coupons.length" description="暂无有效优惠券"/>
</div>
<div v-else>
  <div v-for="r in data.orders" :key="r.order_id" class="ticket">
    <b>#{{r.order_id}}　{{displayName('station',r.name,r)}}　{{labels[r.state]||'状态未知'}} {{r.confirmed_at?'已确认':''}}</b>
    <p class="order-info"><span>{{time(r.starts_at)}}</span><span>{{r.total_kwh??'—'}} kWh</span><span>应付 ¥{{money(r.payable)}}</span><span>已付 ¥{{money(r.paid)}}</span><span>退款 ¥{{money(r.refunded)}}</span></p>
    <p v-if="r.state==='REVIEW'">{{r.review_reason}}</p>
    <p v-if="r.state==='ACTIVE'">已充电 {{Number(r.elapsed)+tick}} 秒　
      <span v-if="r.simulated">预计充电量 {{((Number(r.elapsed)+tick)*Number(r.demo_kw)/3600).toFixed(3)}} kWh，最终以出账为准</span>
      <span v-else>最近累计表读数 {{r.last_meter??'暂无'}} kWh，刷新查看更新</span>
    </p>
    <div class="line order-actions"><el-button @click="inspect(r.order_id)">费用与读数</el-button>
      <el-button v-if="data.demo&&r.simulated&&r.state==='ACTIVE'" type="primary" :disabled="Number(r.elapsed)+tick<5" @click="send({action:'finish',order_id:r.order_id},'确认结束充电并生成账单？')">{{Number(r.elapsed)+tick<5?'满 5 秒可结束':'结束充电'}}</el-button>
      <template v-if="r.state==='BILLED'&&!r.confirmed_at">
        <el-select v-model="coupon[r.order_id]" clearable placeholder="可选优惠券"><el-option v-for="v in data.coupons" :key="v.coupon_id" :value="v.coupon_id" :label="displayName('promotion',v.promotion_name,v)+' #'+v.coupon_id"/></el-select>
        <el-button type="primary" @click="send({action:'confirm',order_id:r.order_id,coupon_id:coupon[r.order_id]||null},'确认后无法更换优惠券，继续吗？')">确认账单</el-button>
      </template>
      <el-button v-if="data.demo&&r.simulated&&r.confirmed_at&&Number(r.payable)>Number(r.paid)" type="primary" @click="send({action:'pay',order_id:r.order_id},'确认登记本次支付？此操作仅更新订单状态，不会扣款。')">确认支付</el-button>
      <el-button v-for="(name,k) in types" :key="k" link type="primary" @click="form={action:k,order_id:r.order_id,content:'',...(k==='rating'?{rating:5}:{})}">{{name}}</el-button>
    </div>
  </div>
  <el-empty v-if="!data.orders.length" description="暂无订单"/>
  <div class="line"><el-button :disabled="page===1" @click="$emit('load',undefined,page-1)">上一页</el-button>{{page}}<el-button :disabled="!data.more" @click="$emit('load',undefined,page+1)">下一页</el-button></div>
</div>
<el-dialog v-if="form" :model-value="true" :title="types[form.action]+'，#'+form.order_id" width="min(450px,94vw)" @close="form=undefined">
  <el-rate v-if="form.action==='rating'" v-model="form.rating"/>
  <el-input v-model="form.content" type="textarea" maxlength="500" :placeholder="form.action==='invoice'?'填写发票抬头':'请描述具体情况'"/>
  <template #footer><el-button type="primary" @click="submit">提交</el-button></template>
</el-dialog>
<el-dialog v-if="detail" :model-value="true" :title="'订单 #'+detail.order_id" width="min(600px,94vw)" @close="detail=undefined">
  <p>原价 ¥{{money(detail.gross_amount)}}　优惠 ¥{{money(detail.discount_amount)}}</p>
  <p v-for="v in detail.fees" :key="v.starts_at">{{time(v.starts_at)}}　电费 ¥{{money(v.energy_amount)}}　服务费 ¥{{money(v.service_amount)}}</p>
  <h3>最近 20 条表计读数</h3><p v-for="v in detail.readings" :key="v.read_at">{{time(v.read_at)}}　{{v.cumulative_kwh}} kWh</p>
</el-dialog>
</template>

<style scoped>
.station-list{display:none}
@media(max-width:720px){
  .station-table{display:none}
  .station-list{display:grid;gap:8px;max-height:300px;overflow:auto;padding:2px}
  .station-list button{display:grid;grid-template-columns:1fr auto;align-items:center;gap:5px;padding:12px;text-align:left;background:white;color:#173e34;border:1px solid #d8e5de;border-radius:12px;line-height:1.45;cursor:pointer}
  .station-list button[aria-pressed=true]{border-color:#087651;background:#eff9f2;box-shadow:inset 0 0 0 1px #087651}
  .station-list button:disabled{background:#f4f6f5;cursor:default}
  .station-list strong{font-size:15px}
  .station-list b{color:#117151}
  .station-list span{grid-column:1/-1;color:#47655b;overflow-wrap:anywhere}
}
</style>
