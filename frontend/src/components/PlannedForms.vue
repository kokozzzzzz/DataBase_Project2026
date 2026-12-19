<script setup lang="ts">
import {computed,ref,watch} from 'vue'
import {groups,options,checkDraft,type Draft} from '../previewCatalog'
const props=defineProps<{group:string;role:string}>()
const group=computed(()=>groups[props.group])
const allowed=computed(()=>props.role==='ADMIN'||props.role===group.value.role)
const visible=ref(false), checked=ref(false)
const selected=ref(''), draft=ref<Draft>({})
const plan=computed(()=>group.value.plans.find(p=>p.action===selected.value)??group.value.plans[0])
const fields=computed(()=>plan.value.fields.filter(f=>!f.show||f.show(draft.value)))
const issues=computed(()=>checkDraft(plan.value,draft.value))
const errors=computed<Record<string,string>>(()=>checked.value?issues.value:{})
function clear(){
  checked.value=false
  draft.value={}
}
function open(){
  if(!allowed.value)return
  clear()
  selected.value=group.value.plans[0].action
  visible.value=true
}
watch(()=>draft.value.user_id,()=>{delete draft.value.vehicle_id})
watch(()=>draft.value.station_id,()=>{delete draft.value.gun_id;delete draft.value.related_outage_plan_id})
watch(()=>draft.value.notice_type,()=>{delete draft.value.related_outage_plan_id})
watch(()=>draft.value.status,()=>{delete draft.value.failure_reason})
watch(()=>draft.value.buyer_type,()=>{delete draft.value.tax_number})
watch(draft,()=>{checked.value=false},{deep:true})
</script>
<template>
  <el-button v-if="allowed" class="preview-link" @click="open">{{group.label}}（预览）</el-button>
  <el-drawer v-if="allowed" v-model="visible" append-to-body destroy-on-close size="min(630px,100vw)"
    :title="group.label+'（表单预览）'" @close="clear">
    <el-alert type="info" show-icon :closable="false" title="接口待联调，仅在本页检查格式。请使用虚构数据，关闭后清空。"/>
    <el-form label-position="top" autocomplete="off" class="preview-form" @submit.prevent="checked=true">
      <el-form-item label="选择操作">
        <el-select v-model="selected" aria-label="预览操作" @change="clear">
          <el-option v-for="p in group.plans" :key="p.action" :value="p.action" :label="p.label"/>
        </el-select>
      </el-form-item>
      <p v-if="plan.note" class="table-note">{{plan.note}}</p>
      <div :key="plan.action" class="preview-fields">
        <el-form-item v-for="f in fields" :key="f.key" :label="f.label" :required="!f.optional"
          :error="errors[f.key]" :class="{wide:['memo','multi'].includes(f.kind)||['gun_id','new_gun_id','related_outage_plan_id'].includes(f.key)}">
          <el-select v-if="f.kind==='choice'||f.kind==='multi'" v-model="draft[f.key]" :multiple="f.kind==='multi'" clearable
            :disabled="(f.key==='vehicle_id'&&!draft.user_id)||(['gun_id','related_outage_plan_id'].includes(f.key)&&!draft.station_id)"
            :placeholder="f.key==='vehicle_id'&&!draft.user_id?'请先选用户':['gun_id','related_outage_plan_id'].includes(f.key)&&!draft.station_id?'请先选场站':'请选择'"
            no-data-text="当前没有符合条件的示例">
            <el-option v-for="o in options(f,draft)" :key="o.value" :value="o.value" :label="o.label" :disabled="o.disabled"/>
          </el-select>
          <el-input v-else-if="f.kind==='private'" v-model="draft[f.key]" type="password" autocomplete="new-password" placeholder="仅填写虚构数据" maxlength="64"/>
          <el-input v-else-if="f.kind==='datetime'||f.kind==='date'" v-model="draft[f.key]" :type="f.kind==='date'?'date':'datetime-local'" step="1"/>
          <el-input v-else v-model="draft[f.key]" :type="f.kind==='memo'?'textarea':'text'" :rows="3"
            :inputmode="['id','count'].includes(f.kind)?'numeric':f.kind==='positive'||f.kind==='money'?'decimal':'text'" :maxlength="f.kind==='memo'?4000:200"/>
        </el-form-item>
      </div>
      <el-form-item v-if="plan.batch" :error="errors.batch"><el-checkbox v-model="draft.acknowledged">已核对处理范围，仅预览批量操作</el-checkbox></el-form-item>
      <p v-if="selected==='queue.call-next'&&draft.station_id==='102'">南门充电站当前无人排队（示例）。</p>
      <el-descriptions v-if="group===groups.notices" :column="1" border title="通知跟踪示例">
        <el-descriptions-item label="修订记录">初稿 → 更新停运范围</el-descriptions-item>
        <el-descriptions-item label="站内信">待发送 1 条，已发送 1 条，已读 0 条</el-descriptions-item>
      </el-descriptions>
      <template v-if="selected==='fleet.orders'">
        <p>月结示例中已用额度 120.00 元，剩余额度 880.00 元</p>
        <el-table :data="[{order:'601',amount:'120.00'}]"><el-table-column label="示例订单" prop="order"/><el-table-column label="净实收（元）" prop="amount"/></el-table>
      </template>
      <p v-if="fields.some(f=>f.kind==='datetime')" class="table-note">时间按北京时间填写，精确到秒。</p>
    </el-form>
    <template #footer>
      <p v-if="checked" role="status" class="preview-result">{{Object.keys(errors).length?'请检查标注的字段':'仅格式符合要求，未发送请求，未写入数据库。'}}</p>
      <el-button @click="visible=false">关闭</el-button>
      <el-button type="primary" @click="checked=true">检查格式</el-button>
    </template>
  </el-drawer>
</template>
<style scoped>
.preview-form{margin-top:20px}
.preview-fields{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:4px 16px}
.preview-fields .wide{grid-column:1/-1}
.preview-fields :deep(.el-form-item__error){position:relative;line-height:1.5}
.preview-result{text-align:left;color:#375b52;margin:0 0 12px}
@media(max-width:580px){.preview-fields{grid-template-columns:minmax(0,1fr)}}
</style>
