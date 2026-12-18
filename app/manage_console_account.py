"""本机管理员创建/重置运营账号，不提供匿名注册API。密码交互输入。"""
import argparse
from getpass import getpass
from app.database.connection import database_connection,transaction
from app.web.auth import PASSWORD_RANGE, ROLE_READS, password_hash

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('username')
    p.add_argument('--role',choices=sorted(ROLE_READS),required=True)
    a=p.parse_args()
    import re
    if not re.fullmatch(r'[A-Za-z0-9_.-]{1,64}',a.username):p.error('账号格式无效')
    password=getpass(f'新密码（{PASSWORD_RANGE}）：')
    if password!=getpass('再次输入：'):raise ValueError('两次密码不一致')
    encoded=password_hash(password)
    with database_connection() as c:
      with transaction(c):
       with c.cursor() as x:
        x.execute("""INSERT INTO console_account(username,password_hash,role) VALUES(%s,%s,%s)
          ON DUPLICATE KEY UPDATE password_hash=%s,role=%s,auth_version=auth_version+1,
          enabled=TRUE,failed_count=0,failed_since=NULL,locked_until=NULL""",(a.username,encoded,a.role,encoded,a.role))
        x.execute("INSERT INTO console_security_event(account_id,source_ip,outcome) SELECT account_id,'local-cli','ACCOUNT_CHANGED' FROM console_account WHERE username=%s",(a.username,))
    print('账号已保存；旧会话在密码/角色更新后失效。')
if __name__=='__main__':main()
