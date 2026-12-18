// 交接包的表单契约。选项与提交由界面适配，未安装接口仅做本地预览。
export type Draft = Record<string, any>
type Kind = 'text'|'memo'|'date'|'datetime'|'id'|'money'|'positive'|'count'|'choice'|'multi'|'private'
type Choices = Record<string,string>
export type Field = {
  key:string; label:string; kind:Kind; choices?:Choices; optional?:boolean
  show?:(draft:Draft)=>boolean
}
export type Plan = {
  action:string; label:string; fields:Field[]; note?:string; batch?:boolean
}
const field=(key:string,label:string,kind:Kind='text',optional=false):Field=>({key,label,kind,optional})
const id=(key:string,label:string)=>field(key,label,'id')
const pick=(key:string,label:string,choices:Choices):Field=>({key,label,kind:'choice',choices})
const stamp=(key:string,label:string,optional=false)=>field(key,label,'datetime',optional)
const plan=(action:string,label:string,fields:Field[],note?:string):Plan=>({action,label,fields,note})
const batch=(action:string,label:string):Plan=>({action,label,fields:[],batch:true,note:'该操作会处理所有符合条件的记录，不限于本页。请先核对影响范围。'})
const stations={'101':'东湖充电站','102':'南门充电站'}
const station=pick('station_id','场站',stations)
const user=pick('user_id','用户',{'301':'用户 301','302':'用户 302'})
export const vehicles=[
  {id:'401',owner:'301',name:'粤A•••01，轿车'},
  {id:'402',owner:'302',name:'沪B•••02，厢式车'},
]
export const guns=[
  {id:'501',station:'101',name:'东湖，桩 DH01 / 1 号枪，A01，可用',ready:true},
  {id:'502',station:'101',name:'东湖，桩 DH02 / 1 号枪，A02，桩离线',ready:false},
  {id:'503',station:'102',name:'南门，桩 NM01 / 2 号枪，B01，可用',ready:true},
]
const arrival=[user,pick('vehicle_id','名下车辆',{}),station,pick('gun_id','充电枪及车位',{})]
const slot=[stamp('starts_at','预约开始'),stamp('ends_at','预约结束')]
const schedule=[...slot,{...pick('source','预约来源',{STAFF:'场站登记',WEB:'网页',APP:'应用',WECHAT:'微信',MINI_PROGRAM:'小程序'}),optional:true},field('late_grace_minutes','宽限分钟（1～120）','count',true)]
const reservation=id('reservation_id','预约编号'), queue=id('queue_id','排队编号')
const reason=field('reason','原因','memo')
const method={...pick('method','核验方式',{STAFF:'人工核验',QR_CODE:'扫码核验',AUTO:'自动核验'}),optional:true}
const checkNote='提前核验不代表可以开单。开单时间与资格以交易页面重新查询的结果为准。'
const notice=id('notice_id','公告编号')
const title=field('title','公告标题'), content=field('content','公告正文','memo')
const severity=pick('severity','公告级别',{INFO:'一般',WARNING:'提醒',EMERGENCY:'紧急'})
const validity=[stamp('effective_from','生效时间'),stamp('effective_to','失效时间',true)]
const vehicle=[
  field('plate','车牌号码','private'), field('model','车型'),
  field('battery_capacity_kwh','电池容量（kWh）','positive'),
  field('max_charging_power_kw','最大充电功率（kW）','positive'),
  pick('fast_charge_supported','支持快充',{yes:'支持',no:'不支持'}),
]
const promotion=id('promotion_id','活动编号')
const activity=[
  field('promotion_name','活动名称'),pick('discount_type','优惠类型',{FIXED:'满减',PERCENTAGE:'折扣'}),
  field('discount_value','优惠值（元或 0～1 折扣系数）','positive'),field('minimum_spend','最低消费（元）','money'),
  {...pick('station_ids','适用场站编号（留空适用全部场站）',stations),kind:'multi' as const,optional:true},
  stamp('valid_from','有效期开始'),stamp('valid_to','有效期结束'),
  field('total_quantity','发行数量','count'),field('per_user_limit','每人限领','count'),
]
const fleet=id('fleet_id','车队编号'), settlement=id('settlement_id','结算单编号')
const invoice=[
  field('invoice_number','发票号码'),field('invoice_amount','开票金额（元）','positive'),
  pick('buyer_type','购买方类型',{PERSONAL:'个人',ENTERPRISE:'企业'}),
  {...field('tax_number','企业税号（仅虚构数据）','private'),show:(d:Draft)=>d.buyer_type==='ENTERPRISE'},
]
const invoiceNote='实际可开金额、差异、双方确认、既有红冲记录须由服务端核验。现有开票入口不提交新字段。'
export const groups:Record<string,{role:string;label:string;plans:Plan[]}>={
  reservations:{role:'STATION',label:'预约与核验',plans:[
    plan('reservation.create','新建预约',[...arrival,...schedule],'枪位状态仅供选择，办理时还会核对时段冲突和停运范围。'),
    plan('reservation.reschedule','改约',[reservation,...schedule]),
    plan('reservation.change-gun','换枪',[reservation,station,pick('new_gun_id','新的充电枪',{}),...schedule]),
    plan('reservation.check-in','预约核验',[reservation,method],checkNote),
    plan('reservation.cancel','取消预约',[reservation,reason],'已消费的资格不能取消。'),
    plan('parking.release','释放车位',[station,pick('occupancy_id','车位占用',{'601':'东湖，A01，已离场'}),pick('reason','释放原因',{VEHICLE_LEFT:'车辆驶离',STAFF:'人工释放',CHECKIN_CANCELLED:'取消核验',OTHER:'其他'})],'有进行中订单时请先完成订单。'),
    batch('admission.expire','处理过期资格'),batch('checkin.release-stale','释放超时占位')
  ]},
  queues:{role:'STATION',label:'排队与叫号',plans:[
    plan('queue.join','加入排队',[...arrival,{...pick('priority_class','排队类别',{WALK_IN:'现场排队',RESERVATION_LATE:'预约迟到'}),optional:true},field('hold_minutes','保留分钟','count',true)]),
    plan('queue.call-next','呼叫下一位',[station],'叫号后需以服务端返回的保留截止时间为准。'),
    plan('queue.check-in','排队核验',[queue,method],checkNote),
    plan('queue.cancel','取消排队',[queue,reason],'已消费的资格不能取消。')
  ]},
  notices:{role:'NOTICE',label:'公告与送达',plans:[
    plan('notice.create','新建公告',[station,pick('notice_type','公告类型',{PUBLIC:'公开公告',OUTAGE_TARGETED:'定向停运'}),
      {...pick('related_outage_plan_id','关联停运计划',{}),show:d=>d.notice_type==='OUTAGE_TARGETED'},
      severity,title,content,...validity]),
    plan('notice.update','编辑公告',[notice,...[title,content,severity,validity[1]].map(f=>({...f,optional:true}))]),
    plan('notice.publish','发布公告',[notice]),
    plan('notice.withdraw','撤回公告',[notice,reason]),
    plan('notice.recovery','发布恢复通知',[id('original_notice_id','原停运公告编号'),title,content,{...severity,optional:true},...validity],'停运结束后方可通知，已通知的范围不可重复发布。'),
    plan('notification.status','登记通知状态',[id('notification_id','通知编号'),pick('status','回执状态',{PENDING:'待发送',SENT:'已发送',FAILED:'发送失败',READ:'已读'}),
      field('provider_message_id','渠道流水号','text',true),{...field('failure_reason','失败原因','memo'),show:d=>d.status==='FAILED'}],'只有收到真实回执后才能变更状态。待发送不代表已送达。'),
    batch('notice.expire','处理过期公告')
  ]},
  members:{role:'MEMBERSHIP',label:'注册与绑车',plans:[
    plan('customer.register','注册并绑定首辆车',[field('phone','手机号','private'),
      pick('registration_channel','注册渠道',{WEB:'网页',APP:'应用',WECHAT:'微信',OTHER:'其他'}),field('real_name','姓名','private',true),
      ...vehicle,field('newcomer_promotion_id','新人活动编号','id',true)],'注册后由管理员人工核验实名。填写新人活动编号时，注册、绑车和发券一起提交。'),
    plan('vehicle.bind','追加绑车',[id('user_id','用户编号'),...vehicle],'车辆归属和重复绑定由服务端校验。')
  ]},
  identity:{role:'ADMIN',label:'实名核验',plans:[
    plan('customer.verify','实名核验',[id('user_id','用户编号'),field('real_name','核验姓名','private'),pick('approve','核验结果',{yes:'通过',no:'拒绝'})],'请依据人工核验结果登记，提交后刷新会员状态。')
  ]},
  campaigns:{role:'MEMBERSHIP',label:'新建活动与额度',plans:[
    plan('promotion.create','创建活动',activity),plan('promotion.update','修改活动',[promotion,...activity]),
    plan('promotion.submit','提交审核',[promotion]),
    plan('fleet.limit','调整车队额度',[fleet,field('limit_amount','额度（元）','positive'),field('effective_from','生效月初（不可追溯）','date'),reason]),
    plan('fleet.orders','车队订单明细',[fleet,field('period_start','账期开始','date'),field('period_end','账期截止（不含）','date'),
      field('page','页码','count'),field('page_size','每页条数','count')],'拟按账期分页查询。额度与实付金额分别统计。')
  ]},
  review:{role:'ADMIN',label:'活动审批',plans:[
    plan('promotion.review','审核活动',[promotion,pick('approve','审核结论',{yes:'同意',no:'拒绝'}),reason],'申请与审核必须由不同人员办理，平台将从登录会话核验身份。'),
    plan('promotion.status','启停活动',[promotion,pick('target_status','目标状态',{ACTIVE:'启用',PAUSED:'暂停',ENDED:'结束'})],'未经审核通过的活动不能启用。')
  ]},
  settlements:{role:'FINANCE',label:'凭证与税号',plans:[
    plan('settlement.evidence','录入双方认可凭证',[settlement,pick('party','签署方',{PLATFORM:'平台',OPERATOR:'运营商'}),
      field('signer','签署人'),field('evidence_reference','凭证编号或来源'),stamp('signed_at','签署时间'),pick('decision','结论',{AGREE:'同意',REJECT:'拒绝'})],
      '每次录入一方的签署凭证。无差异也需保留双方认可依据。'),
    plan('invoice.issue','开票信息',[settlement,field('invoice_title','发票抬头'),...invoice],invoiceNote),
    plan('invoice.red','红冲信息',[id('original_invoice_id','原发票编号'),...invoice],invoiceNote)
  ]}
}

