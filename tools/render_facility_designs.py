"""B设施设计图的确定性SVG/PNG渲染；DOT源另存，不依赖本机Graphviz插件。"""
from pathlib import Path
import json,html,math
from PIL import Image,ImageDraw,ImageFont
ROOT=Path(__file__).resolve().parents[1]
FONT='C:/Windows/Fonts/msyh.ttc'
OUT=ROOT/'modules/b/design/diagrams'
def render(name,title,width,height,nodes,edges):
    im=Image.new('RGB',(width,height),'white');draw=ImageDraw.Draw(im)
    svg=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">', '<rect width="100%" height="100%" fill="white"/>']
    def text(x,y,value,size=20,center=True):
        font=ImageFont.truetype(FONT,size)
        lines=str(value).split(chr(10))
        for i,line in enumerate(lines):
            anchor='mt' if center else 'lt';draw.text((x,y+i*(size+7)),line,font=font,fill='#163c32',anchor=anchor)
            svg.append(f'<text x="{x}" y="{y+i*(size+7)+size}" text-anchor="'+('middle' if center else 'start')+f'" font-family="Microsoft YaHei,sans-serif" font-size="{size}" fill="#163c32">{html.escape(line)}</text>')
    text(width/2,20,title,26)
    if 'use_cases' in name:
        draw.rectangle((270,70,1420,780),outline='#a6bdb4',width=2)
        svg.append('<rect x="270" y="70" width="1150" height="710" fill="none" stroke="#a6bdb4"/>')
        text(285,75,'充衡运营工作台 / '+('B②' if name.startswith('10_') else 'B①'),14,False)
    for edge in edges:
        a,b,dashed=edge[:3]
        x,y,w,h,_,_=nodes[a];xx,yy,ww,hh,_,_=nodes[b]
        start=(x+w/2,y+h/2);end=(xx+ww/2,yy+hh/2)
        dx=end[0]-start[0];dy=end[1]-start[1]
        def clip(cx,cy,bw,bh,vx,vy):
            t=min(bw/2/abs(vx) if vx else 1e9,bh/2/abs(vy) if vy else 1e9)
            return cx+vx*t,cy+vy*t
        start=clip(*start,w,h,dx,dy);end=clip(*end,ww,hh,-dx,-dy)
        if nodes[a][5]=='actor':start=(x+w/2,y+34)
        if dashed:
            distance=math.hypot(end[0]-start[0],end[1]-start[1])
            for step in range(0,int(distance),14):
                first=step/distance;last=min(step+8,distance)/distance
                draw.line([(start[0]+(end[0]-start[0])*first,start[1]+(end[1]-start[1])*first),(start[0]+(end[0]-start[0])*last,start[1]+(end[1]-start[1])*last)],fill='#6a8e82',width=2)
        else:draw.line([start,end],fill='#6a8e82',width=2)
        ang=math.atan2(dy,dx);tip=end
        arrow=[tip,(tip[0]-13*math.cos(ang-.4),tip[1]-13*math.sin(ang-.4)),(tip[0]-13*math.cos(ang+.4),tip[1]-13*math.sin(ang+.4))]
        if not 'use_cases' in name:draw.polygon(arrow,fill='#6a8e82')
        dash=' stroke-dasharray="8,5"' if dashed else ''
        svg.append(f'<line x1="{start[0]}" y1="{start[1]}" x2="{end[0]}" y2="{end[1]}" stroke="#6a8e82" stroke-width="2"{dash}/>')
        if not 'use_cases' in name:svg.append('<polygon points="'+ ' '.join(f'{px},{py}' for px,py in arrow)+'" fill="#6a8e82"/>')
    for edge in edges:
        if len(edge)>3:
            a,b,_,label=edge
            ax,ay,aw,ah,_,_=nodes[a];bx,by,bw,bh,_,_=nodes[b]
            text((ax+aw/2+bx+bw/2)/2,(ay+ah/2+by+bh/2)/2-26,label,14)
    for key,(x,y,w,h,label,kind) in nodes.items():
        fill='#e9f3ef' if kind=='entity' else '#f4f7fb'
        if kind=='actor':
            cx=x+w/2
            draw.ellipse((cx-9,y+3,cx+9,y+21),outline='#416d5d',width=2)
            strokes=[(cx,y+21,cx,y+52),(cx-22,y+40,cx,y+30),(cx,y+30,cx+22,y+40),(cx,y+52,cx-20,y+68),(cx,y+52,cx+20,y+68)]
            svg.append(f'<circle cx="{cx}" cy="{y+12}" r="9" fill="none" stroke="#416d5d"/>')
            for ax,ay,bx,by in strokes:
                draw.line((ax,ay,bx,by),fill='#416d5d',width=2)
                svg.append(f'<line x1="{ax}" y1="{ay}" x2="{bx}" y2="{by}" stroke="#416d5d" stroke-width="2"/>')
            text(cx,y+h-23,label,18)
            continue
        if kind=='case':
            draw.ellipse((x,y,x+w,y+h),fill=fill,outline='#416d5d',width=2)
            svg.append(f'<ellipse cx="{x+w/2}" cy="{y+h/2}" rx="{w/2}" ry="{h/2}" fill="{fill}" stroke="#416d5d"/>')
        else:
            draw.rounded_rectangle((x,y,x+w,y+h),radius=12,fill=fill,outline='#416d5d',width=2)
            svg.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="12" fill="{fill}" stroke="#416d5d"/>')
        lines=label.split(chr(10));text(x+14 if kind=='entity' else x+w/2,y+16 if kind=='entity' else y+(h-len(lines)*27)/2,label,17 if kind=='entity' else 20,kind!='entity')
    svg.append('</svg>');(OUT/(name+'.svg')).write_text(''.join(svg),encoding='utf-8');im.save(OUT/(name+'.png'))

