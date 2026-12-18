export const statusLabels:Record<string,string>={
  APPROVED:'已批准', CANCELLED_BY_USER:'用户已取消', SUBMITTED:'待审核', PROCESSING:'处理中', REVOKED:'已撤销',
  STAFF:'工作人员', WEB:'网页', APP:'应用', WECHAT:'微信', MINI_PROGRAM:'小程序',
  PUBLIC:'公开公告', OUTAGE_TARGETED:'定向停运', WALK_IN:'现场排队', RESERVATION_LATE:'预约迟到',
  INFO:'一般', WARNING:'提醒', EMERGENCY:'紧急', READ:'已读', SENT:'已发送', SMS:'短信',
  PUSH:'推送', IN_APP:'站内信', PASSED:'已通过', REJECTED:'已拒绝', UNVERIFIED:'待认证',
  VERIFIED:'已认证', REPAIR:'维修', INSPECTION:'检查', PREVENTIVE:'预防性维护',
  READY:'可用',OPEN:'待处理',CLOSED:'已关闭',OCCUPIED:'充电中',FAULT:'故障',OFFLINE:'离线',DISABLED:'已禁用',OUTAGE:'计划停运',ACTIVE:'进行中',REVIEW:'待复核',BILLED:'已出账',SUCCESS:'成功',FAILED:'失败',LOW:'低',MEDIUM:'中',HIGH:'高',CRITICAL:'紧急',ACKNOWLEDGED:'已受理',RESOLVED:'已恢复',ASSIGNED:'待接单',ACCEPTED:'已接单',ARRIVED:'已到场',REPAIRED:'待复核',REPAIR_REQUIRED:'需返修',GENERATED:'已生成',CONFIRMED:'已确认',PAID:'已结清',DRAFT:'草稿',VOID:'已作废',BOOKED:'已预约',CHECKED_IN:'已核验',CONSUMED:'已使用',CANCELLED:'已取消',EXPIRED:'已过期',PUBLISHED:'已发布',WITHDRAWN:'已撤回',AVAILABLE:'可使用',USED:'已核销',LOCKED:'已锁定',WAITING:'排队中',CALLED:'已叫号',PENDING:'待处理',PASS:'通过',NORMAL:'正常',SCHEDULED:'已安排',COMPLETED:'已完成',INACTIVE:'已停用',SUSPENDED:'已暂停',PENDING_CONFIRMATION:'待确认',PLANNED:'待领料',ISSUED:'已领用',RECEIPT:'入库',ISSUE:'领用',RETURN:'退库',ADJUSTMENT:'盘点调整',REVERSAL:'冲正'}
export const statusLabel=(value:unknown)=>statusLabels[String(value)]||String(value??'—')

const roleLabels: Record<string,string>={ADMIN:'管理员',VIEWER:'只读查看',STATION:'场站运营',
  MAINTENANCE:'设备运维',WAREHOUSE:'仓库管理',MEMBERSHIP:'会员运营',FINANCE:'财务结算',NOTICE:'公告运营'}
export const roleLabel=(role:string)=>roleLabels[role]??role
