"""从 dev 快照生成独立的 Chen 图及对照表，只写入新目录。Python 3.12 标准库。"""
from pathlib import Path
from collections import Counter
from html import escape
import heapq
import json
import sys
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'docs/design/2026-12-19-chen'
OUT.mkdir(parents=True, exist_ok=True)
tables = json.loads((ROOT/'tools/er_reference_model_63.json').read_text(encoding='utf8'))['tables']
snap = json.loads(next((ROOT/'docs/materials/01_数据字典').glob('schema_snapshot*verify*.json')).read_text(encoding='utf8'))
names = {t['table']:i for i,t in enumerate(tables)}
# 每行对应给定子表的外码顺序。联系名称以业务角色区分同表多次引用。
verbs = {
0:'装配 占位',1:'部署',2:'申请变更',3:'跟踪离线',4:'制定 指定枪',5:'记录桩态 记录枪态',
7:'设置',8:'运营',9:'划分',10:'执行费率',11:'使用 下单 充电',12:'计量',13:'分段 采用费率',
14:'支付',15:'退款',16:'来源采样',17:'升级通知',20:'派工',21:'锁定 发放 领取',22:'核销 用券',
23:'提出 处理 涉及订单 涉及车队',25:'组建',26:'申请入队 申请车辆 车主申请 经办',
27:'企业额度 车队额度 车辆额度',28:'按月核对 确认月账',29:'编入 入队',31:'定级 等级变更',
32:'审核活动 提交活动',33:'限定范围 适用场站',34:'当前等级',35:'拥有',36:'红冲 开具',
37:'确认差异',38:'调整明细 订单差异 登记差异',39:'申请调整 目标账期 提交调整 审核调整',
40:'逐笔比对 差异来源 记录比对',41:'计入 追溯原项 关联支付 关联退款 汇总',42:'登记凭证 签署',
43:'结算归属 按站结算',44:'核验枪位 排队到场 预约到场 核验车位 受理 核验车主 核验车辆',
45:'预约开单 预约用枪 改约 预约场站 发起预约 预约车辆',46:'核验占位 占用枪位 占用 停放人 停放',
47:'排队开单 排队用枪 排队场站 取号 排队车辆',48:'排队变更',49:'预约变更',
50:'备件存量 仓储',51:'出入库 冲正 记账 工单领退',54:'用料 选用 供料',
55:'指定接收 排队对象 预约对象 通知车主 涉及车辆',56:'修订',57:'投递',58:'关联停运 发布',
59:'企业绑定 车主绑定',60:'安全审计',61:'建立会话',62:'发起办理 审理申请 关联场站 关联桩 关联订单 对公结算 关联费率'}
extra = [
 (18,1,'桩采样','1','0..N','pile_id'),(18,0,'枪采样','0..1','0..N','gun_id'),
 (16,1,'桩告警','1','0..N','pile_id'),(16,0,'枪告警','0..1','0..N','gun_id'),
 (11,45,'预约资格','0..1','0..1','channel=RESERVATION / admission_id'),
 (11,47,'排队资格','0..1','0..1','channel=QUEUE / admission_id')]
edges=[]
for i,t in enumerate(tables):
    cols={c['COLUMN_NAME']:c for c in snap['columns'] if c['TABLE_NAME']==t['table']}
    assert list(cols)==t['fields']
    keys=[k for k in snap['keys'] if k['TABLE_NAME']==t['table']]
    assert [k['COLUMN_NAME'] for k in keys if k['CONSTRAINT_NAME']=='PRIMARY']==t['pk']
    assert {k['CONSTRAINT_NAME'] for k in keys if k['CONSTRAINT_TYPE']=='FOREIGN KEY'}=={f['name'] for f in t['fks']}
    for f,label in zip(t['fks'],verbs.get(i,'').split(),strict=True):
        assert [(k['COLUMN_NAME'],k['REFERENCED_TABLE_NAME'],k['REFERENCED_COLUMN_NAME']) for k in keys if k['CONSTRAINT_NAME']==f['name']]==list(zip(f['child_cols'],[f['parent_table']]*len(f['child_cols']),f['parent_cols']))
        pc='0..1' if any(cols[c]['IS_NULLABLE']=='YES' for c in f['child_cols']) else '1'
        cc='0..1' if any(set(k.split(', '))<=set(f['child_cols']) for k in t['unique']+[', '.join(t['pk'])]) else '0..N'
        assert (pc,cc)==(f['child_to_parent'],f['parent_to_child']),(t,f)
        edges.append((i,names[f['parent_table']],label,pc,cc,f["name"],','.join(f['child_cols'])))
