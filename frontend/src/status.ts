export const statusLabels:Record<string,string>={READY:'可用',OPEN:'待处理',CLOSED:'已关闭',OCCUPIED:'充电中',FAULT:'故障',OFFLINE:'离线',DISABLED:'已禁用',OUTAGE:'计划停运',ACTIVE:'进行中',REVIEW:'待复核',BILLED:'已出账',SUCCESS:'成功',FAILED:'失败',LOW:'低',MEDIUM:'中',HIGH:'高',CRITICAL:'紧急',ACKNOWLEDGED:'已受理',RESOLVED:'已恢复',ASSIGNED:'待接单',ACCEPTED:'已接单',ARRIVED:'已到场',REPAIRED:'待复核',REPAIR_REQUIRED:'需返修',GENERATED:'已生成',CONFIRMED:'已确认',PAID:'已结清',DRAFT:'草稿',VOID:'已作废',BOOKED:'已预约',CHECKED_IN:'已核验',CONSUMED:'已使用',CANCELLED:'已取消',EXPIRED:'已过期',PUBLISHED:'已发布',WITHDRAWN:'已撤回',AVAILABLE:'可使用',USED:'已核销',LOCKED:'已锁定',WAITING:'排队中',CALLED:'已叫号',PENDING:'待处理',PASS:'通过',NORMAL:'正常',SCHEDULED:'已安排',COMPLETED:'已完成',INACTIVE:'已停用',SUSPENDED:'已暂停',PENDING_CONFIRMATION:'待确认',PLANNED:'待领料',ISSUED:'已领用',RECEIPT:'入库',ISSUE:'领用',RETURN:'退库',ADJUSTMENT:'盘点调整',REVERSAL:'冲正'}
export const statusLabel=(value:unknown)=>statusLabels[String(value)]||String(value??'—')

const roleLabels: Record<string,string>={ADMIN:'管理员',VIEWER:'只读查看',STATION:'场站运营',
  MAINTENANCE:'设备运维',WAREHOUSE:'仓库管理',MEMBERSHIP:'会员运营',FINANCE:'财务结算',NOTICE:'公告运营'}
export const roleLabel=(role:string)=>roleLabels[role]??role
