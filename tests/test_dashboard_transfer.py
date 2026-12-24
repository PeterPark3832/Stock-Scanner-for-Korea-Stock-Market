"""봇 종목 ↔ 관리 외 종목 내부 이동이 TWR을 깎지 않는지 검증 (KIS·FDR 호출 없음)."""
import json
import os

os.environ.setdefault("DASHBOARD_TOKEN", "test-token-0123456789abcdef")

import pytest

import dashboard as dash


class TestInternalTransfer:
    def test_buy_is_outflow_at_cost(self):
        prev = {"390390": {"qty": 15, "avg": 38455, "price": 39000}}
        cur = {"390390": {"qty": 46, "avg": 39405, "price": 39900}}
        # 매입원가 증가분 = 46*39405 - 15*38455
        assert dash._internal_transfer(prev, cur) == -(46 * 39405 - 15 * 38455)

    def test_new_position_and_full_sell(self):
        assert dash._internal_transfer({}, {"A": {"qty": 10, "avg": 1000, "price": 1100}}) == -10_000
        assert dash._internal_transfer({"A": {"qty": 10, "avg": 1000, "price": 1100}}, {}) == 11_000

    def test_price_move_only_is_not_a_transfer(self):
        prev = {"A": {"qty": 10, "avg": 1000, "price": 1100}}
        cur = {"A": {"qty": 10, "avg": 1000, "price": 1500}}
        assert dash._internal_transfer(prev, cur) == 0


class TestHistoryNeutralizesTransfer:
    @pytest.fixture
    def setup(self, monkeypatch, tmp_path):
        def _run(snaps, live_total, live_other):
            p = tmp_path / "equity_snapshots.json"
            p.write_text(json.dumps(snaps), encoding="utf-8")
            monkeypatch.setattr(dash, "BASE_DIR", str(tmp_path))
            monkeypatch.setattr(dash, "CASHFLOW_FILE", str(tmp_path / "cash_flows.json"))
            monkeypatch.setattr(dash, "_benchmark_series", lambda start: {})
            monkeypatch.setattr(dash, "_portfolio_snapshot", lambda: {
                "total": live_total, "other_holdings": live_other})
            res = dash.api_rebalance_history(token=dash.DASHBOARD_TOKEN)
            return json.loads(res.body)
        return _run

    def test_selling_bot_etf_to_buy_manual_stock_keeps_twr_flat(self, setup):
        # 12/14 실제 사례: 원유 85주 매도(577,457) → 390390 15주 매수(576,825), 봇 total 급감
        snaps = [
            {"date": "2026-12-11", "total": 1_880_794, "other": {}},
            {"date": "2026-12-14", "total": 1_303_969,
             "other": {"390390": {"qty": 15, "avg": 38455, "price": 38455}}},
        ]
        d = setup(snaps, 1_303_969, [{"ticker": "390390", "qty": 15, "entry": 38455, "price": 38455}])
        assert d["twr_index"][-1] == pytest.approx(100 * (1_303_969 + 576_825) / 1_880_794, abs=0.01)
        assert d["unrecorded_flow_days"] == 0

    def test_snapshots_without_other_are_not_treated_as_transfer(self, setup):
        # 'other' 기록 이전 스냅샷과는 비교하지 않는다(가짜 이동 방지)
        snaps = [{"date": "2026-12-10", "total": 1_000_000},
                 {"date": "2026-12-11", "total": 1_010_000, "other": {"X": {"qty": 5, "avg": 100, "price": 100}}}]
        d = setup(snaps, 1_010_000, [{"ticker": "X", "qty": 5, "entry": 100, "price": 100}])
        assert d["twr_index"][-1] == pytest.approx(101.0)
