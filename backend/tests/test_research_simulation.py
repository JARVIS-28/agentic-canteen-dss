from research_simulation import ItemDef, croston_forecast, simulate, update_croston


def test_croston_prediction_uses_state_before_current_demand_update():
    state = {}
    prediction_before = croston_forecast(state)

    update_croston(state, demand=12)

    prediction_after = croston_forecast(state)
    assert prediction_before == 0.0
    assert prediction_after == 12.0


def test_synthetic_policy_simulation_is_seed_reproducible():
    items = [
        ItemDef("Tea", "Hot Beverage", True, 12, 12),
        ItemDef("Rice Pack", "Main Meal", False, 8, 8),
    ]

    first = simulate(seed=19, n_days=40, items=items)
    second = simulate(seed=19, n_days=40, items=items)

    assert first == second
