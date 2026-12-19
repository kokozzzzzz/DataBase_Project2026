"""组装第九小组的本地交付预备区。只读读取 Git 对象，不修改数据库。"""
import argparse
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import shutil
import subprocess
from zipfile import ZipFile, ZIP_DEFLATED

ROOT=Path(__file__).resolve().parents[1]
REV="1a6299443518258bb9f73432eade3ee9531d4a3a"
BASE=ROOT/'交付预备区'
TEAM='李雪宁 - 徐伊子 - 赵雨薇 - 王紫馨'
GROUP=BASE/'02_小组提交'/TEAM
SPEECH=BASE/'01_录制工作稿'
REPORT=GROUP/'01_小组任务书与报告'
ER='docs/design/2026-12-19-chen'
SOURCE=['app','frontend','scripts','sql','tests','requirements.txt','requirements-web.txt','requirements-web.lock.txt','requirements-tools.txt','pytest.ini','三端演示启动说明.md','查看演示账号.cmd','启动演示.cmd']
def digest(f):
    return sha256(f.read_bytes()).hexdigest()

def check(path):
    return (not any(part.startswith(('.env','.git','~$')) or part in {'.vscode','.venv','node_modules','dist','.demo-local','__pycache__','个人报告'} for part in path.parts)
            and path.suffix.lower() not in {'.bak','.log','.dmp','.zip','.mp4','.mov','.avi','.mkv','.pem','.key','.pyc'}
            and not any(s in path.name for s in ['个人课设报告','三端演示账号.txt','系统演示脚本','答辩稿','四人录制稿']))

def prepare(work):
    ppt=work/'DataBase答辩.pptx'
    script=work/'四人录制稿.docx'
    if digest(ppt)!='c1d737e19e41f99f015db5267b2c9675559c52caae32e7b6b038fd785c9a2bb9':
        raise ValueError('请使用接手包内的 22 页 PPT')
    if BASE.exists():
        raise FileExistsError('预备区已有文件，不覆盖。补齐小组报告后可使用 --final。')
    SPEECH.mkdir(parents=True)
    REPORT.mkdir(parents=True)
    for f in (ppt,script):
        shutil.copy2(f,SPEECH/f.name)
    for name in TEAM.split(' - '):
        (BASE/'03_个人PDF单独提交'/name).mkdir(parents=True)
    (BASE/'04_合成视频单独上传课堂派').mkdir()
    holding=BASE/'05_核对记录与原稿'
    holding.mkdir()
    shutil.copy2(work/'DataBase答辩稿.docx',holding/'交接原稿.docx')
    shutil.copy2(ROOT/'docs/project/录制核对与系统冻结_20261219.md',holding/'录制核对与系统冻结.md')
    dest=GROUP/'02_系统源码与技术材料'
    items=SOURCE+['docs/materials','docs/project/系统联调与目录.md','docs/ppt/08_结算对账实验记录_72b22f7.md',
        'docs/ppt/09_设备运维与备件联调实测_37351ba.md','docs/verification/2026-12-18-d-closeout/sql',
        'modules/b/design/数据库对象与权限实测.md','modules/c/design/C_权限与账号授予指南_2026-12-18.md',
        'modules/d/design/D_SECURITY_STRATEGY.md','modules/d/design/D_SECURITY_BACKUP.md',
        'tools/er_reference_model_63.json']
    raw=subprocess.check_output(['git','archive','--format=zip',REV,'--',*items],cwd=ROOT)
    with ZipFile(BytesIO(raw)) as arc:
        for n in arc.namelist():
            if n.endswith('/') or n.startswith('docs/materials/07_') or n=='docs/materials/README.md':continue
            if n.startswith('docs/materials/05_') and (not n.endswith('.png') or '/问题_' in n):continue
            if n.startswith('docs/materials/06_') and not n.endswith('.md'):continue
            if n.startswith('docs/materials/01_') and n.endswith('.json') and 'verify' not in n:continue
            if n.endswith('/README.md') and n.startswith('docs/materials/'):continue
            if not check(Path(n)) or '..' in Path(n).parts:raise ValueError(n)
            f=dest/n
            f.parent.mkdir(parents=True,exist_ok=True)
            data=arc.read(n)
            if n.endswith('/系统操作说明.md'):
                data=data.decode('utf8').replace('三类用户分别进入两个工作台','三类用户分别进入三个工作台')
                data=data.replace('本机是 `3360`，不是默认 3306','以录制机实际配置为准')
                data=data.encode('utf8')
            if n.endswith('/系统联调与目录.md'):
                data=data.decode('utf8').split('## 2026-12-19 联调结果')[-1]
                data=('# 2026-12-19 联调结果（历史记录节选）\n\n'+data[data.index('| 范围'):]).encode('utf8')
            f.write_bytes(data)
    shutil.copytree(ROOT/ER,dest/ER)
    shutil.copy2(ROOT/'tools/render_chen_final.py',dest/'tools/render_chen_final.py')
    (GROUP/'03_答辩材料').mkdir()
    shutil.copy2(ppt,GROUP/'03_答辩材料'/ppt.name)
    (GROUP/'阅读说明.md').write_text(
        '# 新能源汽车充电桩运营服务平台　　第九小组\n\n'
        '李雪宁负责设施与交易，王紫馨负责运维与库存，赵雨薇负责会员与结算，徐伊子负责预约与通知。\n\n'
        '## 材料位置\n\n'
        '- 01 为小组任务书与报告。03 为答辩演示文稿。录像按课堂派通知单独提交。\n'
        '- 02 内的三端演示启动说明给出独立实例的准备和启动方法。已有库不要重复执行建库或种子脚本。使用本机配置，模拟支付和设备交互。\n'
        '- 02 的 app 为应用及持久层，frontend 为三端界面，scripts 为辅助工具，tests 为测试，sql 下含各业务 DDL、查询、视图、存储过程、触发器及授权脚本。\n'
        '- docs/design/2026-12-19-chen 为概念结构图与字段、联系索引。docs/materials 下 01–06 依次为字典、关系模式及规范化、功能与流程图、SQL 及执行结果、运行截图和操作说明。\n'
        '- modules 下为权限及恢复资料。docs/project 为历史联调记录，docs/ppt 内的两份实验记录与 SQL 实测保留各自版本、库和时间。\n\n'
        f'业务代码提交为 `{REV}`。演示库为 MySQL 8.4.13。演示库元数据与历史实测记录须分开阅读。\n',encoding='utf8')
    (BASE/'交付清单.md').write_text(
        '# 最后提交前\n\n'
        '1. 统一使用 01 下的 PPT 和两页讲稿。先按分段试读，再与系统演示合成一条视频。目标约 10 分钟，最多 15 分钟。放在 04，课堂派单独上传。\n'
        '2. 02 内的小组目录中，打开 01_小组任务书与报告，放入最终小组报告（含任务书、分工、需求分析与设计）。若任务书分册，也放在这里。已有草稿仍在原仓库，未替作者定稿。\n'
        '3. 四份个人 PDF 按人放入 03，由各人提交。05 放内部核对材料，不交给老师。\n'
        '4. 在仓库根目录运行 `python tools/prepare_submission_1219.py --final`。仅将 02 内的四人姓名目录打包，终稿 ZIP 位于 02。预览 ZIP 仅供检查。\n'
        '5. 当前暂存仅归集已有截图，原截图清单的 S10、S11、S13、S18、S21 未见同前缀 PNG。按最终报告需要补图，保留真实来源。\n',encoding='utf8')
    update_links(dest,holding)

