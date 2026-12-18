<script setup lang="ts">
import {computed,onMounted,ref,watch} from 'vue'
import {useRoute} from 'vue-router'
import {Search,Download,Refresh,ArrowRight} from '@element-plus/icons-vue'
import {get,money,number,time,exportPage,type Row,type PageResult} from '../api'
import {useRefresh} from '../composables'
import {statusLabel} from '../status'
import {displayName,shortNumber} from '../settlementLabels'
import StatusBadge from '../components/StatusBadge.vue'
import OrderDrawer from '../components/OrderDrawer.vue'
import TransactionManager from '../components/TransactionManager.vue'
import DOperations from '../components/DOperations.vue'
import ArrivalOperations from '../components/ArrivalOperations.vue'
import COperations from '../components/COperations.vue'
type Col={key:string;label:string;type?:string;width?:number;min?:number}
const props=defineProps<{entity:string;title:string}>();const route=useRoute()
const dOperations = ref<InstanceType<typeof DOperations> | null>(null)
const arrivals=ref<InstanceType<typeof ArrivalOperations>|null>(null)
const cOperations = ref<InstanceType<typeof COperations> | null>(null)
import MemberDetails from '../components/MemberDetails.vue'
const memberId = ref<string|null>(null)
const selected=ref(props.entity);const q=ref('');const status=ref('');const page=ref(1);const size=ref(12);const loading=ref(false);const error=ref('');const data=ref<PageResult>({items:[],total:0,page:1,page_size:12,statuses:[]});const drawer=ref(false);const orderId=ref<string|number|null>(null)
const labels:Record<string,{en:string;description:string;columns:Col[]}>={
orders:{en:'CHARGING TRANSACTIONS',description:'每一笔充电，连接设备、费用与资金凭证。',columns:[{key:'order_id',label:'订单编号',width:115},{key:'station_name',label:'场站',min:190},{key:'user_id',label:'用户编号',width:110},{key:'starts_at',label:'开始时间',type:'time',width:175},{key:'total_kwh',label:'电量(kWh)',type:'number',width:115},{key:'payable',label:'应付(元)',type:'money',width:110},{key:'paid',label:'成功支付(元)',type:'money',width:125},{key:'status',label:'状态',type:'status',width:110}]},
settlements:{en:'SETTLEMENT & RECONCILIATION',description:'按场站与账期核对交易，追溯分成、差异与开票。',columns:[{key:'statement_no',label:'结算单号',min:210},{key:'station_name',label:'场站',min:180},{key:'period_start',label:'账期开始',width:120},{key:'period_end',label:'账期结束',width:120},{key:'payable_amount',label:'净结算(元)',type:'money',width:120},{key:'unresolved_difference_count',label:'待处理差异',width:110},{key:'net_invoice_amount',label:'净开票(元)',type:'money',width:120},{key:'status',label:'状态',type:'status',width:110}]},
alarms:{en:'DEVICE OPERATIONS',description:'发现异常、追踪处理，守护充电设施的每一次运行。',columns:[{key:'alarm_id',label:'告警编号',width:110},{key:'station_name',label:'场站',min:190},{key:'alarm_code',label:'告警码',min:180},{key:'alarm_level',label:'等级',type:'status',width:95},{key:'occur_time',label:'发生时间',type:'time',width:180},{key:'work_order_count',label:'工单数',width:85},{key:'status',label:'状态',type:'status',width:115}]},
'work-orders':{en:'MAINTENANCE WORK ORDERS',description:'串联派单、接单、到场、维修与复核。',columns:[{key:'work_order_no',label:'工单编号',min:230},{key:'station_name',label:'场站',min:180},{key:'alarm_code',label:'关联告警',min:160},{key:'maintainer_id',label:'维修人编号',width:115},{key:'dispatch_time',label:'派单时间',type:'time',width:180},{key:'status',label:'状态',type:'status',width:120}]},
inventory:{en:'SPARE PARTS & INVENTORY',description:'从分仓库存到可用数量，让备件流转清晰可见。',columns:[{key:'part_code',label:'备件编码',min:200},{key:'part_name',label:'备件名称',min:170},{key:'warehouse_name',label:'仓库',min:180},{key:'quantity',label:'库存数量',type:'number',width:110},{key:'locked_quantity',label:'锁定数量',type:'number',width:110},{key:'available_quantity',label:'可用数量',type:'number',width:110},{key:'unit',label:'单位',width:80},{key:'updated_at',label:'更新时间',type:'time',width:180}]},
members:{en:'MEMBERS & CUSTOMERS',description:'查看会员档案、车辆规模与账户余额，敏感信息不在此展示。',columns:[{key:'user_id',label:'用户编号',width:140},{key:'level_name',label:'会员等级',min:160},{key:'balance',label:'账户余额(元)',type:'money',width:160},{key:'active_vehicle_count',label:'有效车辆',width:120},{key:'registered_at',label:'注册时间',type:'time',min:190},{key:'status',label:'账户状态',type:'status',width:120}]},
reservations:{en:'RESERVATIONS & ARRIVALS',description:'查看预约时段、车辆资格和履约状态。',columns:[{key:'reservation_id',label:'预约编号',width:120},{key:'station_name',label:'场站',min:200},{key:'user_id',label:'用户编号',width:110},{key:'gun_id',label:'充电枪编号',width:120},{key:'starts_at',label:'预约开始',type:'time',width:180},{key:'ends_at',label:'预约结束',type:'time',width:180},{key:'status',label:'状态',type:'status',width:120}]},
queues:{en:'QUEUE & CHECK-IN',description:'查看现场排队、叫号和到站资格。',columns:[{key:'ticket_no',label:'排队号码',min:170},{key:'station_name',label:'场站',min:200},{key:'user_id',label:'用户编号',width:120},{key:'gun_id',label:'充电枪编号',width:120},{key:'queue_date',label:'排队日期',width:140},{key:'priority_class',label:'优先级',width:120},{key:'status',label:'状态',type:'status',width:120}]},
notices:{en:'ANNOUNCEMENTS & NOTIFICATIONS',description:'查看场站公告、停运通知与发布有效期。',columns:[{key:'notice_id',label:'公告编号',width:110},{key:'title',label:'公告标题',min:250},{key:'station_name',label:'场站',min:190},{key:'notice_type',label:'类型',width:160},{key:'effective_from',label:'生效时间',type:'time',width:180},{key:'status',label:'状态',type:'status',width:110}]},
}
const config=computed(()=>labels[selected.value]||labels.orders)
let requestNumber=0
async function load(){
  const n=++requestNumber
  loading.value=true
  error.value=''
  const entity=selected.value
  const filters={q:q.value.trim(),status:status.value,page:page.value,page_size:size.value}
  const fetchPage=(keyword:string)=>get<PageResult>('/resources/'+entity,{...filters,q:keyword})
  try{
    let value=await fetchPage(filters.q)
    // 优先查真实名称，未命中才按演示场站的原始前缀查找。
    if(n===requestNumber && !value.total && ['orders','settlements'].includes(entity)
      && ['联调充电站','联调运营商'].includes(filters.q)){
      value=await fetchPage('ABD-')
    }
    if(n===requestNumber)data.value=value
  }catch(e){if(n===requestNumber)error.value=(e as Error).message}
  finally{if(n===requestNumber)loading.value=false}
}
function search(){page.value=1;load()}
function openOrder(id:string|number){orderId.value=id;drawer.value=true}
function format(row:Row,col:Col){const value=row[col.key];if(col.type==='money')return money(value);if(col.type==='time')return time(value);if(col.type==='number')return number(value,3);return value??'—'}
function statusValue(row:Row,col:Col){if(selected.value==='members'&&col.key==='status'&&row.status==='ACTIVE')return 'NORMAL';return row[col.key]}
watch(selected,()=>{q.value='';status.value='';page.value=1;load()})
onMounted(()=>{load();if(props.entity==='orders'&&typeof route.query.order==='string')openOrder(route.query.order)})
useRefresh(load)
</script>
<template><div class="page-heading"><div><div class="eyebrow">{{config.en}}</div><h1>{{title}}</h1><p>{{config.description}}</p></div><ArrivalOperations v-if="['reservations','queues','notices'].includes(selected)" :key="selected" ref="arrivals" :module="selected" @changed="load"/><TransactionManager v-if="selected==='orders'" @changed="load"/><DOperations v-if="selected==='members'||selected==='settlements'" :key="selected" ref="dOperations" :module="selected" @changed="load"/><COperations v-if="selected==='alarms'||selected==='work-orders'||selected==='inventory'" ref="cOperations" :module="selected==='inventory'?'inventory':'operations'" @changed="load"/><el-button :icon="Download" @click="exportPage(data.items,config.columns,`${selected}-本页.csv`)" :disabled="!data.items.length">导出本页</el-button></div>
  <div v-if="entity==='alarms'" class="view-tabs"><button :class="{active:selected==='alarms'}" @click="selected='alarms'">设备告警</button><button :class="{active:selected==='work-orders'}" @click="selected='work-orders'">维修工单</button></div>
  <div v-if="entity==='reservations'" class="view-tabs"><button :class="{active:selected==='reservations'}" @click="selected='reservations'">预约记录</button><button :class="{active:selected==='queues'}" @click="selected='queues'">现场排队</button></div>
  <section class="panel resource-panel"><div class="filter-bar"><el-input v-model="q" :prefix-icon="Search" clearable placeholder="输入编号或关键词查询" @keyup.enter="search" @clear="search" aria-label="搜索记录"/><el-select v-if="data.statuses?.length" v-model="status" placeholder="全部状态" clearable @change="search" aria-label="筛选状态"><el-option v-for="item in data.statuses" :key="item" :value="item" :label="statusLabel(selected==='members'&&item==='ACTIVE'?'NORMAL':item)"><StatusBadge :value="selected==='members'&&item==='ACTIVE'?'NORMAL':item"/></el-option></el-select><el-button type="primary" @click="search">查询</el-button><el-button :icon="Refresh" @click="q='';status='';search()">重置</el-button><span class="filter-summary">共 {{number(data.total)}} 条记录</span></div>
    <el-alert v-if="error" :title="error" type="error" show-icon :closable="false"><el-button size="small" @click="load">重试</el-button></el-alert>
    <el-table :data="data.items" v-loading="loading" empty-text="暂无匹配记录，试试调整筛选条件" style="width:100%" :row-key="config.columns[0].key">
      <el-table-column v-for="col in config.columns" :key="selected+col.key" :prop="col.key" :label="col.label" :width="col.width" :min-width="col.min" :align="['money','number'].includes(col.type||'')?'right':'left'" show-overflow-tooltip><template #default="{row}"><button v-if="selected==='orders'&&col.key==='order_id'" class="table-link" @click="openOrder(row.order_id)">#{{row.order_id}}</button><StatusBadge v-else-if="col.type==='status'" :value="statusValue(row,col)"/>
        <span v-else-if="col.key==='statement_no'" :title="row.statement_no">{{shortNumber(row.statement_no)}}</span>
        <span v-else-if="col.key==='station_name' && ['orders','settlements'].includes(selected)" :title="row.station_name">{{displayName('station',row.station_name)}}</span>
        <span v-else>{{format(row,col)}}</span></template></el-table-column>
      <el-table-column v-if="selected==='orders'" label="操作" width="100" fixed="right"><template #default="{row}"><button class="text-link" @click="openOrder(row.order_id)">详情 <el-icon><ArrowRight/></el-icon></button></template></el-table-column>
      <el-table-column v-if="arrivals?.allowed && ['reservations','queues','notices'].includes(selected)" label="操作" width="180" fixed="right">
       <template #default="{row}">
        <template v-if="selected==='notices'">
         <el-button link @click="arrivals?.open('detail',row)">详情</el-button>
         <el-button link type="primary" v-if="row.status==='DRAFT'" @click="arrivals?.open('notice.publish',row)">发布</el-button>
         <el-button link v-if="row.status==='PUBLISHED'" @click="arrivals?.open('notice.withdraw',row)">撤回</el-button>
         <el-button link v-if="row.notice_type==='OUTAGE_TARGETED'&&row.status!=='DRAFT'" @click="arrivals?.open('notice.recovery',row)">恢复通知</el-button>
        </template>
        <template v-else>
         <el-button v-if="['BOOKED','CALLED'].includes(row.status)" link type="primary" @click="arrivals?.open(selected==='queues'?'queue.check-in':'reservation.check-in',row)">到场核验</el-button>
         <el-button v-if="['BOOKED','WAITING','CALLED'].includes(row.status)" link @click="arrivals?.open(selected==='queues'?'queue.cancel':'reservation.cancel',row)">取消</el-button>
         <span v-if="row.status==='CHECKED_IN'">已核验</span>
        </template>
       </template>
      </el-table-column>
      <el-table-column v-if="selected==='settlements'" label="操作" width="100" fixed="right"><template #default="{row}"><button class="text-link" @click="dOperations?.openDetail(row.settlement_id)">详情 <el-icon><ArrowRight/></el-icon></button></template></el-table-column>
      <el-table-column v-if="selected==='work-orders'" label="操作" width="100" fixed="right"><template #default="{row}"><button class="text-link" @click="cOperations?.viewWorkOrder(row.work_order_id)">办理 <el-icon><ArrowRight/></el-icon></button></template></el-table-column>
      <el-table-column v-if="selected==='inventory'" label="操作" width="100" fixed="right"><template #default="{row}"><button class="text-link" @click="cOperations?.viewInventory(row.inventory_id)">流水 <el-icon><ArrowRight/></el-icon></button></template></el-table-column>
    </el-table>
    <div class="pagination-bar"><span>第 {{page}} 页，每页 {{size}} 条</span><el-pagination v-model:current-page="page" v-model:page-size="size" :page-sizes="[12,24,48]" :total="data.total" layout="sizes, prev, pager, next" @current-change="load" @size-change="search" background/></div>
  </section><p v-if="selected==='settlements'" class="table-note">净结算额可为负数，表示跨期退款等形成的返还或结转；账期按左闭右开区间解释。</p><p v-if="selected==='work-orders'" class="table-note">工单复核通过只关闭维修流程；告警和设备恢复还需复核后至少 3 条健康样本且跨度不少于 10 分钟。</p><p v-if="selected==='inventory'" class="table-note">库存流水只可追加或冲正，禁止修改删除；维修角色计划/记录安装，仓库角色办理入库、领用、退库和盘点。</p><OrderDrawer v-model="drawer" :order-id="orderId" @changed="load"/>
      <el-table-column v-if="selected==='members'" label="操作" width="100" fixed="right"><template #default="{row}"><button class="text-link" @click="memberId=String(row.user_id)">会员详情 <el-icon><ArrowRight/></el-icon></button></template></el-table-column>
  <MemberDetails v-if="selected==='members'" :user-id="memberId" @close="memberId=null" @changed="load"/>
</template>
