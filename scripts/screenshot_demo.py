"""独立截图工作台。首次准备数据，后续用限权账号启动。"""
import argparse
from getpass import getpass
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import sys
import webbrowser
from urllib.request import urlopen

import pymysql
from app.database.config import DatabaseConfig
from app.database.connection import database_connection, transaction
from app.web.auth import password_hash
from scripts import d_demo
from scripts.seed_acceptance import supplement

SCHEMA = 'charging_platform_d_verify_20261219_88'
PORT = 18185
HOME = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "ChargeFlow" / SCHEMA
CONF = HOME / 'runtime.json'
CARD = HOME / '三端演示账号.txt'
DIST = d_demo.ROOT / '.demo-local' / 'dist'
ROLES = [('车主', 'owner', 'OWNER', 7200001, None),
         ('企业', 'company', 'ENTERPRISE', None, 50001),
         ('平台', 'admin', 'ADMIN', None, None)]


LEGACY_LOGINS = {
    'owner': ('demo.owner',),
    'company': ('demo.fleet', 'fleet'),
    'admin': ('demo.admin',),
}


def check_accounts(cursor):
    """新库使用简短登录名。已有库可逐个沿用旧名，不重建账号或改写密码。"""
    candidates = [login for _, name, *_ in ROLES for login in (name, *LEGACY_LOGINS[name])]
    placeholders = ','.join(['%s'] * len(candidates))
    cursor.execute(f"""SELECT username, role, owner_id, enterprise_id FROM console_account
                       WHERE enabled=1 AND username IN ({placeholders})""", candidates)
    accounts = {r['username']: (r['role'], r['owner_id'], r['enterprise_id']) for r in cursor.fetchall()}
    logins = []
    for label, name, role, owner, enterprise in ROLES:
        valid = [login for login in (name, *LEGACY_LOGINS[name])
                 if accounts.get(login) == (role, owner, enterprise)]
        if not valid:
            raise RuntimeError(f'请检查截图库中的{label}账号、角色和绑定关系')
        logins.append(f"{label} {' / '.join(valid)}")
    return '，'.join(logins)


def prepare(admin):
    if admin.host != '127.0.0.1' or admin.database != SCHEMA or CONF.exists() or CARD.exists():
        raise RuntimeError("仅允许在本机首次配置独立截图库，已有配置不会覆盖")
    HOME.mkdir(parents=True, exist_ok=True)
    d_demo.init(admin)
    supplement(admin)
    runtime = dict(user='cf_demo_'+secrets.token_hex(5), password=secrets.token_urlsafe(32),
                   port=admin.port, key=secrets.token_hex(32))
    lines = [f'充衡三端演示   http://127.0.0.1:{PORT}/', '仅用于本机演示，不上传或截图口令。', '']
    with database_connection(admin) as db, db.cursor() as c:
        c.execute("CREATE USER %s@'localhost' IDENTIFIED BY %s",(runtime['user'],runtime['password']))
        c.execute("GRANT SELECT, INSERT, UPDATE, DELETE, EXECUTE ON `"+SCHEMA.replace('_',r'\_')+
                  "`.* TO %s@'localhost'",(runtime['user'],))
        with transaction(db):
            for label,username,role,uid,eid in ROLES:
                password=secrets.token_hex(6)
                c.execute("""INSERT INTO console_account(username,password_hash,role,owner_id,enterprise_id)
                    VALUES(%s,%s,%s,%s,%s)""",(username,password_hash(password),role,uid,eid))
                lines.append(f'{label}    {username}    {password}')
    with CONF.open('x',encoding='utf8') as f:
        json.dump(runtime,f)
    with CARD.open('x',encoding='utf-8-sig') as f:
        f.write('\n'.join(lines+['','企业月账、平台概览选 2026 年 11 月。切换身份前先退出。']))


def build():
    folder=d_demo.ROOT/'frontend'
    marker=DIST/'index.html'
    sources=list((folder/'src').rglob('*'))+[folder/n for n in ('index.html','vite.config.ts','pnpm-lock.yaml','package.json')]
    sources.append(Path(__file__))
    if marker.is_file() and all(p.stat().st_mtime<=marker.stat().st_mtime for p in sources):
        return
    pnpm=shutil.which('pnpm')
    node=shutil.which('node')
    if not node or not pnpm:
        raise RuntimeError('请先安装 Node.js 22 或 24 及 pnpm，再重新启动')
    if not (folder/'node_modules/vite/bin/vite.js').exists() or not (folder/'node_modules/.modules.yaml').exists() or (
            folder/'pnpm-lock.yaml').stat().st_mtime>(folder/'node_modules/.modules.yaml').stat().st_mtime:
        subprocess.run([pnpm,'install','--frozen-lockfile'],cwd=folder,check=True)
    subprocess.run([node,'node_modules/vite/bin/vite.js','build','--outDir',str(DIST)],cwd=folder,check=True,
                   env=dict(os.environ,VITE_SCREENSHOT_MONTH='2026-11'))


def first_run():
    mysql=os.getenv('DB_MYSQL_CLIENT') or shutil.which('mysql')
    if not mysql:
        mysql=input('请粘贴 MySQL 8.4 的 mysql.exe 完整路径：').strip().strip('"')
        if not Path(mysql).is_file():
            raise RuntimeError('未找到 mysql.exe')
    os.environ['DB_MYSQL_CLIENT']=mysql
    port=int(input('本机 MySQL 端口（回车使用 3306）：') or '3306')
    user=input('本机建库管理员（回车使用 root）：').strip() or 'root'
    prepare(DatabaseConfig(host='127.0.0.1',port=port,user=user,
                           password=getpass('本机 MySQL 密码（仅本次建库使用）：'),database=SCHEMA))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--no-browser', action='store_true')
    args=parser.parse_args()
    url=f'http://127.0.0.1:{PORT}/'
    with socket.socket() as probe:
        if probe.connect_ex(('127.0.0.1', PORT))==0:
            with urlopen(url+'api/health',timeout=3) as response:
                if response.headers.get('X-Demo-Schema')!=SCHEMA or not CONF.exists():
                    raise RuntimeError('18185 端口已被其他服务占用，请先关闭旧服务')
            if not args.no_browser:
                webbrowser.open(url)
            print('演示服务已运行',url,CARD)
            return
    build()
    if not CONF.exists():
        first_run()
    local=json.loads(CONF.read_text(encoding='utf8'))
    config=DatabaseConfig(host='127.0.0.1',database=SCHEMA,port=local['port'],
                          user=local['user'],password=local['password'])
    with database_connection(config) as db,db.cursor() as c:
        print('可用登录名', check_accounts(c))
    os.environ.update(CHARGEFLOW_DEMO='1', MEMBER_DATA_KEY=local['key'])
    print(f'演示地址 {url}\n账号文件 {CARD}\n按 Ctrl+C 停止。',flush=True)
    d_demo.serve(config,PORT,open_browser=not args.no_browser,dist=DIST)


if __name__=='__main__':
    try:
        main()
    except pymysql.MySQLError as exc:
        sys.exit(f'MySQL 连接或初始化失败（{exc.args[0]}），请检查服务、端口、密码及建库权限。')
    except (OSError,RuntimeError,ValueError,subprocess.CalledProcessError) as exc:
        sys.exit(f'启动未完成，请核对环境及控制台提示。{exc}')
