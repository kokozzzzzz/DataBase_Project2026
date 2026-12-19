from unittest.mock import MagicMock, patch

import pytest

from app.run_c_alarm_escalation import run_scan


@pytest.mark.parametrize("account", [None, {"account_id":4}])
def test_alarm_supervisor(account):
    connection = MagicMock()
    cur = connection.cursor.return_value.__enter__.return_value
    cur.fetchone.return_value = account
    with patch("app.run_c_alarm_escalation.scan_alarm_escalations", return_value=3) as scan:
        if account:
            assert run_scan(connection, supervisor_id=4, response_timeout_minutes=5) == 3
            scan.assert_called_once_with(connection, supervisor_id=4, response_timeout_minutes=5)
        else:
            with pytest.raises(ValueError, match="负责人"):
                run_scan(connection, supervisor_id=4, response_timeout_minutes=5)
            scan.assert_not_called()
        sql, ids = cur.execute.call_args.args
        assert ids == (4,) and "enabled=1" in sql and "FOR SHARE" in sql
        assert "ADMIN" in sql and "MAINTENANCE" in sql and "password" not in sql
