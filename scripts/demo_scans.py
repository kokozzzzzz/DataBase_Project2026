"""在独立运维库限时启用 MySQL 事件。结束后删除临时事件和两名锁定的定义者。"""
import argparse
from pathlib import Path
import re
import secrets
import time

from app.database.connection import database_connection
from app.database.config import DatabaseConfig

ROOT = Path(__file__).resolve().parents[1]


def schedule(conn, supervisor, seconds=60, rounds=2):
    schema = conn.db.decode() if isinstance(conn.db, bytes) else (conn.db or "")
    if conn.host not in ('127.0.0.1','localhost') or not re.fullmatch(
            r'charging_platform_c_verify_[0-9_]+',schema):
        raise ValueError("仅支持本机运维隔离库")
    if not 10 <= seconds <= 3600 or not 2 <= rounds <= 120 or type(supervisor)!=int:
        raise ValueError("间隔须为10至3600秒，扫描2至120轮")
    with conn.cursor() as c:
        def query(sql,args=None):
            c.execute(sql,args)
            return c.fetchall()
        if not query("SELECT 1 FROM console_account WHERE enabled=1 AND role IN ('ADMIN','MAINTENANCE') AND account_id=%s AND @@event_scheduler='ON'",(supervisor,)):
            raise ValueError("请确认负责人已启用且 MySQL 事件调度已开启")
        if not query("SELECT GET_LOCK(CONCAT(DATABASE(),'.demo_scan'),0) held")[0]['held']:
            raise RuntimeError("该库已有演示扫描")
        tag=secrets.token_hex(5)
        accounts=[]
        events=[]
        receipts=f"demo_receipts_{tag}"
        try:
            c.execute(f"CREATE TABLE {receipts} (job INT NOT NULL,hits INT NOT NULL) ENGINE=InnoDB")
            jobs=[
                ('13_security_roles','cp_c_heartbeat_scanner','CALL sp_c_scan_heartbeat_offline(NOW(6),180,@hits);'),
                ('16_alarm_scanner_role','cp_c_alarm_scanner',
                 f"""IF EXISTS (SELECT 1 FROM console_account WHERE account_id={supervisor}
                    AND enabled=1 AND role IN ('ADMIN','MAINTENANCE')) THEN
                    CALL sp_c_scan_alarm_escalations(NOW(6),15,{supervisor},@hits);
                    ELSE SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='INVALID_SUPERVISOR'; END IF;""")
            ]
            for i,(file,role,body) in enumerate(jobs):
                user=f"'demo_{tag}_{i}'@'localhost'"
                event=f'demo_scan_{tag}_{i}'
                sql=(ROOT/'sql/C'/f'{file}.sql').read_text(encoding='utf8')
                grants=re.findall(r"(?ims)^GRANT\s+[^;]*?\s+TO\s+'"+role+"'@'%';",sql)
                if len(grants)!=4 or any('charging_platform.' not in g for g in grants):
                    raise RuntimeError("请复核扫描角色授权清单")
                c.execute(f"CREATE USER {user} ACCOUNT LOCK")
                accounts.append(user)
                c.execute(f"GRANT EVENT ON `{schema}`.* TO {user}")
                c.execute(f"GRANT INSERT ON `{schema}`.{receipts} TO {user}")
                for grant in grants:
                    c.execute(grant.replace('charging_platform.',schema+'.').replace("'"+role+"'@'%'",user))
                c.execute(f"""CREATE DEFINER={user} EVENT {event}
                    ON SCHEDULE EVERY {int(seconds)} SECOND STARTS NOW()+INTERVAL 2 SECOND
                    ENDS NOW()+INTERVAL {int((rounds-1)*seconds+6)} SECOND ON COMPLETION PRESERVE
                    DO BEGIN
                    DECLARE EXIT HANDLER FOR SQLEXCEPTION BEGIN ROLLBACK; RESIGNAL; END;
                    START TRANSACTION; {body}
                    INSERT INTO {receipts} VALUES ({i},@hits); COMMIT;
                    END""")
                events.append(event)
            time.sleep((rounds-1)*seconds+7)
            records=query("""SELECT EVENT_NAME AS job,LAST_EXECUTED AS ran_at,STATUS AS state FROM information_schema.events
                WHERE event_schema=DATABASE() AND event_name IN (%s,%s)""",tuple(events))
            if len(records)!=2 or not all(r['ran_at'] for r in records):
                raise RuntimeError("事件未触发，请检查 MySQL 事件日志")
            completed=query(f"SELECT job,COUNT(*) AS runs,SUM(hits) AS hits FROM {receipts} GROUP BY job")
            if len(completed)!=2 or any(item['runs']!=rounds for item in completed):
                raise RuntimeError("扫描未完成全部轮次，请检查事件执行权限和日志")
            return completed
        finally:
            for event in events:
                c.execute(f"DROP EVENT IF EXISTS {event}")
            c.execute(f"DROP TABLE IF EXISTS {receipts}")
            for user in accounts:
                c.execute(f"DROP USER IF EXISTS {user}")
            c.execute("SELECT RELEASE_LOCK(CONCAT(DATABASE(),'.demo_scan'))")
            c.fetchone()


if __name__=='__main__':
    from dataclasses import replace
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--schema',required=True)
    parser.add_argument('--supervisor',type=int,required=True)
    parser.add_argument('--seconds',type=int,default=60)
    parser.add_argument('--rounds',type=int,default=2)
    args=parser.parse_args()
    config=replace(DatabaseConfig.from_env(),database=args.schema)
    with database_connection(config) as conn:
        print(schedule(conn,args.supervisor,args.seconds,args.rounds))
