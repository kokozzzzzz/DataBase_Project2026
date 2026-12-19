"""Prepare and run the D course demo on a dedicated, local MySQL schema."""

import argparse
from dataclasses import replace
from datetime import datetime
from getpass import getpass
import json
import os
from pathlib import Path
import re
import runpy
import socket
import subprocess
import webbrowser
from urllib.error import URLError
from urllib.request import urlopen
from unittest.mock import patch

import pymysql

from app.database.config import DatabaseConfig
from app.database.connection import database_connection, transaction
from app.run_sql import expand_sources
from app.seed_b_integration import seed
from app.services.fleet_service import add_vehicle_to_fleet
from app.web.auth import PASSWORD_RANGE, password_hash


ROOT = Path(__file__).resolve().parents[1]
ACCOUNTS = {"d-member": "MEMBERSHIP", "d-finance": "FINANCE", "d-viewer": "VIEWER"}


def isolated_config(schema):
    if not re.fullmatch(r"charging_platform_d_verify_[0-9]{8}(?:_[0-9]{1,6})?", schema):
        raise ValueError("演示库名须为 charging_platform_d_verify_YYYYMMDD[_编号]")
    base = DatabaseConfig.from_env()
    if base.host not in {"127.0.0.1", "localhost"}:
        raise ValueError("演示使用本机 MySQL 8.4 实例")
    return replace(base, database=schema)


def init(config):
    with database_connection(replace(config, database=None)) as conn, conn.cursor() as cursor:
        cursor.execute("SELECT VERSION() AS version")
        if not cursor.fetchone()["version"].startswith("8.4."):
            raise ValueError("请检查当前连接的 MySQL 版本，演示需要 8.4")
        cursor.execute("SELECT 1 FROM information_schema.SCHEMATA WHERE SCHEMA_NAME=%s", (config.database,))
        if cursor.fetchone():
            raise ValueError("演示库已存在。继续使用 serve，或为全新演示选择另一编号。")

    command = [os.getenv("DB_MYSQL_CLIENT") or "mysql", "--no-defaults", "--protocol=TCP",
               f"-h{config.host}", f"-P{config.port}", f"-u{config.user}", "--default-character-set=utf8mb4"]
    if config.ssl_ca:
        command += ["--ssl-mode=VERIFY_CA", f"--ssl-ca={config.ssl_ca}"]
    env = dict(os.environ, MYSQL_PWD=config.password)

    def run(path, *, commit=False):
        sql = re.sub(r"\bcharging_platform\b", config.database, expand_sources(ROOT / path))
        if re.search(r"(?im)^\s*(?:DROP\s+(?:TABLE|DATABASE)|TRUNCATE\b)", sql):
            raise ValueError(f"检测到会清除普通表或库的语句：{path}")
        if commit:
            sql += "\nCOMMIT;\n"
        subprocess.run(command, input=sql, encoding="utf-8", env=env, cwd=ROOT, check=True,
                       stdout=subprocess.DEVNULL)
        print(f"PASS {path}", flush=True)

    run("sql/00_prepare_demo.sql")
    with database_connection(config) as conn, transaction(conn):
        report = seed(conn)
        if report["billed_paid_orders"] != 40:
            raise RuntimeError("B 演示订单生成不完整")
    run("sql/C/05_seed.sql", commit=True)
    run("sql/D/05_settlement_seed.sql", commit=True)


def accounts(config):
    with database_connection(config) as conn, transaction(conn), conn.cursor() as cursor:
        cursor.execute("SELECT username FROM console_account WHERE username IN (%s,%s,%s)", tuple(ACCOUNTS))
        existing = {row["username"] for row in cursor.fetchall()}
    rows = []
    for name, role in ACCOUNTS.items():
        if name in existing:
            print(f"已有 {name}，沿用其现有账号。")
            continue
        first = getpass(f"{name} 密码（{PASSWORD_RANGE}）：")
        if first != getpass("再次输入："):
            raise ValueError("两次密码不一致")
        rows.append((name, password_hash(first), role))
    if rows:
        with database_connection(config) as conn, transaction(conn), conn.cursor() as cursor:
            cursor.executemany("INSERT INTO console_account(username,password_hash,role) VALUES(%s,%s,%s)", rows)
    print("演示账号已就绪。")


def settlement_search(config, objects):
    """Read the station name accepted by the settlement page's search box."""
    with database_connection(config) as conn, conn.cursor() as cursor:
        cursor.execute(
            """SELECT station_name FROM v_settlement_statement_summary
               WHERE station_id=%s AND settlement_id IN (%s, %s)
               GROUP BY station_name HAVING COUNT(*) = 2""",
            (objects["station"], objects["source_settlement"], objects["target_settlement"]),
        )
        row = cursor.fetchone()
        if not row:
            raise RuntimeError("未在同一场站找到两张演示结算单，请核对结算汇总视图。")
        return row["station_name"]


