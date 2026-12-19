<script setup lang="ts">
import {computed,inject,ref} from 'vue'
import {get,money,time,type Row} from '../api'
import {displayName} from '../settlementLabels'
import {memberApi} from '../capabilities'
import LiveForm from './LiveForm.vue'
import PlannedForms from './PlannedForms.vue'
const emit=defineEmits<{changed:[]}>()
const user=inject<{value:Row}>('operator')!.value
const write=['ADMIN','MEMBERSHIP'].includes(user.role)
const admin=user.role==='ADMIN'
const visible=ref(false),loading=ref(false),error=ref(''),page=ref(1),total=ref(0)
const list=ref<Row[]>([]),stat=ref<Row>(),selected=ref<Row>()
const form=ref<InstanceType<typeof LiveForm>>(),review=ref<InstanceType<typeof LiveForm>>()
const ready=computed(()=>list.value.length===0||!!list.value[0].approval_status)
const approvals:Row={DRAFT:'草稿',PENDING:'待审核',APPROVED:'已通过',REJECTED:'已驳回',LEGACY:'历史活动'}
const states:Row={DRAFT:'未启用',ACTIVE:'运行中',PAUSED:'暂停',ENDED:'已结束'}
let request=0,statRequest=0
async function load(){
 const n=++request
 error.value='';loading.value=true;selected.value=undefined;stat.value=undefined;++statRequest
 try{
  const res=await get('/d-operations/promotion-management',{page:page.value,page_size:12})
  if(n===request){list.value=res.items;total.value=Number(res.total)}
 }catch(e){if(n===request){error.value=(e as Error).message;list.value=[];total.value=0}}
 finally{if(n===request)loading.value=false}
}
async function stats(row:Row){
 const n=++statRequest
 stat.value=undefined;selected.value=row;error.value=''
 try{
  const value=await get('/d-operations/promotions/'+row.promotion_id+'/statistics')
  if(n===statRequest)stat.value=value
 }catch(e){if(n===statRequest){error.value=(e as Error).message;selected.value=undefined}}
}
function edit(row:Row){
 const {promotion_id,promotion_name,discount_type,discount_value,minimum_spend,station_ids,valid_from,valid_to,total_quantity,per_user_limit}=row
 form.value?.open('promotion.update',{promotion_id,promotion_name,discount_type,discount_value,minimum_spend,station_ids,valid_from,valid_to,total_quantity,per_user_limit})
}
function change(row:Row,target_status:string){
 review.value?.open('promotion.status',{promotion_id:row.promotion_id,target_status})
}
function changed(){page.value=1;void load();emit('changed')}
</script>
<template>
  <template v-if="memberApi()">
    <el-button @click="visible=true;page=1;load()">活动管理</el-button>
    <LiveForm ref="form" group="campaigns" :role="user.role" inline @changed="changed"/>
    <LiveForm ref="review" group="review" :role="user.role" inline @changed="changed"/>
    <el-drawer v-model="visible" title="活动管理" size="min(1100px,100vw)">
      <div class="flow-toolbar">
        <el-button v-if="write" type="primary" :disabled="!ready||loading||!!error" @click="form?.open('promotion.create')">新建活动</el-button>
        <el-button :loading="loading" @click="load">刷新</el-button>
        <small>审核通过后需单独启用，提交人不能审核本人提交的活动。</small>
      </div>
      <el-alert v-if="!ready" type="warning" :closable="false" title="本库尚未安装活动审核字段，当前仅供查询。请联系管理员完成升级。"/>
      <el-alert v-if="error" type="error" :title="error" @close="error=''"/>
      <div v-if="selected" class="flow-stats">
        <span>{{displayName('promotion',selected.promotion_name,selected)}}<b>核销统计</b></span>
        <template v-if="stat">
          <span>发券<b>{{stat.issued_count}} 张</b></span><span>已核销<b>{{stat.redeemed_count}} 张</b></span>
          <span>核销率<b>{{(Number(stat.redemption_rate)*100).toFixed(2)}}%</b></span>
          <span>累计优惠<b>¥ {{money(stat.total_discount_amount)}}</b></span>
        </template>
        <span v-else>正在读取统计…</span>
      </div>
      <el-table :data="list" v-loading="loading" empty-text="暂无活动" row-key="promotion_id">
        <el-table-column label="活动 / 编号" min-width="155"><template #default="{row}">
          {{displayName('promotion',row.promotion_name,row)}}<br>#{{row.promotion_id}}
        </template></el-table-column>
        <el-table-column label="适用范围" min-width="130"><template #default="{row}">
          <el-popover v-if="row.station_ids?.length>2" placement="bottom" trigger="click" :width="240">
            <template #reference><el-button type="primary" link>{{row.station_ids.length}} 个指定场站</el-button></template>
            <div style="max-height:180px;overflow:auto">场站编号<br>{{row.station_ids.join('、')}}</div>
          </el-popover>
          <span v-else>{{row.station_ids?.length?'场站 '+row.station_ids.join('、'):'全部场站'}}</span>
        </template></el-table-column>
        <el-table-column label="审核结果" min-width="115"><template #default="{row}">
          {{approvals[row.approval_status]||'暂不可用'}}<p v-if="row.review_reason">{{row.review_reason}}</p>
        </template></el-table-column>
        <el-table-column label="运行状态" width="96"><template #default="{row}">{{states[row.status]||'—'}}</template></el-table-column>
        <el-table-column label="有效期" min-width="160"><template #default="{row}">{{time(row.valid_from)}}<br>{{time(row.valid_to)}}</template></el-table-column>
        <el-table-column label="操作" fixed="right" min-width="150"><template #default="{row}">
          <el-button link type="primary" @click="stats(row)">统计</el-button>
          <template v-if="write&&row.status==='DRAFT'&&['DRAFT','REJECTED'].includes(row.approval_status)">
            <el-button link @click="edit(row)">编辑</el-button>
            <el-button link @click="form?.open('promotion.submit',{promotion_id:row.promotion_id})">送审</el-button>
          </template>
          <template v-if="admin&&row.approval_status==='PENDING'">
            <small v-if="String(row.submitted_by)===String(user.account_id)">需其他管理员审核</small>
            <el-button v-else link @click="review?.open('promotion.review',{promotion_id:row.promotion_id})">审核</el-button>
          </template>
          <template v-if="admin&&['APPROVED','LEGACY'].includes(row.approval_status)">
            <el-button v-if="['DRAFT','PAUSED'].includes(row.status)" link @click="change(row,'ACTIVE')">启用</el-button>
            <el-button v-if="row.status==='ACTIVE'" link @click="change(row,'PAUSED')">暂停</el-button>
            <el-button v-if="['ACTIVE','PAUSED'].includes(row.status)" type="danger" link @click="change(row,'ENDED')">结束</el-button>
          </template>
        </template></el-table-column>
      </el-table>
      <el-pagination v-model:current-page="page" :page-size="12" :total="total" :pager-count="5" layout="prev,pager,next" @current-change="load"/>
    </el-drawer>
  </template>
  <template v-else>
   <PlannedForms group="campaigns" :role="user.role"/><PlannedForms group="review" :role="user.role"/>
  </template>
</template>
