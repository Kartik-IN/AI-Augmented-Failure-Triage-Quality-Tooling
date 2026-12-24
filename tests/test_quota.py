from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

from triage.quota import DailyQuota


def test_global_and_per_ip_caps_survive_new_instance(tmp_path):
    path = tmp_path / "quota.sqlite"
    today = datetime(2026, 12, 24, 10, tzinfo=UTC)
    quota = DailyQuota(path, 3, 2)
    assert quota.consume("1.1.1.1", today)[0]
    assert quota.consume("1.1.1.1", today)[0]
    allowed, reason, retry = DailyQuota(path, 3, 2).consume("1.1.1.1", today)
    assert not allowed and "visitor" in reason and retry > 0
    assert quota.consume("2.2.2.2", today)[0]
    assert quota.consume("3.3.3.3", today)[1] == "global daily limit reached"
    assert quota.consume("1.1.1.1", today + timedelta(days=1))[0]


def test_concurrent_requests_cannot_exceed_global_cap(tmp_path):
    quota = DailyQuota(tmp_path / "quota.sqlite", 3, 3)
    with ThreadPoolExecutor(max_workers=8) as pool:
        decisions = list(pool.map(lambda i: quota.consume(str(i))[0], range(20)))
    assert sum(decisions) == 3
