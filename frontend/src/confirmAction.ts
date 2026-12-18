import { ElMessageBox } from 'element-plus'

// 表单校验后再确认。取消时保留输入，且不发出写请求。
export async function confirmAction(title: string, message: string) {
  try {
    await ElMessageBox.confirm(message, title, {
      type: 'warning', confirmButtonText: '确认办理', cancelButtonText: '返回核对',
      closeOnClickModal: false, distinguishCancelAndClose: true,
    })
    return true
  } catch (e) {
    if (e === 'cancel' || e === 'close') return false
    throw e
  }
}

export function confirmSettlement(action: string, body: Record<string,any>, label: string) {
  const messages: Record<string,string> = {
    'difference.review': '确认' + (body.approve ? '批准' : '驳回') + '调整申请 ' + body.request_id + '？'
      + (body.approve ? '通过后将更新目标账单，双方凭证须重新核对。' : '驳回后需要重新申请。'),
    'difference.adjust': '向结算单 ' + body.target_settlement_id + ' 申请调整 ' + body.adjustment_amount + ' 元，须由其他管理员审核。',
    'settlement.confirm': '确认后将锁定结算单 ' + body.settlement_id + '，请核对双方凭证和应结金额。',
    'invoice.issue': '为结算单 ' + body.settlement_id + ' 登记普通发票 ' + body.invoice_amount + ' 元，抬头为“' + body.invoice_title + '”。',
    'invoice.red': '确认对原票 ' + body.original_invoice_id + ' 红冲 ' + body.invoice_amount + ' 元？请核对原票和累计冲销金额。',
    'coupon.issue': '向 ' + body.user_ids?.length + ' 名用户各发放一张活动 ' + body.promotion_id + ' 的优惠券，确认继续？',
  }
  return messages[action] ? confirmAction(label, messages[action]) : true
}