def main():
    nodes={'staff':(30,170,180,90,'场站运营人员','actor'),'reviewer':(1460,420,180,90,'另一运营账号','actor')}
    labels=['登记运营商/场站/车位/桩枪','修改场站资料（版本校验）','投运验收（不直接恢复在线）','健康条件满足后启用禁用枪','申请型号变更','通过或驳回型号变更']
    for i,label in enumerate(labels):nodes[str(i)]=(300+(i%2)*590,100+(i//2)*160,490,100,label,'case')
    nodes['note']=(340,640,1000,100,'全部操作前置：登录与角色校验；修改请求校验CSRF'+chr(10)+'操作约束：请求去重；业务与成功审计共同提交或回滚','note')
    edges=[('staff',str(i),False) for i in range(5)]+[('reviewer','5',False)]
    render('07_facility_maintenance_use_cases','B设施维护用例：当前实现范围',1700,810,nodes,edges)
    nodes={
     'actor':(40,240,160,100,'运营/审核账号','actor'),
     'page':(270,240,270,100,'边界：设施管理表单','boundary'),
     'api':(620,240,300,100,'控制：身份/参数/权限','control'),
     'tx':(1000,240,350,100,'控制：事务/幂等/审计','control'),
     'service':(620,440,300,100,'控制：设施业务服务','control'),
     'proc':(1000,440,350,100,'控制：数据库审批过程','control'),
     'assets':(270,650,300,130,'实体：运营商、场站、车位'+chr(10)+'桩、枪及状态历史','entity'),
     'change':(650,650,300,130,'实体：型号变更申请','entity'),
     'audit':(1420,240,350,130,'实体：请求键、对象编号'+chr(10)+'结果与操作审计','entity')}
    edges=[('actor','page',False),('page','api',False),('api','tx',False),('tx','service',False),('tx','audit',False),('service','assets',False),('service','proc',False),('proc','change',False),('proc','assets',False)]
    render('08_facility_maintenance_robustness','B设施维护鲁棒图：边界、控制、实体',1830,850,nodes,edges)
    snapshot=json.loads((ROOT/'docs/verification/2026-12-04-b-facilities/schema_snapshot.json').read_text(encoding='utf-8'))
    positions={'operator':(30,90,340),'station':(440,90,410),'charging_pile':(930,90,480),'charging_gun':(1490,90,470),'parking_space':(440,670,410),'equipment_change_request':(930,760,480),'equipment_status_log':(1490,760,470),'console_account':(30,1280,430),'console_security_event':(550,1280,500)}
    nodes={}
    for name,(x,y,w) in positions.items():
        rows=[r for r in snapshot['columns'] if r['TABLE_NAME']==name]
        label=name+chr(10)+chr(10).join(r['COLUMN_NAME']+' '+r['COLUMN_TYPE']+(' PK' if r['COLUMN_KEY']=='PRI' else '') for r in rows)
        nodes[name]=(x,y,w,55+len(rows)*24,label,'entity')
    edges=[];seen=set()
    for k in snapshot['keys']:
        a=k['REFERENCED_TABLE_NAME'];b=k['TABLE_NAME']
        if a in nodes and b in nodes and (a,b) not in seen:
            nullable=any(c['TABLE_NAME']==b and c['COLUMN_NAME']==k['COLUMN_NAME'] and c['IS_NULLABLE']=='YES' for c in snapshot['columns'])
            edges.append((a,b,False,'0..1 : N' if nullable else '1 : N'));seen.add((a,b))
    edges.append(('console_account','equipment_change_request',True,'运营账号逻辑映射'))
    render('09_facility_maintenance_entities','设施维护涉及实体：实线物理外键；虚线运营账号逻辑映射',2030,1810,nodes,edges)
    nodes={'staff':(30,170,180,90,'场站运营人员','actor'),
     'view':(330,110,490,110,'查看场站费率版本及分时价格','case'),
     'publish':(860,310,490,110,'发布新版本或明确接续旧版本','case'),
     'note':(340,630,1000,110,'前置：运营登录及角色校验；新费率从未来日期生效'+chr(10)+'规则：全天连续覆盖、版本不重叠；接续与新分段同事务提交','note')}
    render('10_tariff_publication_use_cases','B费率管理用例：当前实现范围',1700,810,nodes,[('staff','view',False),('staff','publish',False)])
    nodes={'actor':(30,200,180,90,'场站运营人员','actor'),
     'page':(280,210,280,110,'边界：费率版本表单','boundary'),
     'api':(650,210,330,110,'控制：认证与参数校验','control'),
     'tx':(1080,210,410,110,'控制：幂等、场站锁及事务','control'),
     'service':(650,440,330,110,'控制：版本发布/接续服务','control'),
     'station':(180,670,300,100,'实体：场站（串行锁）','entity'),
     'rules':(650,670,330,120,'实体：费率版本与分时段','entity'),
     'audit':(1080,670,410,120,'实体：操作审计及幂等结果','entity')}
    edges=[('actor','page',False),('page','api',False),('api','tx',False),('tx','service',False),('tx','audit',False),('service','station',False),('service','rules',False)]
    render('11_tariff_publication_robustness','B费率发布鲁棒图：已有出账金额不回写',1580,860,nodes,edges)
    nodes={}
    for name,x,y,w in [('tariff_rule',40,100,450),('tariff_band',570,100,440),('order_fee_detail',1090,100,570),('charging_order',40,700,500),('station',620,700,440)]:
        rows=[row for row in snapshot['columns'] if row['TABLE_NAME']==name]
        label=name+chr(10)+chr(10).join(row['COLUMN_NAME']+' '+row['COLUMN_TYPE']+(' PK' if row['COLUMN_KEY']=='PRI' else '') for row in rows)
        nodes[name]=(x,y,w,55+len(rows)*24,label,'entity')
    edges=[];seen=set()
    for k in snapshot['keys']:
        a=k['REFERENCED_TABLE_NAME'];b=k['TABLE_NAME']
        if a in nodes and b in nodes and (a,b) not in seen:
            edges.append((a,b,False,'1 : N'));seen.add((a,b))
    render('12_tariff_publication_entities','费率及账单分段快照：当前物理关系（局部）',1730,1360,nodes,edges)

if __name__=='__main__':main()
