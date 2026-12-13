from __future__ import annotations

import copy
from pathlib import Path
import pytest

from mimac2026.model import FabConfig
from mimac2026.sim import FabSimulator
from mimac2026.baselines import get_dispatcher
from mimac2026.gym_api import FabEnv

CONFIG_PATH = Path(__file__).resolve().parent.parent / "fab_config.json"


@pytest.fixture
def fab_config():
    return FabConfig.from_file(CONFIG_PATH)


def test_smoke_7_day_run_completes(fab_config):
    """Test (a): 7-day smoke run completes without error."""
    sim = FabSimulator(fab_config, dispatcher="fifo", seed=42, warmup_days=2.0, run_length_days=5.0)
    metrics = sim.run()

    assert metrics.completed_lots > 0
    assert metrics.throughput_lots_per_day > 0
    assert metrics.runtime_sec < 60.0, f"Runtime too slow: {metrics.runtime_sec} s"


def test_bottleneck_utilization_uses_available_evaluation_hours(fab_config):
    sim = FabSimulator(fab_config, dispatcher="fifo", seed=42, warmup_days=3, run_length_days=7)
    metrics = sim.run()
    scanners = sim.machines["TG01_LITHO"]
    available = len(scanners) * 7 * 24 - sum(machine.total_down_time for machine in scanners)
    assert 0 < metrics.bottleneck_utilization <= 1
    assert metrics.bottleneck_utilization == pytest.approx(
        sum(machine.total_busy_time for machine in scanners) / available
    )


def test_paired_dispatchers_share_arrivals_and_machine_failures(fab_config):
    from mimac2026.events import EventEmitter

    def exogenous_trace(policy):
        events = EventEmitter()
        FabSimulator(
            fab_config, dispatcher=policy, seed=100, warmup_days=0,
            run_length_days=3, event_emitter=events,
        ).run()
        return [
            event for event in events.events
            if event["event_type"] == "lot_spawned"
            or event["payload"].get("semi_e10_state") == "UDT_unscheduled_down"
        ]

    fifo_trace = exogenous_trace("fifo")
    assert fifo_trace
    assert fifo_trace == exogenous_trace("cr")


def test_modeled_setup_is_included_once_for_each_calibrated_tool_group(fab_config):
    import math

    sim = FabSimulator(fab_config)
    for spec in fab_config.tool_groups.values():
        if spec.setup_time_h <= 0:
            continue
        mu, sigma = sim.processing_distribution[spec.id]
        processing = math.exp(mu + sigma**2 / 2)
        expected_setup = spec.setup_time_h * (1 - 1 / spec.setup_families)
        assert processing + expected_setup == pytest.approx(spec.t_proc_h)
        assert {code % spec.setup_families for code in range(sim.setup_family_span)} == set(range(spec.setup_families))


def test_all_baselines_produce_finite_metrics(fab_config):
    """Test (d): All baselines (FIFO, SPT, EDD, CR) run without deadlock and produce finite metrics."""
    results = {}
    for policy in ["fifo", "spt", "edd", "cr"]:
        sim = FabSimulator(fab_config, dispatcher=policy, seed=123, warmup_days=5.0, run_length_days=15.0)
        m = sim.run()
        assert m.completed_lots > 0, f"Policy {policy} completed 0 lots"
        assert m.mean_cycle_time_days > 0, f"Policy {policy} has invalid cycle time"
        assert m.mean_wip > 0, f"Policy {policy} has 0 WIP"
        results[policy] = (m.completed_lots, m.mean_wip, m.mean_cycle_time_days, m.mean_tardiness_days)
    assert results["fifo"] == results["spt"]


def test_config_absence_breaks_simulation():
    """Test (e) / AC6: Deleting or missing fab_config.json breaks the sim (no hardcoded numbers)."""
    with pytest.raises((FileNotFoundError, ValueError)):
        FabConfig.from_file(Path("/non/existent/path/fab_config.json"))


def test_gym_api_environment(fab_config):
    """Test Gymnasium API reset and step interface."""
    env_default = FabEnv()
    obs_def, _ = env_default.reset(seed=42)
    assert "tool_group_id" in obs_def

    env = FabEnv(config=fab_config)
    obs, info = env.reset(seed=42)
    assert "tool_group_id" in obs
    assert "queue_matrix" in obs
    assert obs["queue_matrix"].shape == (env.max_queue_len, env.lot_features)

    initial_time = env.simulator.env.now
    for _ in range(100):
        action = min(1, obs["queue_length"] - 1)
        expected = env.current_queue[action].lot_id
        obs, reward, terminated, truncated, info = env.step(action)
        assert info["selected_lot_id"] == expected
        assert isinstance(reward, float)
        assert not truncated
        if terminated:
            break
    assert env.simulator.env.now > initial_time


def test_rework_runs_every_operation_then_resumes_main_route(fab_config):
    from collections import defaultdict
    from mimac2026.events import EventEmitter

    completed_steps = defaultdict(list)

    def record_step(event):
        if event["event_type"] == "lot_step_complete":
            payload = event["payload"]
            completed_steps[payload["lot_id"]].append(payload["tool_group_id"])

    fab_config.scrap_prob_per_step = 0
    for rule in fab_config.rework_rules:
        rule.probability = 1
    sim = FabSimulator(
        fab_config, seed=42, warmup_days=0, run_length_days=7,
        event_emitter=EventEmitter(callback=record_step),
    )
    sim.run()
    product_a = next(lot for lot in sim.completed_lots if lot.product_id == "A")
    route = fab_config.products["A"].route.copy()
    for rule in reversed(fab_config.rework_rules):
        route[rule.trigger_step_index:rule.trigger_step_index] = rule.loop_ops
    assert product_a.rework_count == 2
    assert completed_steps[product_a.lot_id] == route


def test_pm_scheduled_downtime_execution(fab_config):
    """Test SEMI E10 Scheduled Downtime (SDT) when enable_pm=True."""
    from mimac2026.events import EventEmitter
    events_log = []

    class MockEmitter(EventEmitter):
        def emit(self, event_type, timestamp_sec, payload):
            if event_type == "tool_state_change":
                events_log.append(payload)

    emitter = MockEmitter(enabled=True)
    sim = FabSimulator(
        fab_config,
        dispatcher="fifo",
        seed=42,
        warmup_days=0.0,
        run_length_days=10.0,
        enable_pm=True,
        event_emitter=emitter,
    )
    sim.run()

    # Verify at least one tool executed SDT scheduled maintenance
    sdt_events = [e for e in events_log if e.get("semi_e10_state") == "SDT_scheduled_down"]
    assert len(sdt_events) > 0, "No SDT scheduled downtime events observed with enable_pm=True"
    assert any("TG01_LITHO" in e["machine_id"] or "TG03_ETCH" in e["machine_id"] for e in sdt_events)
