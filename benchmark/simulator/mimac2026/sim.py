from __future__ import annotations

import math
from typing import Any, Callable, Dict, List, Optional, Tuple
import numpy as np
import simpy

from .baselines import get_dispatcher
from .events import EventEmitter
from .metrics import ReplicationMetrics
from .model import FabConfig, Lot, Machine, ToolGroupSpec


class FabSimulator:
    """SimPy discrete-event simulation core for MIMAC-2026."""

    def __init__(
        self,
        config: FabConfig,
        dispatcher: str | Callable = "fifo",
        seed: int = 42,
        event_emitter: Optional[EventEmitter] = None,
        warmup_days: Optional[float] = None,
        run_length_days: Optional[float] = None,
        enable_pm: bool = False,
    ):
        self.config = config
        self.seed = seed
        self.dispatch_decision = None
        self.enable_pm = enable_pm
        arrivals, lot_inputs, failures = np.random.SeedSequence(seed).spawn(3)
        self.arrival_rng = np.random.default_rng(arrivals)
        self.lot_rng = np.random.default_rng(lot_inputs)
        self.setup_family_span = math.lcm(*(spec.setup_families for spec in config.tool_groups.values()))
        max_rework_visits = 2 * max((len(rule.loop_ops) for rule in config.rework_rules), default=0)
        self.max_visits = max(len(product.route) for product in config.products.values()) + max_rework_visits
        self.processing_distribution = {}
        for group, spec in config.tool_groups.items():
            mean = spec.t_proc_h
            if spec.t_proc_includes_mean_setup:
                mean -= spec.setup_time_h * (1 - 1 / spec.setup_families)
            if mean <= 0:
                raise ValueError(f"{group}: mean setup must be below nominal service time.")
            sigma = math.sqrt(math.log1p(spec.cv ** 2))
            self.processing_distribution[group] = math.log(mean) - 0.5 * sigma ** 2, sigma
        self.events = event_emitter or EventEmitter(enabled=False)

        if isinstance(dispatcher, str):
            self.dispatcher_name = dispatcher.lower()
            self.dispatch_fn = get_dispatcher(dispatcher)
        else:
            self.dispatcher_name = "custom"
            self.dispatch_fn = dispatcher

        self.warmup_h = (warmup_days if warmup_days is not None else config.warmup_days) * 24.0
        self.run_length_h = (run_length_days if run_length_days is not None else config.run_length_days) * 24.0
        self.total_sim_h = self.warmup_h + self.run_length_h

        self.env = simpy.Environment()

        # Build machine pools and queues per tool group
        self.machines: Dict[str, List[Machine]] = {}
        self.queues: Dict[str, List[Lot]] = {}
        self.tg_wake_events: Dict[str, simpy.Event] = {}

        for tg_id, spec in config.tool_groups.items():
            self.machines[tg_id] = [
                Machine(f"{tg_id}_{m+1:02d}", tg_id, spec) for m in range(spec.machines)
            ]
            self.queues[tg_id] = []
            self.tg_wake_events[tg_id] = self.env.event()

        machines = [machine for pool in self.machines.values() for machine in pool]
        for machine, sequence in zip(machines, failures.spawn(len(machines))):
            machine.failure_rng = np.random.default_rng(sequence)
        self.remaining_work = {}
        for product_id, product in config.products.items():
            suffix = [0.0]
            for group in reversed(product.route):
                spec = config.tool_groups[group]
                batch_size = 3 if spec.tool_type == "batch" else 1
                suffix.append(suffix[-1] + spec.t_proc_h / batch_size)
            self.remaining_work[product_id] = suffix[::-1]

        # Metrics collection
        self.started_lots = 0
        self.completed_lots: List[Lot] = []
        self.scrapped_lots = 0
        self.wip_samples: List[Tuple[float, int]] = []
        self.active_lots: Dict[str, Lot] = {}
        self.max_queue_lengths = dict.fromkeys(self.queues, 0)
        self.last_step_completion = 0.0
        self.longest_wip_stall_h = 0.0

    def _evaluation_overlap(self, start: float, end: float) -> float:
        return max(0.0, min(end, self.total_sim_h) - max(start, self.warmup_h))

    def _enqueue(self, group: str, lot: Lot):
        queue = self.queues[group]
        queue.append(lot)
        if self.env.now >= self.warmup_h:
            self.max_queue_lengths[group] = max(self.max_queue_lengths[group], len(queue))
        self._trigger_wake(group)

    def _calc_remaining_workload(self, product_id: str, from_step: int) -> float:
        return self.remaining_work[product_id][from_step]

    def _arrival_process(self):
        """Poisson lot arrivals (SPEC §2.6)."""
        rate = self.config.arrival_rate_lots_h
        products = list(self.config.products.values())
        mix_probs = [p.mix for p in products]

        while True:
            # Inter-arrival time
            dt = self.arrival_rng.exponential(1.0 / rate)
            yield self.env.timeout(dt)

            self.started_lots += 1
            prod = products[self.lot_rng.choice(len(products), p=mix_probs)]
            now = self.env.now

            total_workload = self._calc_remaining_workload(prod.id, 0)
            due_date = now + prod.due_date_factor * total_workload

            lot = Lot(
                lot_id=f"LOT_{prod.id}_{self.started_lots:06d}",
                product_id=prod.id,
                wafers=self.config.lot_size_wafers,
                arrival_time=now,
                due_date=due_date,
                current_step=0,
                remaining_workload_h=total_workload,
                queue_enter_time=now,
                setup_family=int(self.lot_rng.integers(self.setup_family_span)),
                process_noise=self.lot_rng.standard_normal(self.max_visits).tolist(),
                quality_draws=self.lot_rng.random((self.max_visits, 2)).tolist(),
            )
            self.active_lots[lot.lot_id] = lot

            if self.events.enabled:
                self.events.emit(
                    "lot_spawned",
                    now * 3600,
                    {"lot_id": lot.lot_id, "product": prod.id, "due_date": due_date},
                )

            # Route to first step
            first_tg = prod.route[0]
            self._enqueue(first_tg, lot)

    def _trigger_wake(self, tg_id: str):
        if not self.tg_wake_events[tg_id].triggered:
            self.tg_wake_events[tg_id].succeed()
            self.tg_wake_events[tg_id] = self.env.event()

    def _machine_loop(self, machine: Machine):
        """Lifecycle process for a single machine in a tool group."""
        tg_id = machine.group_id
        spec = machine.spec

        while True:
            if machine.is_down:
                yield machine.repaired
                continue

            q = self.queues[tg_id]
            if not q:
                machine.state = "SBY_standby"
                # Wait for arrivals
                yield self.tg_wake_events[tg_id]
                continue

            # Dispatch selection
            selected_lots = self.dispatch_fn(q, self.env.now, spec)
            if selected_lots and self.dispatch_decision and spec.tool_type == "serial":
                selected_lots = yield from self.dispatch_decision(machine, q)
                # A failure at this same simulation time can invalidate the dispatch.
                if machine.is_down:
                    continue
            if not selected_lots:
                # E.g. waiting for batch timeout
                machine.state = "SBY_standby"
                yield self.env.timeout(0.2)
                continue

            # Remove lots from queue
            for l in selected_lots:
                if l in q:
                    q.remove(l)

            # Setup check
            setup_duration = 0.0
            primary_lot = selected_lots[0]
            setup_family = primary_lot.family_for(spec)
            if setup_family != machine.current_setup_family:
                setup_duration = spec.setup_time_h
                machine.current_setup_family = setup_family

            # Sample processing time
            mu, sigma = self.processing_distribution[tg_id]
            proc_duration = max(0.01, math.exp(mu + sigma * primary_lot.process_noise[primary_lot.visit_index]))
            total_duration = setup_duration + proc_duration

            # Transition to Productive
            machine.state = "PR_productive"
            start_t = self.env.now
            if self.events.enabled:
                self.events.emit(
                    "tool_state_change",
                    start_t * 3600,
                    {
                        "machine_id": machine.machine_id,
                        "tool_group_id": tg_id,
                        "semi_e10_state": "PR_productive",
                    },
                )

            for l in selected_lots:
                if self.events.enabled:
                    self.events.emit(
                        "lot_step_start",
                        start_t * 3600,
                        {
                            "lot_id": l.lot_id,
                            "tool_group_id": tg_id,
                            "machine_id": machine.machine_id,
                            "step_index": l.current_step,
                        },
                    )

            # Execute run
            remaining = total_duration
            while remaining > 0:
                work_start = self.env.now
                machine.total_busy_time += self._evaluation_overlap(work_start, work_start + remaining)
                completed = self.env.timeout(remaining)
                result = yield completed | machine.breakdown
                if completed in result:
                    break
                machine.total_busy_time -= self._evaluation_overlap(self.env.now, work_start + remaining)
                remaining -= self.env.now - work_start
                yield machine.repaired

            finish_t = self.env.now
            self.last_step_completion = finish_t
            machine.state = "SBY_standby"
            if self.events.enabled:
                self.events.emit(
                    "tool_state_change",
                    finish_t * 3600,
                    {
                        "machine_id": machine.machine_id,
                        "tool_group_id": tg_id,
                        "semi_e10_state": "SBY_standby",
                    },
                )

            # Complete step for all lots in batch
            for l in selected_lots:
                base_workload = self._calc_remaining_workload(l.product_id, l.current_step + 1)
                l.remaining_workload_h = base_workload
                if self.events.enabled:
                    self.events.emit(
                        "lot_step_complete",
                        finish_t * 3600,
                        {
                            "lot_id": l.lot_id,
                            "tool_group_id": tg_id,
                            "machine_id": machine.machine_id,
                            "step_index": l.current_step,
                        },
                    )

                scrap_draw, rework_draw = l.quality_draws[l.visit_index]
                l.visit_index += 1
                # Check Scrap (SPEC §2.8)
                if scrap_draw < self.config.scrap_prob_per_step:
                    l.scrapped = True
                    self.scrapped_lots += 1
                    if l.lot_id in self.active_lots:
                        del self.active_lots[l.lot_id]
                    continue

                if l.pending_rework:
                    l.pending_rework.pop(0)
                elif l.rework_count < 2:
                    for rule in self.config.rework_rules:
                        if (
                            tg_id == rule.trigger_op
                            and l.current_step + 1 == rule.trigger_step_index
                            and rework_draw < rule.probability
                        ):
                            l.rework_count += 1
                            l.pending_rework = list(rule.loop_ops)
                            break

                if l.pending_rework:
                    next_group = l.pending_rework[0]
                    l.remaining_workload_h += sum(
                        self.config.tool_groups[group].t_proc_h for group in l.pending_rework
                    )
                    l.queue_enter_time = finish_t
                    self._enqueue(next_group, l)
                    continue

                # Normal step advance
                l.current_step += 1
                route = self.config.products[l.product_id].route
                if l.current_step >= len(route):
                    # Route Complete!
                    l.completed = True
                    l.completion_time = finish_t
                    if l.lot_id in self.active_lots:
                        del self.active_lots[l.lot_id]
                    # Only collect statistics after warmup
                    if finish_t >= self.warmup_h:
                        self.completed_lots.append(l)
                else:
                    next_tg = route[l.current_step]
                    l.queue_enter_time = finish_t
                    self._enqueue(next_tg, l)

    def _downtime_process(self, machine: Machine):
        """Exponential MTBF / MTTR equipment failures (SPEC §2.7)."""
        spec = machine.spec
        if spec.mtbf_h <= 0:
            return

        while True:
            up_time = machine.failure_rng.exponential(spec.mtbf_h)
            yield self.env.timeout(up_time)

            down_time = machine.failure_rng.exponential(spec.mttr_h)
            while machine.state == "SDT_scheduled_down":
                yield self.env.timeout(0.1)
            was_running = machine.state == "PR_productive"
            machine.is_down = True
            machine.repaired = self.env.event()
            machine.breakdown.succeed()
            machine.state = "UDT_unscheduled_down"
            machine.total_down_time += self._evaluation_overlap(self.env.now, self.env.now + down_time)

            if self.events.enabled:
                self.events.emit(
                    "tool_state_change",
                    self.env.now * 3600,
                    {
                        "machine_id": machine.machine_id,
                        "tool_group_id": machine.group_id,
                        "semi_e10_state": machine.state,
                    },
                )

            yield self.env.timeout(down_time)
            machine.is_down = False
            machine.breakdown = self.env.event()
            machine.state = "PR_productive" if was_running else "SBY_standby"
            machine.repaired.succeed()
            if self.events.enabled:
                self.events.emit(
                    "tool_state_change",
                    self.env.now * 3600,
                    {
                        "machine_id": machine.machine_id,
                        "tool_group_id": machine.group_id,
                        "semi_e10_state": machine.state,
                    },
                )
            self._trigger_wake(machine.group_id)

    def _pm_process(self, machine: Machine, machine_index: int, total_machines: int):
        """Periodic Preventive Maintenance (PM / SDT) per SEMI E10 (SPEC §2.7)."""
        spec = machine.spec
        if not spec.pm_interval_h or not spec.pm_duration_h:
            return

        interval = spec.pm_interval_h
        duration = spec.pm_duration_h

        # Stagger initial PM offsets across machines in the group
        # so all machines do not enter PM simultaneously
        stagger = (machine_index / max(1, total_machines)) * interval
        if stagger > 0:
            yield self.env.timeout(stagger)

        while True:
            yield self.env.timeout(interval)

            # Wait if machine is currently busy processing or in unscheduled down
            while machine.state == "PR_productive" or machine.state == "UDT_unscheduled_down":
                yield self.env.timeout(0.1)

            machine.is_down = True
            machine.repaired = self.env.event()
            machine.state = "SDT_scheduled_down"
            machine.total_down_time += self._evaluation_overlap(self.env.now, self.env.now + duration)

            if self.events.enabled:
                self.events.emit(
                    "tool_state_change",
                    self.env.now * 3600,
                    {
                        "machine_id": machine.machine_id,
                        "tool_group_id": machine.group_id,
                        "semi_e10_state": machine.state,
                    },
                )

            yield self.env.timeout(duration)
            machine.is_down = False
            machine.state = "SBY_standby"
            machine.repaired.succeed()
            self._trigger_wake(machine.group_id)

            if self.events.enabled:
                self.events.emit(
                    "tool_state_change",
                    self.env.now * 3600,
                    {
                        "machine_id": machine.machine_id,
                        "tool_group_id": machine.group_id,
                        "semi_e10_state": machine.state,
                    },
                )

    def _wip_sampler_process(self):
        """Sample fab WIP every hour."""
        while True:
            yield self.env.timeout(1.0)
            now = self.env.now
            wip = len(self.active_lots)
            if now >= self.warmup_h:
                self.wip_samples.append((now, wip))
                if wip:
                    stall = now - max(self.last_step_completion, self.warmup_h)
                    self.longest_wip_stall_h = max(self.longest_wip_stall_h, stall)
                for group, queue in self.queues.items():
                    self.max_queue_lengths[group] = max(self.max_queue_lengths[group], len(queue))
            if self.events.enabled:
                self.events.emit("wip_sample", now * 3600, {"wip_count": wip})

    def start(self):
        """Schedule background processes before advancing the simulation clock."""
        self.env.process(self._arrival_process())
        self.env.process(self._wip_sampler_process())

        for tg_id, m_list in self.machines.items():
            tot_m = len(m_list)
            for idx, m in enumerate(m_list):
                m.breakdown = self.env.event()
                self.env.process(self._machine_loop(m))
                self.env.process(self._downtime_process(m))
                if self.enable_pm and m.spec.pm_interval_h:
                    self.env.process(self._pm_process(m, idx, tot_m))

    def run(self) -> ReplicationMetrics:
        """Run simulation end-to-end and compute performance metrics."""
        import time

        t_start = time.time()
        self.start()
        self.env.run(until=self.total_sim_h)
        t_elapsed = time.time() - t_start

        # Calculate metrics
        comp = self.completed_lots
        n_comp = len(comp)

        if n_comp > 0:
            cycle_times = [(l.completion_time - l.arrival_time) / 24.0 for l in comp]  # in days
            mean_ct = float(np.mean(cycle_times))
            std_ct = float(np.std(cycle_times))
            tardiness = [max(0.0, (l.completion_time - l.due_date) / 24.0) for l in comp]
            mean_tardy = float(np.mean(tardiness))
        else:
            mean_ct = std_ct = mean_tardy = 0.0

        eval_days = self.run_length_h / 24.0
        tput_lots = n_comp / eval_days if eval_days > 0 else 0.0
        tput_wafers = tput_lots * self.config.lot_size_wafers

        mean_wip = float(np.mean([w for _, w in self.wip_samples])) if self.wip_samples else 0.0

        # Calculate utilizations
        utilizations = {}
        for tg_id, m_list in self.machines.items():
            tot_busy = sum(m.total_busy_time for m in m_list)
            tot_avail = len(m_list) * self.run_length_h - sum(m.total_down_time for m in m_list)
            utilizations[tg_id] = tot_busy / tot_avail if tot_avail > 0 else 0.0

        bottleneck_u = utilizations.get("TG01_LITHO", 0.0)

        return ReplicationMetrics(
            total_started_lots=self.started_lots,
            completed_lots=n_comp,
            scrapped_lots=self.scrapped_lots,
            mean_cycle_time_days=mean_ct,
            cycle_time_std_days=std_ct,
            mean_tardiness_days=mean_tardy,
            throughput_lots_per_day=tput_lots,
            throughput_wafers_per_day=tput_wafers,
            mean_wip=mean_wip,
            max_queue_lengths=self.max_queue_lengths.copy(),
            longest_wip_stall_h=self.longest_wip_stall_h,
            bottleneck_utilization=bottleneck_u,
            tool_utilizations=utilizations,
            runtime_sec=t_elapsed,
        )