assert len(edges)==129
edges.extend((a,b,l,p,c,'业务引用',ref) for a,b,l,p,c,ref in extra)

titles=['全局实体联系','场站设施与费率','充电订单与计费','设备监控与故障工单','用户与会员运营','结算与对账','预约排队与到场核验','备件库存与领用','公告与通知']
# 数字索引仅用于版面定位。业务语义均取自模型和快照。
layouts=[
[[53,50,52,3,2,9,13,12],[51,54,20,1,10,6,14,15],[17,16,18,5,0,8,43,41,36],
 [56,58,4,7,44,11,62,38,37],[57,55,47,45,46,21,33,40,39],
 [48,49,35,34,22,32,59,42,61],[27,29,26,31,30,23,28,60],[None,24,25]],
[[2,1,3,6],[5,0,7,8],[None,4,9,10]],
[[34,35,0,45],[12,11,47,9],[15,14,13]],
[[1,18,0],[17,16,20]],
[[30,31,24,27],[21,34,35,29],[22,26,25,28],[11,23,59,32],[None,None,8,33]],
[[15,14,11,37],[6,41,38,39],[8,43,40,59],[36,42]],
[[49,45,34,46],[11,0,44,7],[48,47,35,8]],
[[50,52,54],[53,51,20]],
[[4,8,56,47],[None,58,55,45],[None,57,34,35]]]
notes=[
 '合并共享实体。分区副本不另设实体。交叉线处留白表示跨越，虚线表示业务引用。',
 '每把枪绑定一个同站车位，每个车位至多绑定一把枪。设备状态记录只指向桩或枪之一。',
 '订单可分次支付。按渠道选择预约、排队资格或直接开单。虚线为条件引用，实线为外码。',
 '桩编号必填，枪编号可空。虚线为设备编号引用。遥测分区表是查询副本，未另设实体。',
 '车队与车辆通过入队记录保存历史。活动与场站经适用范围关联。锁券与核销分别追踪。',
 '红冲保留原票，调整明细保留原项。申请与审核区分角色。每笔差异同时至多有一笔待审申请。',
 '预约与排队分别记录已使用的订单。核验来源二选一，车位占用关联核验。改约保留原预约。',
 '仓库与备件通过库存关联。工单备件记录计划和实耗，库存流水保留冲正来源。',
 '公告通过接收对象追踪投递，修订版本另存。预约和排队为可选来源，投递记录不代表外部送达。']
# 第二、三项为局部图的代表属性，复合主码各分量分别下划线。
attrs='''枪号 接口类型
型号 额定功率
原型号 申请原因
创建时间 关闭时间
起始时间 结束时间
原状态 新状态
运营商名称
车位编码
场站名称 地址
开始分钟 结束分钟
生效时间 截止时间
开单渠道 开始时间
累计电量
充电电量 电价
支付渠道 金额
退款金额 原因
告警级别 发生时间
升级时间 新级别
采集时间 故障码
分区副本
工单类型 维修结果
券码 发放时间
核销金额 核销时间
请求类型 处理状态
企业名称 联系人
车队名称 状态
申请时间 状态
额度范围 额度上限
账期月份 订单数
加入时间 离开时间
等级名称 排序号
变更类型 生效时间
活动名称 优惠类型
创建时间
姓名 实名状态
车型 电池容量
发票类型 开票金额
确认方 确认结果
差异类型 差异值
调整金额 生效时间
比对指标 系统值
明细类型 发生时间
签署方 版本
账期开始 账期结束
核验时间 核验方式
开始时间 结束时间
占用时间 释放时间
排队号 排队日期
原状态 新状态
原状态 新状态
库存量 锁定量
流水类型 变动量
备件名称 规格
仓库名称 位置
计划量 领用量
接收原因 创建时间
修订序号 标题
投递渠道 状态
公告类型 标题
登录名 角色
事件时间 结果
创建时间 最近访问
申请类型 申请时间'''.splitlines()
assert len(attrs)==63

D=((1,0),(-1,0),(0,1),(0,-1))
S=25
def box(x,y,w,h):
    for i in range(x-w,x+w+1):
        for j in range(y-h,y+h+1):
            yield i,j

def offset(v,d,n=1):
    return v[0]+d[0]*n,v[1]+d[1]*n

