import sys
from types import ModuleType
from unittest.mock import patch

from agents.risk_agent import risk_agent
from agents.risk_policy import affordable_quantity


SETTINGS = {
    "open_time": "08:00",
    "close_time": "17:00",
    "calendar": {"working_days": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]},
}


def _settings_module():
    module = ModuleType("services.settings_service")
    module.fetch_settings = lambda _admin_id: SETTINGS
    return module


def test_risk_rechecks_recalculated_quantity_against_cash_limit():
    state = {
        "base_matrix": {
            "recalculated_final_qty": 16,
            "proposed_quantity": 16,
            "base_prediction": 16,
            "trend_modifier": 1.0,
        },
        "recalculation_iterations": 1,
        "current_date": "2026-12-07",
        "current_time": "09:00",
        "horizon_days": 1,
        "is_perishable": False,
        "current_stock": 0,
        "usual_order_qty": 50,
        "cash_on_hand": 100,
        "unit_price": 10,
        "cost_price": 5,
    }

    with patch.dict(sys.modules, {"services.settings_service": _settings_module()}):
        result = risk_agent(state)

    assert result["recommended_qty"] == 16
    assert result["liquidity_ratio"] == 0.8
    assert result["risk_status"] == "Safe"
    assert result["mdp_action"] == "APPROVE"
    assert result["is_working_day"] is True


def test_affordability_cap_uses_exact_horizon_budget():
    assert affordable_quantity(100, 5, 1) == 16
    assert affordable_quantity(100, 5, 7) == 30
    assert affordable_quantity(0, 5, 30) == 0


def test_risk_calendar_uses_request_date_not_server_weekday():
    state = {
        "base_matrix": {"base_prediction": 20, "trend_modifier": 1.0},
        "current_date": "2026-12-06",
        "current_time": "09:00",
        "horizon_days": 1,
        "is_perishable": True,
        "current_stock": 0,
        "usual_order_qty": 20,
        "cash_on_hand": 500,
        "unit_price": 10,
        "cost_price": 5,
    }

    with patch.dict(sys.modules, {"services.settings_service": _settings_module()}):
        result = risk_agent(state)

    assert result["is_working_day"] is False
    assert result["recommended_qty"] == 0
