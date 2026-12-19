<script setup lang="ts">
import {time,type Row} from '../api'
import {canReview,parties,metrics,units} from '../finance'
import {displayCell,displayText,settlementLabel} from '../settlementLabels'
defineProps<{detail:Row;role:string;actor:string;canWrite:boolean}>()
const emit=defineEmits<{open:[string,Record<string,string>]}>()
const state:Record<string,string>={PENDING:'待审核',APPROVED:'已批准',REJECTED:'已驳回'}
</script>
<template>
  <h3>外部账单比对</h3>
  <el-table :data="detail.comparisons" empty-text="暂无比对记录" max-height="300">
    <el-table-column prop="settlement_detail_id" label="明细" width="78"/>
    <el-table-column prop="source_reference" :formatter="displayCell" label="来源行号" min-width="115" show-overflow-tooltip/>
    <el-table-column label="比对项目" min-width="175"><template #default="{row}">
      {{metrics[row.metric]}}（{{units[row.metric]}}）<br v-if="row.segment_start">{{row.segment_start?time(row.segment_start):''}}
    </template></el-table-column>
    <el-table-column prop="system_value" label="系统数值" min-width="112"/>
    <el-table-column prop="external_value" label="外部数值" min-width="112"/>
    <el-table-column label="核对结果" min-width="110"><template #default="{row}">{{row.difference_id?'差异 '+row.difference_id:'一致'}}</template></el-table-column>
  </el-table>
  <h3>跨期调整申请</h3>
  <el-table :data="detail.adjustments" empty-text="暂无调整申请" max-height="320">
    <el-table-column prop="request_id" label="申请" width="70"/>
    <el-table-column prop="difference_id" label="差异" width="70"/>
    <el-table-column prop="target_settlement_id" label="目标账单" width="94"/>
    <el-table-column prop="adjustment_amount" label="调整额（元）" min-width="120"/>
    <el-table-column label="申请内容" min-width="180"><template #default="{row}">账号 {{row.submitted_by}}<br>{{time(row.effective_at)}} 生效<br>{{displayText(row.description)}}</template></el-table-column>
    <el-table-column label="处理结果" min-width="130"><template #default="{row}">{{state[row.status]}}<p v-if="row.reviewed_by">账号 {{row.reviewed_by}}，{{row.review_note}}</p></template></el-table-column>
    <el-table-column v-if="role==='ADMIN'" label="审批" width="125" fixed="right"><template #default="{row}">
      <el-button v-if="canReview(role,actor,row)" link type="primary" @click="emit('open','difference.review',{request_id:row.request_id})">审核申请</el-button>
      <small v-else-if="row.status==='PENDING'">请其他管理员审核</small>
    </template></el-table-column>
  </el-table>
  <p v-for="r in detail.incoming_requests" :key="r.request_id">待转入申请 {{r.request_id}}，差异 {{r.difference_id}}，调整 {{r.adjustment_amount}} 元。审核完成前不能确认或开票。</p>
  <h3>整单签署凭证（第 {{detail.evidence_version}} 版）</h3>
  <p>最早签署时间为 {{time(detail.earliest_signature)}}。调整获批后，原单和目标单均须重新签署。</p>
  <div class="proof-row" v-for="(label,party) in parties" :key="party">
    <b>{{label}}</b>
    <span v-if="detail.evidence[party]">{{settlementLabel('decision',detail.evidence[party].decision)}}，{{displayText(detail.evidence[party].signer)}}，{{time(detail.evidence[party].signed_at)}}</span>
    <span v-else>待录入</span>
    <el-button v-if="canWrite&&(detail.statement.status==='GENERATED'||(['CONFIRMED','PAID'].includes(detail.statement.status)&&!detail.evidence[party]))"
      :disabled="!!Number(detail.statement.unresolved_difference_count)"
      @click="emit('open','settlement.evidence',{settlement_id:detail.statement.settlement_id,party:String(party)})">登记{{label}}凭证</el-button>
  </div>
  <details class="table-note">
    <summary>查看全部签署记录（{{detail.evidence_history.length}}）</summary>
    <el-table :data="detail.evidence_history" max-height="320">
      <el-table-column prop="evidence_version" label="版本" width="62"/>
      <el-table-column label="签署方" min-width="110"><template #default="{row}">{{parties[row.party]}} / {{displayText(row.signer)}}</template></el-table-column>
      <el-table-column prop="evidence_reference" :formatter="displayCell" label="凭证编号" min-width="135"/>
      <el-table-column label="签署时间" min-width="166"><template #default="{row}">{{time(row.signed_at)}}</template></el-table-column>
      <el-table-column label="结论" width="86"><template #default="{row}">{{settlementLabel('decision',row.decision)}}</template></el-table-column>
      <el-table-column prop="recorded_by" label="录入账号" min-width="96"/>
    </el-table>
  </details>
</template>
<style scoped>
.proof-row{display:flex;align-items:center;flex-wrap:wrap;gap:14px;padding:12px;background:#eff7f3;margin:6px 0}
.proof-row .el-button{margin-left:auto}
</style>