class Board:
    """菱形、属性和端点预留独立区域。允许垂直跨线，禁止沿已有线段重叠。"""
    def __init__(self,k):
        self.k=k
        self.loc={a:(22+x*40,19+y*29) for y,row in enumerate(layouts[k]) for x,a in enumerate(row) if a is not None}
        self.w=max(x for x,y in self.loc.values())+22
        self.h=max(y for x,y in self.loc.values())+16
        self.used={}
        self.paths=[]
        for n,(x,y) in self.loc.items():
            self.used.update(dict.fromkeys(box(x,y,7,3),-1))
            self.used.update(dict.fromkeys(box(x,y-6,11 if k or len(tables[n]['pk'])>1 else 7,2),-1))
        self.reserved=set()
        if not k:
            for n in self.loc:
                if sum(e[:2].count(n) for e in edges)>=8:
                    for ch,_ in self.ports(n):
                        self.reserved.update(ch[1:])
        if k==0:
            assert set(self.loc)==set(range(63))-{19}
        def weight(i):
            a,b=edges[i][:2]
            x,y=self.loc[a]
            u,v=self.loc[b]
            return abs(x-u)+abs(y-v)
        idx=[i for i,(a,b,*_) in enumerate(edges) if a in self.loc and b in self.loc]
        if k:
            # 允许跨模块实体作为上下文，包含本图涉及的全部外码。
            idx=[i for i in idx if tables[edges[i][0]]['section'].startswith(chr(9311+k)) or
                 tables[edges[i][1]]['section'].startswith(chr(9311+k)) or
                 (k==3 and edges[i][0]==0) or (k==5 and edges[i][0] in (14,15)) or
                 (k==6 and edges[i][0] in (0,35)) or (k==8 and edges[i][0]==35)]
        for i in sorted(idx,key=weight):
            self.route(i)
        self.count=len(idx)
        self.physical=sum(i<129 for i in idx)
        print(k,len(self.loc),self.physical,self.count-self.physical,flush=True)

    def ports(self,n):
        x,y=self.loc[n]
        for j,d in enumerate(D[:3]):
            for r in ([0,1,-1,2,-2] if j<2 else [0,-2,2,-4,4,-6,6]):
                v=(x+7*d[0],y+r) if j<2 else (x+r,y+3)
                chain=[offset(v,d,t) for t in range(5)]
                if all(p not in self.used for p in chain[1:]):
                    yield chain,j

    def route(self,i):
        a,b=edges[i][:2]
        used=self.used
        def search(starts,ends,need):
            if not starts or not ends:return
            targets={p[-1]:(p,j) for p,j in ends}
            blocked=self.reserved-{p[-1] for p,j in ends}
            q=[]
            dist={}
            prev={}
            gx,gy=self.loc[b]
            def push(pos,j,mark,g,old):
                x,y=pos
                key=(pos,j,mark)
                if dist.get(key,10**8)<=g:return
                dist[key]=g
                prev[key]=old
                h=max(0,abs(x-gx)-11)+max(0,abs(y-gy)-7)
                heapq.heappush(q,(g+1.2*h,g,key))
            for chain,j in starts:
                push(chain[-1],j,0,0,chain)
            free={}
            while q:
                _,g,key=heapq.heappop(q)
                if dist[key]!=g:continue
                pos,j,mark=key
                if pos in targets and (mark or not need):
                    suffix,enddir=targets[pos]
                    if j!=enddir:
                        final_key=key
                        path=list(suffix)
                        diamond=None
                        while isinstance(prev[key],tuple):
                            old=prev[key]
                            if key[2] and not old[2]:
                                diamond=offset(old[0],D[key[1]],5)
                                path.extend(offset(old[0],D[key[1]],r) for r in range(9,0,-1))
                            path.append(old[0])
                            key=old
                        path.extend(prev[key][-2::-1])
                        path.reverse()
                        key=final_key
                        if len(set(path[1:-1]))!=len(path)-2:continue
                        for m in sorted(range(8,len(path)-8),key=lambda m:abs(len(path)/2-m)):
                            u,v=path[m]
                            if diamond and (u,v)!=diamond:continue
                            seg=path[m-5:m+6]
                            if not (len({p[0] for p in seg})==1 or len({p[1] for p in seg})==1):continue
                            zone=set(box(u,v,4,2))
                            if zone.isdisjoint(used) and zone.isdisjoint(self.reserved) and zone.isdisjoint(path[:m-5]+path[m+6:]):
                                return path,m
                for r,d in enumerate(D):
                    if r==j^1 or (pos in used and r!=j):continue
                    nxt=offset(pos,d)
                    if not (0<nxt[0]<self.w and 0<nxt[1]<self.h):continue
                    if nxt in blocked:continue
                    occ=used.get(nxt)
                    if occ is not None and occ!=1-r//2:continue
                    cost=g+1+(r!=j)*4+(occ is not None)*8
                    push(nxt,r,mark,cost,key)
                    if need and not mark and occ is None:
                        cen=offset(pos,d,5)
                        if not (5<cen[0]<self.w-5 and 5<cen[1]<self.h-5):continue
                        if cen not in free:free[cen]=all(p not in used and p not in self.reserved for p in box(*cen,4,2))
                        if free[cen] and all(offset(pos,d,t) not in used for t in range(1,11)):
                            if all(offset(pos,d,t) not in blocked for t in range(1,11)):
                                push(offset(pos,d,10),r,1,cost+9,key)
                if not need and g>2*(self.w+self.h):break
        starts=list(self.ports(a))
        ends=list(self.ports(b))
        result=None
        for need in (False,True):
            if a==b:
                for j in (0,1,2):
                    ss=[p for p in starts if p[1]==j]
                    result=search(ss[:1],ss[1:]+[p for p in ends if p[1]!=j],need)
                    if result:break
            else:
                result=search(starts,ends,need)
            if result:break
        if not result:raise ValueError((self.k,i,edges[i],len(starts),len(ends)))
        path,m=result
        assert all(abs(x-u)+abs(y-v)==1 for (x,y),(u,v) in zip(path,path[1:]))
        for n,p in [(a,path[0]),(b,path[-1])]:
            x,y=self.loc[n]
            assert max(abs(p[0]-x)/7,abs(p[1]-y)/3)==1
        assert all(p not in used or used[p]!=-1 for p in path[1:-1])
        for h,p in enumerate(path):
            if p in used or h<5 or h>=len(path)-5: used[p]=-1
            elif path[h-1][0]==path[h+1][0]:used[p]=1
            elif path[h-1][1]==path[h+1][1]:used[p]=0
            else:used[p]=-1
        used.update(dict.fromkeys(box(*path[m],4,2),-1))
        self.paths.append((i,path,m))