export function options(f:Field,d:Draft){
  if(f.key==='vehicle_id')return vehicles.filter(v=>v.owner===d.user_id).map(v=>({value:v.id,label:v.name,disabled:false}))
  if(f.key==='gun_id'||f.key==='new_gun_id')return guns.filter(g=>f.key==='new_gun_id'||g.station===d.station_id)
    .map(g=>({value:g.id,label:g.name,disabled:!g.ready}))
  if(f.key==='related_outage_plan_id')return d.station_id==='101'?[{value:'901',label:'东湖，DH02 检修',disabled:false}]:[]
  return Object.entries(f.choices||{}).map(([value,label])=>({value,label,disabled:false}))
}

export type Choice={value:string;label:string;disabled:boolean}
export function checkDraft(plan:Plan,d:Draft,live?:Record<string,Choice[]>):Record<string,string>{
  const errors:Record<string,string>={}
  for(const f of plan.fields){
    if(f.show&&!f.show(d))continue
    const value=String(d[f.key]??'').trim()
    if(!value){
      if(!f.optional)errors[f.key]='请填写或选择'+f.label
      continue
    }
    if(f.kind==='id'&&(!/^[1-9]\d{0,19}$/.test(value)||BigInt(value)>18446744073709551615n))errors[f.key]='请输入有效的正整数编号'
    if(f.kind==='count'&&(!/^[1-9]\d{0,9}$/.test(value)||Number(value)>4294967295))errors[f.key]='请输入正整数'
    if(f.kind==='positive'||f.kind==='money'){
      const pattern=f.key==='discount_value'?/^\d{1,6}(\.\d{1,4})?$/:/^\d+(\.\d{1,2})?$/
      if(!pattern.test(value)||(f.kind==='positive'&&!/[1-9]/.test(value)))errors[f.key]='请核对数值和小数位数'
    }
    if(['battery_capacity_kwh','max_charging_power_kw'].includes(f.key)&&Number(value)>=1000000)errors[f.key]='数值须小于 1000000'
    if(f.key==='model'&&value.length>100)errors.model='车型最多 100 字'
    if(f.key==='phone'&&!/^1[3-9]\d{9}$/.test(value))errors.phone='请输入 11 位手机号码'
    if(f.key==='plate'&&!/^[\u4e00-\u9fffA-Za-z0-9-]{5,12}$/.test(value))errors.plate='车牌须为 5～12 位汉字、字母、数字或短横线'
    if(f.key==='real_name'&&(value.length<2||value.length>50))errors.real_name='姓名须为 2～50 个字符'
    if(f.key==='promotion_name'&&value.length>100)errors.promotion_name='活动名最多 100 字'
    if(f.key==='late_grace_minutes'&&Number(value)>120)errors[f.key]='宽限时间最多 120 分钟'
    if(f.key==='hold_minutes'&&Number(value)>60)errors[f.key]='保留时间最多 60 分钟'
    if(f.key==='effective_from'&&plan.action==='fleet.limit'&&!/^(20\d\d|2100)-\d\d-01$/.test(value))errors[f.key]='请选择 2000 至 2100 年的月初第一天'
    if(f.kind==='choice'||f.kind==='multi'){
      const choices=live?.[f.key]??options(f,d)
      const values=f.kind==='multi'?d[f.key]:[d[f.key]]
      if(f.key==='station_ids'&&live){
        if(!Array.isArray(values)||values.length>100||values.some(v=>!/^[1-9]\d{0,19}$/.test(v)||BigInt(v)<1n||BigInt(v)>18446744073709551615n)||new Set(values).size!==values.length)errors[f.key]='请填写最多 100 个不同的有效场站编号'
        continue
      }
      if(!Array.isArray(values)||values.some(v=>!choices.some(o=>o.value===v&&!o.disabled)))errors[f.key]='请重新选择有效选项'
    }
  }
  for(const [a,b] of [['starts_at','ends_at'],['valid_from','valid_to'],['effective_from','effective_to'],['period_start','period_end']]){
    if(d[a]&&d[b]&&d[a]>=d[b])errors[b]='结束时间须晚于开始时间'
  }
  if(d.discount_type==='PERCENTAGE'&&Number(d.discount_value)>1)errors.discount_value='折扣系数应大于 0 且不超过 1'
  if(d.starts_at&&d.ends_at){
    const minutes=(Date.parse(d.ends_at+'+08:00')-Date.parse(d.starts_at+'+08:00'))/60000
    if(!Number.isFinite(minutes)||minutes<5||minutes>1440)errors.ends_at='预约时长须为 5 分钟至 24 小时'
  }
  if(plan.action==='notice.update'&&![d.title,d.content,d.severity,d.effective_to].some(v=>String(v??'').trim()))errors.title='请至少填写一项修改内容'
  if(d.total_quantity&&Number(d.per_user_limit)>Number(d.total_quantity))errors.per_user_limit='限领数不能超过发行量'
  if(plan.batch&&!d.acknowledged)errors.batch='请先核对批量操作范围'
  return errors
}

// 白名单组装请求，不发送选择联动用的辅助字段。
export function buildDraft(plan:Plan,d:Draft){
  const result:Draft=plan.action==='fleet.orders'?{}:{action:plan.action}
  for(const f of plan.fields){
    if(f.show&&!f.show(d))continue
    let v=d[f.key]
    if(typeof v==='string')v=v.trim()
    if(f.key==='station_ids'&&v==null)v=[]
    if(v==null||v==='')continue
    if(f.kind==='datetime'&&v.length===16)v+=':00'
    if(f.kind==='count')v=Number(v)
    if(f.key==='approve'||f.key==='fast_charge_supported')v=v==='yes'
    if(f.key==='station_id'&&['reservation.create','reservation.change-gun','parking.release'].includes(plan.action))continue
    if(vehicle.some(x=>x.key===f.key)) (result.vehicle??={})[f.key]=v
    else result[f.key]=v
  }
  return result
}
