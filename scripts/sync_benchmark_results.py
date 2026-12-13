"""Render checked-in MIMAC-2026 T1 validation results into Benchmark pages."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from statistics import mean


ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "benchmark/simulator/results/formal-t1"
START = "<!-- BEGIN FORMAL T1 RESULTS -->"
END = "<!-- END FORMAL T1 RESULTS -->"
STATUS_ZH = {"PASS": "通过", "FAIL": "未通过", "REVIEW REQUIRED": "待判断"}


def number(metric, digits=2, scale=1):
    low, high = metric["ci95"]
    return f'{metric["mean"] * scale:,.{digits}f} [{low * scale:,.{digits}f}–{high * scale:,.{digits}f}]'


def render_sections(report):
    if not report["protocol"]["formal_t1"]:
        raise ValueError("Only the 30-seed formal validation belongs on this page.")

    gate1, gate2, gate3, gate4 = report["gates"]
    protocol = report["protocol"]
    seeds = protocol["seeds"]
    n = len(seeds)
    seed_range = f"{seeds[0]}–{seeds[-1]}"
    peak_group, peak = max(gate4["peak_queues"].items(), key=lambda item: item[1])
    stall = gate4["longest_in_process_stall_h"]
    wip = gate4["wip_windows"]["fifo"]
    pressure_wip = gate4["wip_windows"]["fifo_105"]
    baseline_wip = f'{wip["first_30_days"]:.1f} → {wip["last_30_days"]:.1f}'
    stress_wip = f'{pressure_wip["first_30_days"]:.1f} → {pressure_wip["last_30_days"]:.1f}'
    pvalue = "n/a" if gate3["pvalue"] is None else f'{gate3["pvalue"]:.4g}'
    fifo_runs = [run for run in report["replications"] if run["scenario"] == "fifo"]
    etch = 100 * mean(run["group_utilizations"]["TG03_ETCH"] for run in fifo_runs)
    cvd = 100 * mean(run["group_utilizations"]["TG05_CVD"] for run in fifo_runs)
    every_run_completed = all(run["completed"] > 0 for run in report["replications"])
    completions_en = "Every run completed lots." if every_run_completed else "At least one run completed no eligible lots."
    completions_zh = "所有运行均有批次完工。" if every_run_completed else "至少有一次运行没有符合统计条件的完工批次。"
    result_path = "/benchmark/simulator/results/formal-t1"
    repository_path = result_path.lstrip("/")

    gate_rows = [
        ("Lithography utilization", "光刻利用率", gate1,
         f'{gate1["lithography_pct"]:.2f}% (target 88%–93%)', f'{gate1["lithography_pct"]:.2f}%（目标 88%–93%）'),
        ("WIP at +5% arrivals", "到达率 +5% 时的在制品", gate2,
         f'{gate2["wip_growth_pct"]:+.2f}% (target ≥35%)', f'{gate2["wip_growth_pct"]:+.2f}%（目标 ≥35%）'),
        ("CR vs. FIFO tardiness", "CR 与 FIFO 的平均逾期", gate3,
         f'FIFO − CR {gate3["tardiness_difference_days"] * 86400:+.2f} s. Paired t-test p = {pvalue} (target &lt;0.01)',
         f'FIFO − CR {gate3["tardiness_difference_days"] * 86400:+.2f} 秒，配对 t 检验 p = {pvalue}（要求 &lt;0.01）'),
        ("Stability and deadlocks", "稳定性与死锁", gate4,
         f'Peak queue {peak:,} lots ({peak_group}). Longest sampled stall {stall * 60:.1f} min. Queue boundedness remains open.',
         f'最大队列 {peak:,} 批（{peak_group}），采样最长无工序完成 {stall * 60:.1f} 分钟。长期队列有界性待验证。'),
    ]
    html = [
        f'<p class="en-pair">{n} replications (seeds {seed_range}), 60 simulated days of warm-up and 365 days of evaluation. This run covers T1 dispatching with scheduled PM disabled. Lot-level KPIs use lots released and completed within the evaluation window.</p>',
        f'<p class="zh">{n} 组独立种子（{seed_range}），每组预热 60 天、评估 365 天。本轮验证 T1 派工，关闭计划维护。批次指标仅统计评估期内投料并完工的批次。</p>',
        f'<p class="en-pair">After the correction, FIFO mean available-time utilization was {etch:.2f}% for etch and {cvd:.2f}% for CVD.</p>',
        f'<p class="zh">修正后，FIFO 的刻蚀与 CVD 平均可用时段利用率分别为 {etch:.2f}% 和 {cvd:.2f}%。</p>',
        '<h3><span class="en-only">SPEC §6 validation</span><span class="zh-only">规范第 6 节验证结果</span></h3>',
        '<div class="table-wrap" style="overflow-x: auto"><table>',
        '<thead><tr><th scope="col">Gate / 验证项</th><th scope="col">Status / 状态</th><th scope="col">Observation / 实测</th></tr></thead>',
        '<tbody>',
    ]
    md = [
        f"{n} seeds ({seed_range}), 60 days of warm-up and 365 days of evaluation. T1 dispatching with scheduled PM disabled. Lot KPIs include only lots released and completed in the evaluation window.",
        "",
        f"FIFO mean available-time utilization was {etch:.2f}% for etch and {cvd:.2f}% for CVD.",
        "",
        "| SPEC §6 gate | Status | Observation |",
        "| --- | --- | --- |",
    ]
    for i, (en, zh, gate, en_value, zh_value) in enumerate(gate_rows, 1):
        status = gate["status"]
        html.append(
            f'<tr><th scope="row">{i}. <span class="en-only">{en}</span><span class="zh-only">{zh}</span></th>'
            f'<td><strong class="en-only">{status}</strong><strong class="zh-only">{STATUS_ZH[status]}</strong></td>'
            f'<td><span class="en-only">{en_value}</span><span class="zh-only">{zh_value}</span></td></tr>'
        )
        md.append(f"| {i}. {en} | {status} | {en_value} |")

    html.extend([
        '</tbody></table></div>',
        f'<p class="en-pair">Mean WIP in the first and last 30 evaluation days was {baseline_wip} lots for FIFO and {stress_wip} lots for FIFO at +5% arrivals. {completions_en} The transit model uses instantaneous inter-tool transfers, so this test does not cover AMHS deadlocks.</p>',
        f'<p class="zh">评估期前后各 30 天的平均在制品分别为：FIFO {baseline_wip} 批，投料增加 5% 的 FIFO {stress_wip} 批。{completions_zh}设备间转运按瞬时处理，本次结果不覆盖天车物流死锁。</p>',
        '<h3><span class="en-only">Dispatching baselines</span><span class="zh-only">派工基线</span></h3>',
        '<p class="en-pair">Values are means with 95% confidence intervals. Equal modeled step times cause SPT to select the same lots as FIFO.</p>',
        '<p class="zh">各项列出均值和 95% 置信区间。当前模型在同组内采用相同的预期工序时间，SPT 的选择与 FIFO 一致。</p>',
        '<div class="table-wrap" style="overflow-x: auto"><table><thead><tr>',
    ])
    md.extend(["", f"First → last 30 days mean WIP was {baseline_wip} lots for FIFO and {stress_wip} lots for FIFO at +5% arrivals.", ""])
    headings = [
        "Policy / 策略", "Cycle time (d) / 周期", "Tardiness (s) / 逾期",
        "Lithography (%) / 光刻利用率", "Throughput (wafers/d) / 产出", "WIP (lots) / 在制品",
    ]
    html.extend([f'<th scope="col">{heading}</th>' for heading in headings])
    html.append('</tr></thead><tbody>')
    md.extend(["| " + " | ".join(headings) + " |", "| --- | --- | --- | --- | --- | --- |"])
    for policy, stats in report["baselines"].items():
        fields = [
            number(stats[name], precision, 86400 if name == "tardiness" else 1)
            for name, precision in (("cycle_time", 2), ("tardiness", 2), ("utilization", 2), ("throughput", 0), ("wip", 1))
        ]
        html.append(f'<tr><th scope="row">{policy.upper()}</th>' + "".join(f"<td>{field}</td>" for field in fields) + "</tr>")
        md.append("| " + " | ".join([policy.upper(), *fields]) + " |")
    html.extend([
        '</tbody></table></div>',
        f'<p><a href="{result_path}/validation.json">Protocol &amp; all replications / 协议与逐次结果</a> · <a href="{result_path}/metrics.csv">Baseline metrics / 基线统计 CSV</a></p>',
    ])
    md.extend(["", f"[Protocol and all replications]({repository_path}/validation.json) · [Baseline metrics CSV]({repository_path}/metrics.csv)"])
    return "\n        ".join(html), "\n".join(md)


def sync(path, body, check):
    old = path.read_text()
    prefix, start, rest = old.partition(START)
    _, end, suffix = rest.partition(END)
    if not start or not end:
        raise ValueError(f"{path} lacks the results markers")
    indent = "        " if path.suffix == ".html" else ""
    new = f"{prefix}{START}\n{indent}{body}\n{indent}{END}{suffix}"
    if check and new != old:
        raise SystemExit(f"{path} is out of sync with the replication results.")
    if not check:
        path.write_text(new)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    report = json.loads((RESULTS / "validation.json").read_text())
    html, md = render_sections(report)
    sync(ROOT / "benchmark.html", html, args.check)
    sync(ROOT / "benchmark.md", md, args.check)


if __name__ == "__main__":
    main()