def draw(board):
    k=board.k
    W,H=board.w*S,(board.h+5)*S
    title=titles[k]
    parts=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="Microsoft YaHei, Noto Sans CJK SC, sans-serif" fill="black" stroke="black" stroke-width="2">',
           f'<title>{title}</title>',f'<rect width="{W}" height="{H}" fill="white" stroke="none"/>']
    def text(x,y,s,size=22,anchor='middle',bold=False,under=False):
        parts.append(f'<text x="{x}" y="{y+size*.35:.1f}" text-anchor="{anchor}" font-size="{size}" stroke="none" font-weight="{700 if bold else 400}" text-decoration="{"underline" if under else "none"}">{escape(s)}</text>')
    def line(x1,y1,x2,y2):
        parts.append(f'<path d="M{x1},{y1} L{x2},{y2}" fill="none"/>')
    text(72,66,('全局 E-R 图' if not k else f'局部 E-R 图  {k:02d}')+'    '+title,46,'start',True)
    text(W-72,66,f'{len(board.loc)} 个实体    {board.physical} 组外码    {board.count-board.physical} 条业务引用',30,'end')
    line(72,117,W-72,117)
    text(72,165,'矩形为实体，菱形为联系，椭圆为属性，下划线标识主码。实体旁标明参与基数，N 表示多。',26,'start')
    text(72,211,notes[k],26,'start')
    parts.append('<g transform="translate(0,75)">')
    # 先绘连线，交点通过白色间隙区分。两端记号都靠近相应实体。
    for i,path,m in board.paths:
        p=[path[0]]+[v for j,v in enumerate(path[1:-1],1) if path[j-1][0]!=path[j+1][0] and path[j-1][1]!=path[j+1][1]]+[path[-1]]
        points=' '.join(f'{x*S},{y*S}' for x,y in p)
        dash='stroke-dasharray="10 6"' if i>=129 else ''
        parts.append(f'<polyline data-edge="{i}" points="{points}" fill="none" stroke="white" stroke-width="11"/>')
        parts.append(f'<polyline data-edge="{i}" points="{points}" fill="none" {dash}/>')
    for i,path,m in board.paths:
        a,b,label,pc,cc,key,ref=edges[i]
        x,y=[v*S for v in path[m]]
        dash='stroke-dasharray="8 4"' if i>=129 else ''
        parts.append(f'<g data-edge="{i}" data-pair="{a} {b}"><title>{escape(tables[b]["cn"]+" — "+label+" — "+tables[a]["cn"]+" / "+key+" / "+ref)}</title>')
        parts.append(f'<polygon points="{x-98},{y} {x},{y-47} {x+98},{y} {x},{y+47}" fill="white" {dash}/>')
        text(x,y,label,21 if len(label)==4 else 23,bold=True)
        for pt,c in [(path[2],cc),(path[-3],pc)]:
            u,v=[n*S for n in pt]
            width=19 if c=='1' else 42
            parts.append(f'<rect x="{u-width/2}" y="{v-10}" width="{width}" height="20" fill="white" stroke="none"/>')
            text(u,v,c,17,bold=True)
        parts.append('</g>')
    for n,(cx,cy) in board.loc.items():
        t=tables[n]
        x,y=cx*S,cy*S
        fields=t['pk']+([] if not k else attrs[n].split())
        assert len(fields)<=3
        for j,s in enumerate(fields):
            rx=87 if len(fields)==3 else 130 if len(fields)==2 else 168
            u=x+(j-(len(fields)-1)/2)*(2*rx+10)
            v=y-6*S
            line(x+(u-x)*.48,y-3*S,u,v)
            parts.append(f'<ellipse cx="{u}" cy="{v}" rx="{rx}" ry="39" fill="white"/>')
            text(u,v,s,min(22,(2*rx-24)/max(1,len(s)*.59)) if s.isascii() else 21,under=s in t['pk'])
        parts.append(f'<g data-entity="{n}"><title>{escape(t["purpose"])}</title><rect x="{x-7*S}" y="{y-3*S}" width="{14*S}" height="{6*S}" fill="white" stroke-width="3"/>')
        text(x,y-19,t['cn'],29,bold=True)
        text(x,y+24,t['table'],min(20,522/len(t['table'])))
        parts.append('</g>')
    parts.append('</g>')
    line(72,H-106,W-72,H-106)
    text(72,H-60,'充衡新能源汽车充电桩运营服务平台     第九小组     概念结构设计',24,'start')
    text(W-72,H-60,'实线为外码联系    虚线为业务引用    属性详见字段索引',23,'end')
    parts.append('</svg>')
    svg='\n'.join(parts)+'\n'
    ET.fromstring(svg)
    (OUT/f'{k:02d}_{title}.svg').write_text(svg,encoding='utf8',newline='\n')

