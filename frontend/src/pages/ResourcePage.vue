<script setup lang="ts">
import {computed,inject,onMounted,ref,watch} from 'vue'
import {useRoute} from 'vue-router'
import {Search,Download,Refresh,ArrowRight} from '@element-plus/icons-vue'
import {get,money,number,time,exportPage,type Row,type PageResult} from '../api'
import {useRefresh} from '../composables'
import {statusLabel} from '../status'
import {displayText,displayName,fixtureSearch,shortNumber} from '../settlementLabels'
import StatusBadge from '../components/StatusBadge.vue'
import OrderDrawer from '../components/OrderDrawer.vue'
import TransactionManager from '../components/TransactionManager.vue'
import DOperations from '../components/DOperations.vue'
import {arrivalApi} from '../capabilities'
import ArrivalOperations from '../components/ArrivalOperations.vue'
import ArrivalActions from '../components/ArrivalActions.vue'
import COperations from '../components/COperations.vue'
type Col={key:string;label:string;type?:string;width?:number;min?:number}
const props=defineProps<{entity:string;title:string}>();const route=useRoute()
const dOperations = ref<InstanceType<typeof DOperations> | null>(null)
const cOperations = ref<InstanceType<typeof COperations> | null>(null)
import MemberDetails from '../components/MemberDetails.vue'
const operator=inject<{value:Row}>('operator')!.value
const quickActions=ref<InstanceType<typeof ArrivalOperations>>()
const arrival=ref<InstanceType<typeof ArrivalActions>>()
const canDispatch=computed(()=>['ADMIN','MAINTENANCE'].includes(operator.role))
const canReadAlarms=operator.permissions.includes('alarms')
const memberId = ref<string|null>(null)
const selected=ref(props.entity==='alarms'&&!canReadAlarms?'work-orders':props.entity);const q=ref('');const status=ref('');const page=ref(1);const size=ref(12);const loading=ref(false);const error=ref('');const data=ref<PageResult>({items:[],total:0,page:1,page_size:12,statuses:[]});const drawer=ref(false);const orderId=ref<string|number|null>(null)
const labels:Record<string,{description:string;columns:Col[]}>={
orders:{description:'按订单查询计费明细、支付和退款记录。',columns:[{key:'order_id',label:'订单编号',width:115},{key:'station_name',label:'场站',min:190},{key:'user_id',label:'用户编号',width:110},{key:'starts_at',label:'开始时间',type:'time',width:175},{key:'total_kwh',label:'电量(kWh)',type:'number',width:115},{key:'payable',label:'应付(元)',type:'money',width:110},{key:'paid',label:'成功支付(元)',type:'money',width:125},{key:'status',label:'状态',type:'status',width:110}]},
settlements:{description:'按场站与账期核对交易，追溯分成、差异与开票。',columns:[{key:'statement_no',label:'结算单号',min:210},{key:'station_name',label:'场站',min:180},{key:'period_start',label:'账期开始',width:120},{key:'period_end',label:'账期结束',width:120},{key:'payable_amount',label:'净结算(元)',type:'money',width:120},{key:'unresolved_difference_count',label:'待处理差异',width:110},{key:'net_invoice_amount',label:'净开票(元)',type:'money',width:120},{key:'status',label:'状态',type:'status',width:110}]},
alarms:{description:'查看设备告警、维修进度和健康复核结果。',columns:[{key:'alarm_id',label:'告警编号',width:110},{key:'station_name',label:'场站',min:190},{key:'alarm_code',label:'告警码',min:180},{key:'alarm_level',label:'等级',type:'status',width:95},{key:'occur_time',label:'发生时间',type:'time',width:180},{key:'work_order_count',label:'工单数',width:85},{key:'status',label:'状态',type:'status',width:115}]},
'work-orders':{description:'串联派单、接单、到场、维修与复核。',columns:[{key:'work_order_no',label:'工单编号',min:230},{key:'station_name',label:'场站',min:180},{key:'alarm_code',label:'关联告警',min:160},{key:'maintainer_id',label:'维修人编号',width:115},{key:'dispatch_time',label:'派单时间',type:'time',width:180},{key:'status',label:'状态',type:'status',width:120}]},
inventory:{description:'查询各仓库的可用库存、锁定数量与领退流水。',columns:[{key:'part_code',label:'备件编码',min:200},{key:'part_name',label:'备件名称',min:170},{key:'warehouse_name',label:'仓库',min:180},{key:'quantity',label:'库存数量',type:'number',width:110},{key:'locked_quantity',label:'锁定数量',type:'number',width:110},{key:'available_quantity',label:'可用数量',type:'number',width:110},{key:'unit',label:'单位',width:80},{key:'updated_at',label:'更新时间',type:'time',width:180}]},
members:{description:'管理会员等级、关联车辆、车队月结与优惠券。',columns:[{key:'user_id',label:'用户编号',width:140},{key:'level_name',label:'会员等级',min:160},{key:'balance',label:'账户余额(元)',type:'money',width:160},{key:'active_vehicle_count',label:'有效车辆',width:120},{key:'registered_at',label:'注册时间',type:'time',min:190},{key:'status',label:'账户状态',type:'status',width:120}]},
reservations:{description:'查看预约时段、车辆资格和履约状态。',columns:[{key:'reservation_id',label:'预约编号',width:120},{key:'station_name',label:'场站',min:200},{key:'user_id',label:'用户编号',width:110},{key:'gun_id',label:'充电枪编号',width:120},{key:'starts_at',label:'预约开始',type:'time',width:180},{key:'ends_at',label:'预约结束',type:'time',width:180},{key:'status',label:'状态',type:'status',width:120}]},
queues:{description:'查看现场排队、叫号和到站资格。',columns:[{key:'ticket_no',label:'排队号码',min:170},{key:'station_name',label:'场站',min:200},{key:'user_id',label:'用户编号',width:120},{key:'gun_id',label:'充电枪编号',width:120},{key:'queue_date',label:'排队日期',width:140},{key:'priority_class',label:'优先级',width:120},{key:'status',label:'状态',type:'status',width:120}]},
notices:{description:'查看场站公告、停运通知与发布有效期。',columns:[{key:'notice_id',label:'公告编号',width:110},{key:'title',label:'公告标题',min:250},{key:'station_name',label:'场站',min:190},{key:'notice_type',label:'类型',width:160},{key:'effective_from',label:'生效时间',type:'time',width:180},{key:'status',label:'状态',type:'status',width:110}]},
}
const isArrival=computed(()=>['reservations','queues','notices'].includes(selected.value))
const searchHints:Record<string,string>={
  orders:'订单编号、用户编号或场站',settlements:'结算单号、场站或运营商',
  alarms:'告警码或场站名称','work-orders':'工单号、场站或告警码',inventory:'备件编码、名称或仓库',
  members:'用户编号或会员等级',reservations:'预约编号、用户编号或场站',queues:'排队号、用户编号或场站',notices:'公告标题或场站',
}
const config=computed(()=>labels[selected.value]||labels.orders)
const hidden=ref<string[]>([])
const columns=computed(()=>config.value.columns.filter(col=>!hidden.value.includes(col.key)))
function toggle(key:string){
  hidden.value=hidden.value.includes(key)?hidden.value.filter(k=>k!==key):[...hidden.value,key]
}
function download(){
  const rows=data.value.items.map(row=>Object.fromEntries(columns.value.map(col=>{
    const raw=row[col.key]
    const value=col.type==='status'?statusLabel(statusValue(row,col)):col.type==='time'?time(raw):
      ['priority_class','notice_type'].includes(col.key)?statusLabel(raw):raw
    return [col.key,value]
  })))
  exportPage(rows,columns.value,props.title+'-第'+page.value+'页.csv')
}
let requestNumber=0
async function load():Promise<void>{
  const n=++requestNumber
  loading.value=true
  error.value=''
  const entity=selected.value
  const raw=q.value.trim()
  const filters={q:raw,status:status.value,page:page.value,page_size:size.value}
  const fetchPage=(keyword:string)=>get<PageResult>('/resources/'+entity,{...filters,q:keyword})
  try{
    let value=await fetchPage(filters.q)
    // 先查原始名称，再按固定展示名回查。
    if(n===requestNumber && !value.total && config.value.columns.some(c=>['station_name','level_name','part_name','warehouse_name'].includes(c.key))
      && fixtureSearch(filters.q)){
      value=await fetchPage(fixtureSearch(filters.q))
    }
    if(n===requestNumber){
      if(!value.items.length && value.total && page.value>1){page.value=1;return load()}
      data.value=value
    }
  }catch(e){if(n===requestNumber){error.value=(e as Error).message;data.value={items:[],total:0,page:1,page_size:size.value}}}
  finally{if(n===requestNumber)loading.value=false}
}
function search(){page.value=1;load()}
function openOrder(id:string|number){orderId.value=id;drawer.value=true}
function format(row:Row,col:Col){const value=row[col.key];if(['notice_type','priority_class'].includes(col.key))return statusLabel(value);if(col.type==='money')return money(value);if(col.type==='time')return time(value);if(col.type==='number')return number(value,3);return displayText(value)}
function statusValue(row:Row,col:Col){if(selected.value==='members'&&col.key==='status'&&row.status==='ACTIVE')return 'NORMAL';return row[col.key]}
let alarmFilter=''
function showJobs(code:string){alarmFilter=code;selected.value='work-orders'}
watch(selected,()=>{hidden.value=[];data.value={items:[],total:0,page:1,page_size:size.value};q.value=alarmFilter;alarmFilter='';status.value='';page.value=1;load()})
onMounted(()=>{load();if(props.entity==='orders'&&typeof route.query.order==='string'&&/^[1-9][0-9]{0,19}$/.test(route.query.order))openOrder(route.query.order)})
useRefresh(load)
</script>
<template>
  <div class="page-heading"><div><h1>{{title}}</h1><p>{{config.description}}</p></div>
    <div class="action-strip">
      <ArrivalActions v-if="isArrival" :key="selected" ref="arrival" :entity="selected" :role="operator.role" @changed="load"/>
      <ArrivalOperations v-if="isArrival && arrivalApi()" :key="'quick-'+selected" ref="quickActions" :module="selected" @changed="load"/>
      <TransactionManager v-if="selected==='orders'" @changed="load"/>
      <DOperations v-if="selected==='members'||selected==='settlements'" :key="selected" ref="dOperations" :module="selected" @changed="load"/>
      <COperations v-if="selected==='alarms'||selected==='work-orders'||selected==='inventory'" ref="cOperations" :module="selected==='inventory'?'inventory':'operations'" @changed="load"/>
    </div>
  </div>
  <div v-if="entity==='alarms'&&canReadAlarms" class="view-tabs"><button :class="{active:selected==='alarms'}" @click="selected='alarms'">设备告警</button><button :class="{active:selected==='work-orders'}" @click="selected='work-orders'">维修工单</button></div>
  <div v-if="entity==='reservations'" class="view-tabs"><button :class="{active:selected==='reservations'}" @click="selected='reservations'">预约记录</button><button :class="{active:selected==='queues'}" @click="selected='queues'">现场排队</button></div>
  <section class="panel resource-panel"><div class="filter-bar"><el-input v-model="q" :prefix-icon="Search" clearable :placeholder="searchHints[selected]" @keyup.enter="search" @clear="search" aria-label="搜索记录"/><el-select v-if="data.statuses?.length" v-model="status" placeholder="全部状态" clearable @change="search" aria-label="筛选状态"><el-option v-for="item in data.statuses" :key="item" :value="item" :label="statusLabel(selected==='members'&&item==='ACTIVE'?'NORMAL':item)"><StatusBadge :value="selected==='members'&&item==='ACTIVE'?'NORMAL':item"/></el-option></el-select><el-button type="primary" @click="search">查询</el-button><el-button :icon="Refresh" @click="q='';status='';search()">重置</el-button><span class="filter-summary">共 {{number(data.total)}} 条记录</span>
      <el-popover placement="bottom-end" trigger="click" width="190">
        <template #reference><el-button text>显示列</el-button></template>
        <div v-for="(col,i) in config.columns" :key="col.key"><el-checkbox :disabled="i===0" :model-value="!hidden.includes(col.key)" @change="toggle(col.key)">{{col.label}}</el-checkbox></div>
        <el-button link type="primary" @click="hidden=[]">恢复默认</el-button>
      </el-popover>
      <el-button :icon="Download" @click="download" :loading="loading" :disabled="!data.items.length">导出本页</el-button></div>
    <el-alert v-if="error" :title="error" type="error" show-icon :closable="false"><el-button size="small" @click="load">重试</el-button></el-alert>
    <el-table :data="data.items" v-loading="loading" empty-text="暂无匹配记录，试试调整筛选条件" style="width:100%" :row-key="selected==='queues'?'queue_id':config.columns[0].key">
      <el-table-column v-for="col in columns" :key="selected+col.key" :prop="col.key" :label="col.label" :width="col.width" :min-width="col.min" :align="['money','number'].includes(col.type||'')?'right':'left'" show-overflow-tooltip><template #default="{row}"><button v-if="selected==='orders'&&col.key==='order_id'" class="table-link" @click="openOrder(row.order_id)">#{{row.order_id}}</button><StatusBadge v-else-if="col.type==='status'" :value="statusValue(row,col)"/>
        <span v-else-if="col.key==='statement_no'" :title="row.statement_no">{{shortNumber(row.statement_no)}}</span>
        <span v-else-if="col.key==='station_name'" :title="displayName('station',row.station_name)">{{displayName('station',row.station_name)}}</span>
        <span v-else>{{format(row,col)}}</span></template></el-table-column>
      <el-table-column v-if="isArrival" label="操作" :width="quickActions?.allowed ? 206 : 100" fixed="right">
        <template #default="{row}">
          <div class="action-strip">
            <button class="text-link" @click="arrival?.show(row)">详情 <el-icon><ArrowRight/></el-icon></button>
            <template v-if="quickActions?.allowed">
              <template v-if="selected==='notices'">
                <el-button link type="primary" v-if="row.status==='DRAFT'" @click="quickActions?.open('notice.publish',row)">发布</el-button>
                <el-button link v-if="row.status==='PUBLISHED'" @click="quickActions?.open('notice.withdraw',row)">撤回</el-button>
                <el-button link v-if="row.notice_type==='OUTAGE_TARGETED'&&row.status!=='DRAFT'" @click="quickActions?.open('notice.recovery',row)">恢复通知</el-button>
              </template>
              <template v-else>
                <el-button v-if="['BOOKED','CALLED'].includes(row.status)" link type="primary" @click="quickActions?.open(selected==='queues'?'queue.check-in':'reservation.check-in',row)">到场核验</el-button>
                <el-button v-if="['BOOKED','WAITING','CALLED'].includes(row.status)" link @click="quickActions?.open(selected==='queues'?'queue.cancel':'reservation.cancel',row)">取消</el-button>
                <span v-if="row.status==='CHECKED_IN'">已核验</span>
              </template>
            </template>
          </div>
        </template>
      </el-table-column>
      <el-table-column v-if="selected==='alarms'" label="操作" width="110" fixed="right">
        <template #default="{row}">
          <button v-if="canDispatch&&row.status!=='RESOLVED'&&!Number(row.work_order_count)" class="text-link" @click="cOperations?.open('work-order.dispatch',{alarm_id:row.alarm_id})">派单</button>
          <el-popover v-else width="230" trigger="click" placement="left">
            <template #reference><button class="text-link">告警详情</button></template>
            <strong>{{displayText(row.alarm_code)}}</strong><p>充电桩 {{row.pile_id}}，充电枪 {{row.gun_id||'—'}}</p><p>恢复复核结果为{{statusLabel(row.recover_verify_status)}}</p>
            <el-button v-if="Number(row.work_order_count)" link type="primary" @click="showJobs(row.alarm_code)">按告警码查看工单</el-button>
          </el-popover>
        </template>
      </el-table-column>
      <el-table-column v-if="selected==='orders'" label="操作"  width="100" fixed="right"><template #default="{row}"><button class="text-link" @click="openOrder(row.order_id)">详情 <el-icon><ArrowRight/></el-icon></button></template></el-table-column>
      <el-table-column v-if="selected==='settlements'" label="操作" width="100" fixed="right"><template #default="{row}"><button class="text-link" @click="dOperations?.openDetail(row.settlement_id)">详情 <el-icon><ArrowRight/></el-icon></button></template></el-table-column>
      <el-table-column v-if="selected==='members'" label="操作" width="100" fixed="right"><template #default="{row}"><button class="text-link" @click="memberId=String(row.user_id)">会员详情 <el-icon><ArrowRight/></el-icon></button></template></el-table-column>
      <el-table-column v-if="selected==='work-orders'" label="操作" width="100" fixed="right"><template #default="{row}"><button class="text-link" @click="cOperations?.viewWorkOrder(row.work_order_id)">{{canDispatch?'办理':'详情'}} <el-icon><ArrowRight/></el-icon></button></template></el-table-column>
      <el-table-column v-if="selected==='inventory'" label="操作" width="100" fixed="right"><template #default="{row}"><button class="text-link" @click="cOperations?.viewInventory(row.inventory_id)">流水 <el-icon><ArrowRight/></el-icon></button></template></el-table-column>
    </el-table>
    <div class="pagination-bar"><span>第 {{page}} 页，每页 {{size}} 条</span><el-pagination v-model:current-page="page" v-model:page-size="size" :page-sizes="[12,24,48]" :total="data.total" layout="sizes, prev, pager, next" :pager-count="5" @current-change="load" @size-change="search" background/></div>
  </section><p v-if="selected==='settlements'" class="table-note">净结算额可为负数，表示跨期退款等形成的返还或结转；账期按左闭右开区间解释。</p><p v-if="selected==='work-orders'" class="table-note">工单复核通过只关闭维修流程；告警和设备恢复还需复核后至少 3 条健康样本且跨度不少于 10 分钟。</p><p v-if="selected==='inventory'" class="table-note">库存流水只可追加或冲正，禁止修改删除；维修角色计划/记录安装，仓库角色办理入库、领用、退库和盘点。</p><OrderDrawer v-model="drawer" :order-id="orderId" @changed="load"/>
  <MemberDetails v-if="selected==='members'" :user-id="memberId" @close="memberId=null" @changed="load"/>
</template>