def prepare(config):
    name = "会员充电满5减2元"
    with database_connection(config) as conn, transaction(conn), conn.cursor() as cursor:
        cursor.execute("SELECT v.vehicle_id,v.user_id FROM vehicle v JOIN `user` u ON u.user_id=v.user_id "
                       "WHERE v.vehicle_id IN (7200001,7200002) AND u.user_status='ACTIVE' "
                       "AND u.real_name_status='VERIFIED' AND v.vehicle_status='ACTIVE' ORDER BY v.vehicle_id")
        vehicles = list(cursor.fetchall())
        if len(vehicles) != 2:
            raise RuntimeError("缺少两辆 B-FORMAL 演示车辆，请用全新隔离库运行 init")
        cursor.execute("""INSERT INTO promotion(promotion_name,description,discount_type,discount_value,minimum_spend,
                          applicability_scope,total_quantity,per_user_limit,valid_from,valid_to,status)
                          VALUES(%s,'虚构演示活动','FIXED',2,5,'ALL',20,1,
                                 CURRENT_TIMESTAMP,DATE_ADD(CURRENT_TIMESTAMP,INTERVAL 3 DAY),'ACTIVE')""", (name,))
        promotion = cursor.lastrowid
        cursor.execute("SELECT valid_to FROM promotion WHERE promotion_id=%s", (promotion,))
        valid_to = cursor.fetchone()["valid_to"]
        vehicle = vehicles[0]["vehicle_id"]
        cursor.execute("SELECT fleet_id FROM fleet_vehicle WHERE vehicle_id=%s AND status='ACTIVE'", (vehicle,))
        relation = cursor.fetchone()
        if relation:
            fleet_id = relation["fleet_id"]
        else:
            cursor.execute("SELECT fleet_id FROM fleet WHERE enterprise_id=%s AND fleet_name=%s",
                           (50001, "城市配送车队"))
            existing = cursor.fetchone()
            if existing:
                fleet_id = existing["fleet_id"]
            else:
                cursor.execute("INSERT INTO fleet(enterprise_id,fleet_name) VALUES(%s,%s)",
                               (50001, "城市配送车队"))
                fleet_id = cursor.lastrowid
            add_vehicle_to_fleet(conn, vehicle_id=vehicle, fleet_id=fleet_id, joined_at=datetime(2026, 11, 1))

    fixture_verify = runpy.run_path(str(ROOT / "tests/verify_abd_order_settlement.py"))["verify"]
    with patch.object(DatabaseConfig, "from_env", return_value=replace(config, database="charging_platform")):
        chain = fixture_verify(config.database)
    return {"schema": config.database, "promotion_id": promotion, "promotion_name": name,
            "promotion_valid_to": valid_to, "members_and_vehicles": vehicles, "fleet_id": fleet_id,
            "fleet_month": "2026-11", "settlement_search": settlement_search(config, chain["objects"]),
            "order_settlement": chain}


def serve(config, port, *, open_browser=False, dist=None):
    import uvicorn

    url = f"http://127.0.0.1:{port}"
    if not ((dist or ROOT / "frontend/dist") / "index.html").is_file():
        raise RuntimeError("先在仓库根运行 pnpm --dir frontend run build")
    with socket.socket() as probe:
        probe.settimeout(1)
        if probe.connect_ex(("127.0.0.1", port)) == 0:
            try:
                with urlopen(url + "/api/health", timeout=2) as response:
                    health = json.load(response)
            except (URLError, OSError, ValueError):
                health = None
            if isinstance(health, dict) and health.get("status") == "ok" and health.get("mode") == "business-writes":
                print(f"已有工作台运行在 {url}，本次未启动新进程。请在原窗口核对演示库名后使用。")
                return
            raise RuntimeError(f"端口 {port} 已被其他服务占用，请换一个端口。")

    with database_connection(config) as conn, conn.cursor() as cursor:
        cursor.execute("SELECT COUNT(*) AS n FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE() "
                       "AND TABLE_NAME IN ('console_account','console_session','console_security_event','settlement_statement')")
        if cursor.fetchone()["n"] != 4:
            raise RuntimeError("隔离库缺少公共工作台或 D 结算对象，请检查 init 输出")
        cursor.execute("SELECT COUNT(*) AS n FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() "
                       "AND TABLE_NAME='console_security_event' AND COLUMN_NAME='request_key'")
        if not cursor.fetchone()["n"]:
            raise RuntimeError("缺少工作台审计增量，请核对 sql/web/02_operation_audit.sql。")
    print(f"个人演示库 {config.database}，请访问 {url}，按 Ctrl+C 停止。", flush=True)

    class DemoServer(uvicorn.Server):
        async def startup(self, sockets=None):
            await super().startup(sockets=sockets)
            if self.started and open_browser:
                try:
                    webbrowser.open(url)
                except (OSError, webbrowser.Error):
                    print(f"请手动打开 {url}")

    with patch.object(DatabaseConfig, "from_env", return_value=config):
        from app.web.main import app, StaticFiles
        if dist is not None:
            app.router.routes[:] = [r for r in app.routes if getattr(r, "name", None) != "console"]
            app.mount("/", StaticFiles(directory=dist, html=True), name="console")

            @app.middleware("http")
            async def demo_header(request, call_next):
                response = await call_next(request)
                if request.url.path == "/api/health":
                    response.headers["X-Demo-Schema"] = config.database
                return response
        DemoServer(uvicorn.Config(app, host="127.0.0.1", port=port)).run()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("init", "supplement", "accounts", "prepare", "serve"))
    parser.add_argument("--schema", required=True)
    parser.add_argument("--port", type=int, default=18185)
    parser.add_argument("--open-browser", action="store_true")
    args = parser.parse_args()
    config = isolated_config(args.schema)
    if args.action == "init":
        init(config)
    elif args.action == "supplement":
        from scripts.seed_acceptance import supplement
        supplement(config)
    elif args.action == "accounts":
        accounts(config)
    elif args.action == "prepare":
        print(json.dumps(prepare(config), ensure_ascii=False, indent=2, default=str))
    else:
        try:
            serve(config, args.port, open_browser=args.open_browser)
        except pymysql.MySQLError as exc:
            raise SystemExit(f"数据库连接或检查失败（{exc.args[0]}）。请确认 MySQL 8.4 已启动，"
                             f"核对本机端口 {config.port}、.env 和演示库 {config.database}。") from None
        except RuntimeError as exc:
            raise SystemExit(str(exc)) from None
