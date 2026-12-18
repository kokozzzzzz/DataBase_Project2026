"""A reservation -> B transaction -> D settlement on one order in an isolated 8.4 schema."""

import argparse
from contextlib import ExitStack
from dataclasses import replace
from datetime import datetime, timedelta
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import re
from secrets import token_urlsafe
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient

from app.database.config import DatabaseConfig
from app.database.connection import database_connection, transaction
from app.services.reservation_service import check_in_reservation, create_reservation
from app.web.auth import password_hash
from app.web.main import app
from app.web.operations import write_connection


def set_clock(connection, value):
    with connection.cursor() as cursor:
        cursor.execute("SET timestamp=UNIX_TIMESTAMP(%s)", (value,))


def prepare(connection, start, token):
    """Provide test entities; obtain admission through A's normal procedures."""
    set_clock(connection, start - timedelta(minutes=5))
    with connection.cursor() as cursor:
        def insert(sql, args):
            cursor.execute(sql, args)
            return cursor.lastrowid

        user = insert("INSERT INTO `user`(phone_ciphertext,phone_hash,real_name_status,balance,user_status) "
                      "VALUES(%s,%s,'VERIFIED',100,'ACTIVE')", (b'fictional', sha256((token+'phone').encode()).hexdigest()))
        vehicle = insert("INSERT INTO vehicle(user_id,plate_ciphertext,plate_hash,model,battery_capacity_kwh,"
                         "max_charging_power_kw,fast_charge_supported) VALUES(%s,%s,%s,'ABD测试车',60,120,1)",
                         (user,b'fictional',sha256((token+'plate').encode()).hexdigest()))
        operator = insert("INSERT INTO `operator`(name) VALUES(%s)", (token,))
        station = insert("INSERT INTO station(operator_id,name,address,longitude,latitude) VALUES(%s,%s,'虚构验收站',0,0)", (operator,token))
        space = insert("INSERT INTO parking_space(station_id,code) VALUES(%s,'ABD1')", (station,))
        pile = insert("""INSERT INTO charging_pile(station_id,serial_no,model,protocol,rated_kw,accepted_at,
                          acceptance_status,commissioned_on,warranty_until,last_heartbeat_at,status)
                         VALUES(%s,%s,'ABD-TEST','TEST',120,%s,'PASSED',%s,%s,%s,'READY')""",
                      (station,token,start-timedelta(minutes=5),start.date(),start.date()+timedelta(days=365),start))
        gun = insert("""INSERT INTO charging_gun(pile_id,station_id,parking_space_id,gun_no,gun_type,interface_type,max_kw,status)
                        VALUES(%s,%s,%s,1,'DC','TEST',60,'READY')""", (pile,station,space))
        rule = insert("INSERT INTO tariff_rule(station_id,valid_from,valid_until) VALUES(%s,%s,%s)",
                      (station,start.date(),start.date()+timedelta(days=7)))
        insert("""INSERT INTO tariff_band(rule_id,starts_minute,ends_minute,label,energy_price,service_price)
                  VALUES(%s,0,1440,'FLAT',1.0000,0.2000)""", (rule,))
        promotion = insert("""INSERT INTO promotion(promotion_name,discount_type,discount_value,applicability_scope,
                               valid_from,valid_to,status,total_quantity,per_user_limit)
                              VALUES(%s,'FIXED',2.00,'SELECTED',%s,%s,'ACTIVE',10,1)""",
                           (token,start-timedelta(days=1),start+timedelta(days=7)))
        insert("INSERT INTO promotion_station(promotion_id,station_id) VALUES(%s,%s)", (promotion,station))
    admission = create_reservation(connection, user_id=user, vehicle_id=vehicle, gun_id=gun,
                                   starts_at=start, ends_at=start+timedelta(hours=1))["reservation_id"]
    set_clock(connection, start)
    occupancy = check_in_reservation(connection, reservation_id=admission, at_time=start)["occupancy_id"]
    return dict(user=user,vehicle=vehicle,operator=operator,station=station,gun=gun,promotion=promotion,admission=admission,occupancy=occupancy)