def update_links(dest,holding):
    # 仅整理交付副本。跨历史目录的引用保留出处，避免悬空的链接。
    import re
    for root in ('modules','docs/materials/06_系统操作说明'):
        for f in (dest/root).rglob('*.md'):
            data=f.read_text(encoding='utf8')
            if f.name=='系统操作说明.md':
                data=data.replace('合并 dev 后的 `feature/c-upload` 分支','系统冻结版本 `1a62994`')
            def rel(m):
                name,link=m.groups()
                if link.startswith(('http','#')) or (f.parent/link.split('#')[0]).exists():
                    return m.group()
                if link.startswith('../0') and link.endswith('/README.md'):
                    return f'[{name}]({link[:-9]})'
                return name+'（原仓库资料）'
            f.write_text(re.sub(r'\[([^\]]+)\]\(([^)]+)\)',rel,data),encoding='utf8')
    # 保持冻结前端目录完整，含前端联调说明。
    for f in (dest/'frontend').glob('*.md'):
        for link in re.findall(r'\]\(([^)]+)\)',f.read_text(encoding='utf8')):
            if link.startswith('../') and not (f.parent/link).exists():
                raise ValueError('检查前端说明引用 '+link)
    (holding/'系统文件_SHA256.txt').write_text(''.join(
        digest(p)+'  '+p.relative_to(dest).as_posix()+'\n' for p in sorted(dest.rglob('*'))
        if p.is_file() and p.relative_to(dest).parts[0] in SOURCE),encoding='utf8')

def pack(final):
    if final:
        reports=[p for p in REPORT.iterdir() if p.is_file() and p.suffix.lower() in ('.docx','.pdf') and check(p) and p.stat().st_size]
        if not reports:raise ValueError('请先放入小组任务书与报告。')
    if digest(SPEECH/'DataBase答辩.pptx')!=digest(GROUP/'03_答辩材料/DataBase答辩.pptx'):
        raise ValueError('录制和交付的 PPT 版本不一致')
    for line in (BASE/'05_核对记录与原稿/系统文件_SHA256.txt').read_text(encoding='utf8').splitlines():
        expected,name=line.split('  ',1)
        if digest(GROUP/'02_系统源码与技术材料'/name)!=expected:raise ValueError('冻结文件变更 '+name)
    files=sorted(GROUP.rglob('*'))
    for p in files:
        if p.is_symlink() or not p.resolve().is_relative_to(GROUP.resolve()) or not check(p):raise ValueError(p.name)
    target=(GROUP.parent/(TEAM+'.zip')) if final else BASE/'05_核对记录与原稿/预览_缺小组报告勿提交.zip'
    with ZipFile(target,'x',compression=ZIP_DEFLATED) as a:
        for p in files:
            if p.is_file() or not any(p.iterdir()): a.write(p,p.relative_to(GROUP.parent).as_posix())
    with ZipFile(target) as a:
        if a.testzip() is not None:raise ValueError('压缩校验失败')
        print('归档条目',len(a.namelist()),'文件大小',target.stat().st_size)
    print(target,digest(target))

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    choice=parser.add_mutually_exclusive_group(required=True)
    choice.add_argument('--prepare',type=Path,help='录制工作稿目录，包含新版 PPT、交接原稿与四人录制稿')
    choice.add_argument('--final',action='store_true',help='小组任务书与报告已放入时生成正式包')
    args=parser.parse_args()
    if args.prepare:prepare(args.prepare)
    pack(args.final)
