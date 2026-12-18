"""Exercise the new D membership HTTP operations against a local demo schema."""

import argparse
from contextlib import ExitStack
from hashlib import sha256
from secrets import token_urlsafe
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient

from app.database.config import DatabaseConfig
from app.database.connection import database_connection, transaction
from app.web.auth import password_hash
from app.web.main import app
from scripts.d_demo import isolated_config


def verify(schema):
    config = isolated_config(schema)
    token = uuid4().hex
    password = token_urlsafe(24)
    accounts = {role: f"d-check-{role.lower()}-{token[:9]}" for role in ("MEMBERSHIP", "VIEWER", "FINANCE")}
    with database_connection(config) as conn, transaction(conn), conn.cursor() as cursor:
        cursor.executemany("INSERT INTO console_account(username,password_hash,role) VALUES(%s,%s,%s)",
                           [(name,password_hash(password),role) for role,name in accounts.items()])
        cursor.execute("INSERT INTO `user`(phone_ciphertext,phone_hash,real_name_status) VALUES(%s,%s,'VERIFIED')",
                       (b"fictional",sha256((token+"phone").encode()).hexdigest()))
        user = str(cursor.lastrowid)
        cursor.execute("INSERT INTO vehicle(user_id,plate_ciphertext,plate_hash,model) VALUES(%s,%s,%s,%s)",
                       (user,b"fictional",sha256((token+"plate").encode()).hexdigest(),"D验收车型"))
        vehicle = str(cursor.lastrowid)
        cursor.execute("SELECT fleet_id FROM fleet_vehicle WHERE vehicle_id=7200001 AND status='ACTIVE'")
        fleet = str(cursor.fetchone()["fleet_id"])

    checks=[]
    try:
        with patch.object(DatabaseConfig,"from_env",return_value=config), ExitStack() as stack:
            clients={role:stack.enter_context(TestClient(app)) for role in accounts}
            for role, client in clients.items():
                login=client.post("/api/auth/login",json={"username":accounts[role],"password":password},
                                  headers={"X-Console-Request":"1"})
                assert login.status_code==200
                client.headers.update({"X-Console-Request":"1","X-CSRF-Token":login.json()["csrf_token"]})

            def post(role, command, status=200, key=None):
                result=clients[role].post("/api/d-operations/commands",json=command,headers={"Idempotency-Key":key or uuid4().hex})
                assert result.status_code==status,(command,result.status_code,result.text)
                checks.append(f"{role} {command['action']} {status}")
                return result.json()

            base="/api/d-operations"
            member=clients["MEMBERSHIP"]
            options=member.get(base+"/member-options").json()
            level_id=options["levels"][0]["level_id"]
            change=dict(action="membership.change",user_id=user,target_level_id=level_id,change_reason="隔离验收首次定级")
            post("VIEWER",change,403)
            post("FINANCE",change,403)
            key=uuid4().hex
            assert post("MEMBERSHIP",change,key=key)["change_type"]=="INITIAL"
            assert post("MEMBERSHIP",change,key=key)["replayed"] is True
            post("MEMBERSHIP",change,409)
            status=dict(action="vehicle.status",user_id=user,vehicle_id=vehicle,target_status="DISABLED")
            post("MEMBERSHIP",{**status,"vehicle_id":"7200001"},409)
            post("MEMBERSHIP",status)
            link=dict(action="fleet.join",user_id=user,vehicle_id=vehicle,fleet_id=fleet)
            post("MEMBERSHIP",link,409)
            post("MEMBERSHIP",{**status,"target_status":"ACTIVE"})
            post("MEMBERSHIP",link)
            detail=clients["VIEWER"].get(f"{base}/members/{user}")
            assert detail.status_code==200 and detail.json()["vehicles"][0]["fleet_id"]==fleet and len(detail.json()["history"])==1
            assert not any(item in detail.text for item in ("ciphertext","phone_hash","plate_hash","real_name\""))
            post("MEMBERSHIP",{**link,"action":"fleet.leave"})
            bill=member.get(f"{base}/fleets/{fleet}/summary",params={"period_start":"2026-11-01","period_end":"2026-12-01"})
            assert bill.status_code==200 and bill.json()["order_count"]>=2
            checks.append("MEMBERSHIP 车队月结 200，有历史订单")
            targets=member.get(base+"/target-users",params={"level_id":level_id})
            assert targets.status_code==200 and any(row["user_id"]==user for row in targets.json()["items"])
            assert "real_name" not in targets.text
            checks.append("MEMBERSHIP 定向人群 200，姓名未返回")
            assert clients["FINANCE"].get(base+"/settlement-options").status_code==200
            assert member.get(base+"/settlement-options").status_code==403
            checks.append("场站与运营商联动选项：FINANCE 200，MEMBERSHIP 403")
    finally:
        with database_connection(config) as conn, transaction(conn), conn.cursor() as cursor:
            cursor.executemany("UPDATE console_account SET enabled=0,auth_version=auth_version+1 WHERE username=%s",
                               [(name,) for name in accounts.values()])
    print(f"{schema} 会员运营实测，虚构用户 {user} / 车辆 {vehicle}")
    for check in checks:
        print("PASS",check)


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--schema",required=True)
    verify(parser.parse_args().schema)