def verify(schema):
    if not re.fullmatch(r"charging_platform_(?:d|portal)_verify_[0-9]{8}(?:_[0-9]{1,6})?", schema):
        raise ValueError("验收仅允许在指定的结算或客户联调隔离库运行")
    import os
    if not os.environ.get("MEMBER_DATA_KEY"):
        raise ValueError("请先设置隔离库的 MEMBER_DATA_KEY")
    config = replace(DatabaseConfig.from_env(), database=schema)
    if config.host not in {"localhost", "127.0.0.1"}:
        raise ValueError("验收仅允许连接本机实例")

    def query(sql, args=()):
        with database_connection(config) as conn, conn.cursor() as cursor:
            cursor.execute(sql,args)
            return cursor.fetchone()

    env = query("SELECT DATABASE() AS db,VERSION() AS version,CURRENT_TIMESTAMP AS t")
    assert env['db']==schema and env['version'].startswith('8.4.')
    start = datetime.combine(env['t'].date()-timedelta(days=3), datetime.min.time()).replace(hour=8)
    clock = {'now': start}
    token = 'ABD-'+uuid4().hex[:12]
    password = token_urlsafe(24)
    roles = ('MEMBERSHIP','STATION','FINANCE','VIEWER','ADMIN','ADMIN2')
    names = {role: f'{token}-{role.lower()}' for role in roles}
    with database_connection(config) as conn, transaction(conn):
        with conn.cursor() as cursor:
            cursor.executemany("INSERT INTO console_account(username,password_hash,role) VALUES(%s,%s,%s)",
                               [(names[role],password_hash(password),'ADMIN' if role=='ADMIN2' else role) for role in roles])
        obj = prepare(conn,start,token)

    # Freeze only test business sessions. Login uses real time and application permissions.
    def controlled_write():
        with database_connection(config) as conn, transaction(conn):
            set_clock(conn,clock['now'])
            yield conn

    checks = []
    def check(name, condition):
        assert condition, name
        checks.append(name)
        print('PASS',name)

    try:
        with patch.object(DatabaseConfig,'from_env',return_value=config), \
             patch.dict(app.dependency_overrides,{write_connection:controlled_write}), ExitStack() as stack:
            clients = {role: stack.enter_context(TestClient(app)) for role in roles}
            for role,client in clients.items():
                response = client.post('/api/auth/login',json={'username':names[role],'password':password},headers={'X-Console-Request':'1'})
                assert response.status_code==200
                client.headers.update({'X-Console-Request':'1','X-CSRF-Token':response.json()['csrf_token']})

            def post(role,body,status=200,key=None):
                segment = 'transactions' if body['action'].split('.')[0] in {'order','bill','payment','refund'} else 'd-operations'
                result = clients[role].post(f'/api/{segment}/commands',json=body,headers={'Idempotency-Key':key or uuid4().hex})
                assert result.status_code==status, (role,body['action'],result.status_code,result.text)
                return result.json()

            check('A 正式预约并核验占位',query('SELECT status FROM charging_reservation WHERE reservation_id=%s',(obj['admission'],))['status']=='CHECKED_IN')
            issued = post('MEMBERSHIP',dict(action='coupon.issue',promotion_id=str(obj['promotion']),user_ids=[str(obj['user'])]))
            assert issued['issued_count']==1
            obj['coupon'] = query('SELECT coupon_id FROM coupon WHERE promotion_id=%s AND user_id=%s',(obj['promotion'],obj['user']))['coupon_id']
            order_cmd = dict(action='order.open',channel='RESERVATION',admission_id=str(obj['admission']),
                             user_id=str(obj['user']),vehicle_id=str(obj['vehicle']),gun_id=str(obj['gun']),initial_kwh='0.000')
            post('VIEWER',order_cmd,403)
            post('STATION',{**order_cmd,'vehicle_id':'18446744073709551615'},409)
            key = uuid4().hex
            order = post('STATION',order_cmd,key=key)['object_id']
            obj['order'] = order
            check('B 开单消费同一 A 资格，并拒绝错车及越权',
                  post('STATION',order_cmd,key=key)['replayed'] and
                  query('SELECT status,consumed_order_id FROM charging_reservation WHERE reservation_id=%s',(obj['admission'],))==
                  {'status':'CONSUMED','consumed_order_id':int(order)})

            end = start+timedelta(minutes=10)
            clock['now']=end
            post('STATION',dict(action='order.readings',order_id=order,readings=[{'read_at':end.isoformat(),'cumulative_kwh':'10.000'}]))
            result=post('STATION',dict(action='order.finish',order_id=order,ends_at=end.isoformat()))
            check('B 按 10 kWh 出账 12.00 元',result['state']=='BILLED' and Decimal(result['gross_amount'])==Decimal('12.00'))
            pay=dict(action='payment.record',order_id=order,channel='ABD_TEST',trade_ref=token+'-p1',amount='4.00')
            post('FINANCE',pay,409)
            bill=post('STATION',dict(action='bill.confirm',order_id=order,coupon_id=str(obj['coupon'])))
            check('D 券由 B 锁定，优惠 2.00 元，应付 10.00 元',Decimal(bill['payable'])==10 and
                  query('SELECT status FROM coupon WHERE coupon_id=%s',(obj['coupon'],))['status']=='LOCKED')
            post('FINANCE',pay)
            assert query('SELECT status FROM coupon WHERE coupon_id=%s',(obj['coupon'],))['status']=='LOCKED'
            paid=post('FINANCE',{**pay,'trade_ref':token+'-p2','amount':'6.00'})['object_id']
            obj['payment']=paid
            check('B 分两次支付足额后，D 券仅核销一次',query('SELECT COUNT(*) AS n FROM coupon_redemption WHERE order_id=%s AND coupon_id=%s',(order,obj['coupon']))['n']==1)

            clock['now']=end+timedelta(days=1)
            refund=dict(action='refund.record',order_id=order,payment_id=paid,refund_ref=token+'-r',amount='3.00',reason='隔离验收：跨期退款凭证')
            post('STATION',refund,403)
            post('FINANCE',{**refund,'amount':'7.00'},409)
            obj['refund']=post('FINANCE',refund)['object_id']
            funds=query('SELECT gross_amount,discount_amount,payable,paid,refunded,net_received FROM v_b_order_funds WHERE order_id=%s',(order,))
            check('B 凭证核对：实付 10.00，退款 3.00，净实收 7.00',
                  list(funds.values())==list(map(Decimal,('12.00','2.00','10.00','10.00','3.00','7.00'))))

            clock['now']=env['t']
            dates=[(start.date()+timedelta(days=i)).isoformat() for i in range(3)]
            generate=dict(action='settlement.generate',operator_id=str(obj['operator']),station_id=str(obj['station']),
                          period_start=dates[0],period_end=dates[1],electricity_share_rate='0.8',service_share_rate='0.5',
                          platform_fee_rate='0.03',operator_discount_rate='0.4')
            source=post('FINANCE',generate)
            target=post('FINANCE',{**generate,'period_start':dates[1],'period_end':dates[2]})
            obj['source_settlement'],obj['target_settlement']=source['settlement_id'],target['settlement_id']
            check('D 分账 7.84 元并将同一 B 退款归到下一账期 -2.35 元',
                  Decimal(source['payable_amount'])==Decimal('7.84') and Decimal(target['payable_amount'])==Decimal('-2.35') and
                  query("SELECT order_id,refund_id FROM settlement_detail WHERE settlement_id=%s AND detail_type='REFUND_ADJUSTMENT'",(target['settlement_id'],))==
                  {'order_id':int(order),'refund_id':int(obj['refund'])})
            def evidence(statement, party, suffix, decision="AGREE"):
                return dict(action="settlement.evidence", settlement_id=statement["settlement_id"],
                            party=party, signer="虚构签署人"+party, evidence_reference=token+suffix,
                            signed_at=clock["now"].isoformat(), decision=decision)

            def detail(statement):
                response = clients["FINANCE"].get("/api/d-operations/settlements/"+str(statement["settlement_id"]))
                assert response.status_code == 200, response.text[:200]
                return response.json()

            platform = evidence(target, "PLATFORM", "-p")
            post("MEMBERSHIP", platform, 403)
            post("FINANCE", dict(platform, signed_at=(clock["now"]+timedelta(days=1)).isoformat()), 409)
            post("FINANCE", platform)
            post("FINANCE", platform, 409)
            post("FINANCE", evidence(target, "OPERATOR", "-o"))
            check("无差异单取得双方认可后允许确认", detail(target)["can_confirm"])
            def compare(statement, metric, amount, **extra):
                line = detail(statement)["details"][0]
                return dict(action="settlement.compare", settlement_id=statement["settlement_id"],
                            settlement_detail_id=line["settlement_detail_id"], metric=metric,
                            source_reference=token+metric, external_value=amount, **extra)
            for item in (compare(source,"ENERGY","10"), compare(source,"PRICE","1",segment_start=start.isoformat()),
                         compare(target,"REFUND","3")):
                assert post("FINANCE",item)["matched"]
                post("FINANCE",item,409)
            comparison = post("FINANCE",compare(source,"PAYMENT","9.50"))
            difference = comparison["difference_id"]
            check("外部电量、电价、退款一致，外部支付少 0.50 元自动登记差异",
                  difference and Decimal(comparison["system_value"]) == 10)
            obj['difference']=difference
            adjust=dict(action='difference.adjust',difference_id=difference,target_settlement_id=target['settlement_id'],
                        adjustment_amount='-0.50',effective_at=(end+timedelta(days=1)).isoformat(),description='按双方虚构凭证转下期')
            confirm=dict(action='settlement.confirm',settlement_id=source['settlement_id'])
            post('FINANCE',confirm,409)
            post('FINANCE',adjust,409)
            post('FINANCE',dict(action='difference.confirm',difference_id=difference,confirmation_result='AGREE'))
            post('FINANCE',dict(action='difference.record-operator',difference_id=difference,confirmation_result='AGREE',
                                operator_signer='虚构运营商签署人',evidence_reference=token+'-EXTERNAL'))
            first = post("ADMIN",adjust)
            review = dict(action="difference.review",request_id=first["request_id"],approve=True,review_note="核准")
            post("ADMIN",review,409)
            post("FINANCE",review,403)
            post("FINANCE",adjust,409)
            post("FINANCE",dict(confirm,settlement_id=target["settlement_id"]),409)
            post("FINANCE",dict(action="difference.review",request_id=first["request_id"],approve=False,review_note="退回"),403)
            # 管理员本人不能审核，另一管理员审核该申请。
            post("ADMIN2",dict(review,approve=False,review_note="退回"))
            proposal = post("FINANCE",adjust)
            review["request_id"] = proposal["request_id"]
            from concurrent.futures import ThreadPoolExecutor
            from threading import Barrier
            gate = Barrier(2, timeout=10)

            def concurrent_review(role):
                gate.wait()
                return clients[role].post("/api/d-operations/commands", json=review,
                                          headers={"Idempotency-Key":uuid4().hex})

            with ThreadPoolExecutor(max_workers=2) as pool:
                outcomes = list(pool.map(concurrent_review, ["ADMIN", "ADMIN2"]))
            check("两名管理员并发审批，一次成功一次拒绝",
                  sorted(response.status_code for response in outcomes) == [200,409])
            adjusted = next(response.json() for response in outcomes if response.status_code == 200)
            post("ADMIN",review,409)
            check("拒绝自审和重复审批，驳回后可重新提交", adjusted["status"] == "APPROVED")
            check('D 双方确认前拒绝调整，确认后下期净结算 -2.85 元',Decimal(adjusted['target_payable_amount'])==Decimal('-2.85'))
            post("FINANCE", adjust, 409)
            check("调整只执行一次，原凭证保留但不能确认新金额",
                  not detail(target)["can_confirm"] and len(detail(target)["evidence_history"]) == 2)
            target_confirm = dict(confirm, settlement_id=target["settlement_id"])
            post("FINANCE", target_confirm, 409)
            post("FINANCE", evidence(target, "PLATFORM", "-newp"))
            post("FINANCE", evidence(target, "OPERATOR", "-newo"))
            post("FINANCE", target_confirm)
            post("FINANCE", confirm, 409)
            post("FINANCE", evidence(source, "PLATFORM", "-platform"))
            post("FINANCE", confirm, 409)
            post("FINANCE", evidence(source, "OPERATOR", "-reject", "REJECT"))
            post("FINANCE", confirm, 409)
            post("FINANCE", evidence(source, "OPERATOR", "-agree"))
            check("最新双方结论为同意才可确认，保留曾经拒绝的记录",
                  detail(source)["can_confirm"] and len(detail(source)["evidence_history"]) == 3)
            assert post('FINANCE',confirm)['status']=='CONFIRMED'
            invoice=dict(action='invoice.issue',settlement_id=source['settlement_id'],invoice_number=token+'-i',invoice_title='虚构发票抬头',invoice_amount='2.00')
            post('VIEWER',invoice,403)
            post("FINANCE", dict(invoice, settlement_id=target["settlement_id"]), 409)
            post("FINANCE", dict(invoice, invoice_amount="7.85"), 409)
            post("FINANCE", dict(invoice, buyer_type="ENTERPRISE"), 422)
            number="TESTFISCAL00001234"
            invoice.update(buyer_type="ENTERPRISE", tax_number=number)
            normal_key=uuid4().hex
            obj["invoice"]=post("FINANCE",invoice,key=normal_key)["invoice_id"]
            assert post("FINANCE",invoice,key=normal_key)["replayed"]
            post("FINANCE", invoice, 409)
            red=post('FINANCE',dict(action='invoice.red',original_invoice_id=obj['invoice'],invoice_number=token+'-red',invoice_amount='0.50'))
            obj['red_invoice']=red['invoice_id']
            check('D 普通票 2.00 元，红冲 0.50 元，净开票 1.50 元',Decimal(red['net_invoice_amount'])==Decimal('1.50'))
            stored = query("SELECT tax_number_ciphertext AS data FROM invoice_record WHERE invoice_id=%s",
                           (obj["invoice"],))["data"]
            event = query("SELECT details FROM console_security_event WHERE request_key=%s", (normal_key,))
            response = detail(source)
            check("税号加密、详情只留尾四位，审计不含明文，红字票关联原票",
                  stored and number.encode() not in stored and number not in str(event) and number not in str(response)
                  and all(i["tax_number_masked"].endswith("1234") for i in response["invoices"])
                  and response["invoices"][0]["original_invoice_id"] == obj["invoice"])
            excess = dict(action="invoice.red", original_invoice_id=obj["invoice"], invoice_number=token+"-excess",
                          invoice_amount="1.51")
            post("FINANCE", excess, 409)
            check("超额冲销被拒绝，可开余额仍为 6.34 元",
                  Decimal(detail(source)["statement"]["invoice_available_amount"]) == Decimal("6.34"))
    finally:
        with database_connection(config) as conn, transaction(conn), conn.cursor() as cursor:
            cursor.executemany('UPDATE console_account SET enabled=0,auth_version=auth_version+1 WHERE username=%s',[(x,) for x in names.values()])
    return {'mysql':env['version'],'schema':schema,'tested_at':str(env['t']),
            'fixture_periods':dates,'objects':obj,'checks':checks,'result':'PASS'}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--schema',required=True)
    parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    result=json.dumps(verify(args.schema),ensure_ascii=False,indent=2)
    print(result)
    if args.output:
        args.output.write_text(result+'\n',encoding='utf-8')