def index(boards):
    table_lines=['# 实体、主码与字段索引','','图中保留主码和代表属性。下表按演示库快照列出所有字段，字段类型与约束见统一物理数据字典。分区副本单列，其他关联表作为具有独立标识或组合主码的关联实体。','','|业务域|实体及关系名|主码|属性（含主码）|','|---|---|---|---|']
    for t in tables:
        table_lines.append(f"|{t['section']}|{t['cn']} `{t['table']}`|{', '.join(t['pk'])}|{', '.join(t['fields'])}|")
    relation=['# 联系、参与基数与实现依据','','每行从父实体读到子实体。父端基数表示一条子记录可引用的父记录数，子端基数表示一条父记录可对应的子记录数。可选性依据空值约束，唯一性依据候选码。业务规则可进一步收紧取值范围。','','|父实体|父端|联系|子端|子实体|子表属性或条件|约束名称或类型|','|---|---|---|---|---|---|---|']
    for a,b,label,pc,cc,key,ref in edges:
        relation.append(f"|{tables[b]['cn']}|{pc}|{label}|{cc}|{tables[a]['cn']}|`{ref}`|`{key}`|")
    for name,rows in [('字段索引',table_lines),('联系核对表',relation)]:
        (OUT/(name+'.md')).write_text('\n'.join(rows)+'\n',encoding='utf8',newline='\n')
    assert len(boards[0].paths)==len(edges)
    for k,board in enumerate(boards):
        draw(board)
        if k:
            own={i for i,t in enumerate(tables) if t['section'].startswith(chr(9311+k)) and i!=19}
            assert own<=set(board.loc)
            assert {i for i,(a,b,*_) in enumerate(edges) if a in own}<=set(i for i,_,_ in board.paths)
if __name__=='__main__':
    index([Board(k) for k in range(9)])
