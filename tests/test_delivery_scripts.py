from pathlib import Path
from app.run_sql import expand_sources


def test_demo_contains_dependencies_once():
    sql = expand_sources(Path("sql/00_prepare_demo.sql"))
    steps = [
        "CREATE TABLE console_account", "CREATE TABLE service_application",
        "INSERT INTO promotion (", "ADD approval_status ENUM", "CREATE TABLE settlement_evidence",
        "CREATE TABLE settlement_adjustment_request",
    ]
    assert all(sql.count(step) == 1 for step in steps)
    assert sorted(steps,key=sql.index) == steps
    assert "CREATE VIEW v_payment_refunds" in sql


def test_restore_keeps_install_refund_permissions():
    def grants(path):
        return [line for line in Path(path).read_text(encoding="utf8").splitlines() if line.startswith("GRANT ")]
    restore = grants("sql/B/12_restore_refund_grants.sql")
    assert len(restore) == 8
    assert restore == grants("sql/B/09_refund_procedure.sql")
