---
slug: benchmark
title_en: "MIMAC-2026: 300mm Wafer Fab Scheduling & Operations Research Benchmark"
title_zh: "MIMAC-2026：300mm 晶圆制造排程与运筹优化基准测试集"
description_en: "MIMAC-2026 is an open, synthetic benchmark for 300mm wafer fab scheduling, AMHS routing, and maintenance research with 18 tool groups and 217 machines."
description_zh: "MIMAC-2026 是面向 300mm 晶圆厂排程、AMHS 路径规划及设备维护研究的开放仿真基准测试集，涵盖 18 个设备组与 217 台机台。"
---

# MIMAC-2026 Benchmark Testbed

## 1. Hero

MIMAC-2026 is an open, citable benchmark testbed for 300mm wafer fab scheduling, automated material handling system (AMHS) routing, and preventive-maintenance research. It provides a shared operational baseline for comparing heuristic dispatching rules, mathematical programming solvers, and reinforcement learning agents under realistic cleanroom constraints. MIMAC-2026 is a synthetic, mathematically calibrated model of a modern multi-product logic facility; it is not a digital twin or direct replication of any specific commercial production fab.

MIMAC-2026 是一个面向 300mm 晶圆厂实时排程、自动化物料搬运系统（AMHS）天车路径规划以及预防性维护调度研究的开放、可引用的基准测试平台。它为启发式派工规则、运筹优化求解器和强化学习智能体在严苛洁净室物理约束下的性能比对提供了统一的基准。需要明确的是，MIMAC-2026 是一个经过严密数学标定的合成基准模型，旨在反映现代多产品逻辑晶圆厂的通用运行特征，而非任何真实商业晶圆厂的数字孪生。

---

## 2. The Modeled Fab

The benchmark models an advanced 300mm front-end and back-end logic manufacturing facility operating continuously 24 hours a day, 7 days a week, 365 days a year. Wafers travel exclusively inside Front Opening Unified Pods (FOUPs) standardizing batch transport at 25 wafers per lot. The complete fab topology comprises 18 tool groups containing exactly 217 production machines. Machine counts, tool categories (serial single-wafer processing vs. multi-lot thermal batching), availability parameters under the SEMI E10 standard, mean time between failures (MTBF), mean time to repair (MTTR), and sequence-dependent setup structures match specification Table 1 exactly.

本基准测试集建模了一座先进的 300mm 前道与后道逻辑芯片制造厂，实行全年 365 天、每周 7 天、每天 24 小时的全天候不间断生产。所有晶圆统一置于标准晶圆盒（FOUP）中流转，搬运批量严格为每批次 25 片（25 wafers/lot）。整座厂房包含 18 个设备组，共计 217 台生产机台。各机台的分类（单片串行处理机台与多批次热处理炉管）、遵循 SEMI E10 标准的可用度参数、平均无故障时间（MTBF）、平均修复时间（MTTR）及顺序相关的换模约束均与规范表 1 保持一致。

### Table 1: Equipment Tool Groups and Machine Counts

| Tool Group ID     | Equipment Name                  | Machine Count ($N_g$) | Tool Class | Batch Size ($B_{\min}, B_{\max}$) | Availability ($A_g$) | MTBF (h) | MTTR (h) | Setup Family Structure                                      |
| ----------------- | ------------------------------- | :-------------------: | :--------: | :-------------------------------: | :------------------: | :------: | :------: | ----------------------------------------------------------- |
| `TG01_LITHO`      | Immersion ArF / DUV Scanner     |          38           |  `serial`  |               1, 1                |        0.900         |   90.0   |   10.0   | Reticle Family (4 families; 15 min setup across families)   |
| `TG02_TRACK`      | Track Coater & Developer        |          35           |  `serial`  |               1, 1                |        0.920         |   92.0   |   8.0    | None (coupled to litho inline)                              |
| `TG03_ETCH`       | High-Density Plasma Dry Etcher  |          30           |  `serial`  |               1, 1                |        0.910         |   91.0   |   9.0    | Chemistry Type (Fluorine / Chlorine; 20 min setup)          |
| `TG04_STRIP`      | Plasma Resist Strip & Ashing    |           9           |  `serial`  |               1, 1                |        0.940         |  141.0   |   9.0    | None                                                        |
| `TG05_CVD`        | Dielectric PECVD & ALD          |          20           |  `serial`  |               1, 1                |        0.910         |   91.0   |   9.0    | Film Type (Oxide / Nitride / Low-k; 30 min clean setup)     |
| `TG06_PVD`        | Metal Sputter PVD System        |           9           |  `serial`  |               1, 1                |        0.920         |  115.0   |   10.0   | Target Material (Cu / Ta / TiN; 25 min clean setup)         |
| `TG07_FURN_DIFF`  | Atmospheric Diffusion Furnace   |           9           |  `batch`   |               2, 4                |        0.920         |  115.0   |   10.0   | Thermal Profile (Drive-in / Oxidation; incompatible recipe) |
| `TG08_FURN_LPCVD` | Low-Pressure CVD Furnace        |           7           |  `batch`   |               2, 4                |        0.920         |  115.0   |   10.0   | Tube Gas Family (Poly-Si / Si3N4; incompatible recipe)      |
| `TG09_IMPL_MED`   | Medium-Current Ion Implanter    |           7           |  `serial`  |               1, 1                |        0.900         |   90.0   |   10.0   | Dopant Species (B / P / As; 30 min source change)           |
| `TG10_IMPL_HIGH`  | High-Current Ion Implanter      |           7           |  `serial`  |               1, 1                |        0.900         |   90.0   |   10.0   | Dopant Species (B / P / As; 35 min source change)           |
| `TG11_CMP_OX`     | Dielectric ILD/STI CMP Polisher |           7           |  `serial`  |               1, 1                |        0.930         |  133.0   |   10.0   | Pad & Slurry Type (Silica / Ceria; 15 min conditioning)     |
| `TG12_CMP_MET`    | Metal (W / Cu) CMP Polisher     |           7           |  `serial`  |               1, 1                |        0.930         |  133.0   |   10.0   | Metal Slurry Type (W slurry / Cu barrier; 20 min flush)     |
| `TG13_WET_BENCH`  | Automated Wet Chemical Bench    |           5           |  `batch`   |               2, 4                |        0.940         |  156.7   |   10.0   | Chemical Bath (RCA-1 / RCA-2 / DHF; incompatible)           |
| `TG14_WET_SINGLE` | Single-Wafer Clean & Dry        |           7           |  `serial`  |               1, 1                |        0.940         |  156.7   |   10.0   | None                                                        |
| `TG15_RTP`        | Rapid Thermal Processing (RTP)  |           5           |  `serial`  |               1, 1                |        0.930         |  133.0   |   10.0   | Temperature Window (Spike / Soak; 10 min recipe tune)       |
| `TG16_MET_CD`     | CD-SEM & Overlay Metrology      |           6           |  `serial`  |               1, 1                |        0.950         |  190.0   |   10.0   | Recipe alignment (5 min)                                    |
| `TG17_MET_THICK`  | Spectroscopic Ellipsometer      |           4           |  `serial`  |               1, 1                |        0.950         |  190.0   |   10.0   | Film optical model (5 min)                                  |
| `TG18_INSPECT`    | Darkfield Optical Defect Tool   |           5           |  `serial`  |               1, 1                |        0.950         |  190.0   |   10.0   | Inspection threshold profile (5 min)                        |
| **Total**         | —                               |        **217**        |     —      |                 —                 |          —           |    —     |    —     | —                                                           |

---

## 3. Products & Routes

The production schedule concurrently balances three distinct product flows: Product A (Logic-HighVolume) represents high-performance computing microprocessors, accounting for 60% of starts across a 120-operation route requiring 28 lithography visits; Product B (Logic-MediumVolume) represents mobile applications processors, accounting for 30% of starts across a 104-operation route requiring 24 visits; and Product C (mixed-signal/automotive) represents embedded microcontrollers, accounting for 10% of starts across a 92-operation route requiring 20 visits. All product routes exhibit severe structural re-entrancy, repeatedly cycling lots back through photolithography (`TG01_LITHO`), dry etch (`TG03_ETCH`), and chemical vapor deposition (`TG05_CVD`) as successive dielectric, metal, and interconnect layers are built up.

该晶圆厂在生产中同步混合投产三种芯片产品：产品 A（Logic-HighVolume）对标高性能计算处理器，占投产总量的 60%，工艺路线包含 120 道工序，需经历 28 次光刻循环；产品 B（Logic-MediumVolume）对标移动终端系统级芯片（SoC），占投产总量的 30%，路线包含 104 道工序，需经历 24 次光刻循环；产品 C（混合信号/汽车电子）对标车规级微控制器，占投产总量的 10%，路线包含 92 道工序，需经历 20 次光刻循环。所有产品的加工流程均呈现高度的重入特性（re-entrant routes），即晶圆批次在沉积、光刻与刻蚀各层结构时，会反复回到 `TG01_LITHO`、`TG03_ETCH` 与 `TG05_CVD` 等核心机台组执行加工。

---

## 4. Workload Calibration

Lots enter the fab according to a stationary Poisson process with an arrival rate of $\lambda = 2.40$ lots/hour, corresponding to 57.6 lots/day or 1,440 wafers/day. The global bottleneck of the facility is photolithography (`TG01_LITHO`, 38 scanners), engineered to operate at exactly 91.23% stationary utilization within the required 88%–93% design band. The stationary utilization formula is defined as arrival rate multiplied by workload per lot divided by effective machine capacity.

晶圆批次按齐次泊松过程到达厂房，投产速率设定为 $\lambda = 2.40$ 批/小时（折合 57.6 批/天，即 1,440 片晶圆/天）。全厂的容量主瓶颈被明确设定为光刻机台组（`TG01_LITHO`，共 38 台步进光刻机），其稳定利用率被精确标定在 91.23%，处于规范要求的 88%–93% 稳态负荷区间内。利用率计算公式遵循基础排队论定义：到达率乘以每批晶圆在机台组上的平均负荷时间除以机台组的有效综合产能（$U = \lambda \cdot W / C$）。

---

## 5. Three Benchmark Tasks

MIMAC-2026 formalizes three operational tasks spanning machine-level scheduling, inter-bay transport logistics, and asset health management:

- **T1 — Dynamic lot dispatching**: Whenever an individual machine becomes idle, the dispatching controller selects the next lot (or batch of compatible lots) from the queue of waiting lots resident in the local tool buffer. The decision variable is the lot index assigned to the machine at decision time $t$, and the primary evaluation metric is mean cycle time.
- **T2 — AMHS OHT routing**: Whenever a lot completes an operation and requires transfer to an upstream or downstream bay, the material handling supervisor dispatches one of 60 overhead hoist transport (OHT) vehicles across 8 inter-bay track loops and 18 intra-bay spurs. The decision variable is the vehicle dispatch assignment and track routing path, and the primary evaluation metric is mean FOUP delivery time.
- **T3 — Opportunistic PM scheduling**: Scheduled preventive maintenance for critical tool groups `TG01_LITHO`, `TG03_ETCH`, and `TG05_CVD` must be executed within a floating window of $\pm 24\text{ hours}$ around nominal target deadlines. The decision variable is the initiation timestamp for tool PM, and the primary evaluation metric is effective production rate.

MIMAC-2026 规范了半导体制造运行的三个核心基准任务，覆盖机台级派工、跨工区物流与设备资产维护：

- **T1 — 动态实时批次派工**：当任意机台加工完毕变为空闲状态时，派工调度器必须从本地机台缓冲区等待队列中挑选下一个（或下一炉兼容）批次上机加工。决策变量为决策时刻 $t$ 分配给空闲机台的晶圆批次索引，主评价指标为平均生产周期（Mean Cycle Time）。
- **T2 — AMHS 天车路径规划**：当某批次加工完成需要跨工区转运时，调度系统需在由 8 条主干环线与 18 条工区支线组成的轨道网络中指挥 60 台天车（OHT）执行抓取与搬运。决策变量为天车分派关系与轨道分支路径选择，主评价指标为平均 FOUP 交付时间（Mean FOUP Delivery Time）。
- **T3 — 机会性预防维护调度**：针对高负荷核心机台 `TG01_LITHO`、`TG03_ETCH` 与 `TG05_CVD` 的周期性维护，允许在到期时间前后 $\pm 24$ 小时浮动窗口内灵活安排。决策变量为机台维护停机启动的具体时间戳，主评价指标为有效生产产出率（Effective Production Rate）。

---

## 6. T1 Baselines and Formal Validation

The previous 78.65% lithography result reflected upstream starvation from overloaded etch and CVD groups. The corrected simulation includes the mean setup allowance once and uses the setup family count configured for each tool group.

In the formal T1 evaluation, Gate 1 passed, Gates 2 and 3 failed, and Gate 4 still requires review. The browser demo is not a substitute for this evaluation.

正式 T1 评测中，第 1 项通过，第 2、3 项未通过，第 4 项仍需复核。浏览器演示不能替代正式评测。

[Protocol and replications / 评测协议与逐次结果 (JSON)](https://github.com/jinjiefan2020/mimac2026/blob/v1.0.1/results/formal-t1/validation.json) · [Baseline metrics / 基线统计 (CSV)](https://github.com/jinjiefan2020/mimac2026/blob/v1.0.1/results/formal-t1/metrics.csv)

## 7. Evaluation Protocol

To guarantee scientific reproducibility when evaluating novel scheduling or reinforcement learning policies against the baselines, researchers must follow the formal evaluation protocol: a 60-day warm-up period to stabilize fab inventory, followed by a 365-day performance measurement run. Experiments require 30 independent replications executed under Common Random Numbers (CRN) across compared policies, reporting 95% confidence intervals and evaluating statistical significance via paired Student's t-tests at $\alpha = 0.05$.

为确保研究人员在比对新型调度算法或强化学习模型时具备统计可信度与科学复现性，基准评测必须遵循严谨的统计评估协议：设置 60 天预热期（warm-up period）以消除初态偏差使在制品库存趋于平稳，随后进行 365 天的数据采集运行。正式实验须采用 30 次独立随机种子重复，且在所有对照算法间采用公共随机数（Common Random Numbers, CRN）机制，最终报告 95% 置信区间，并在显著性水平 $\alpha = 0.05$ 下进行配对 t 检验。

---

## 8. Run It Yourself

Unpack the [source ZIP](https://github.com/jinjiefan2020/mimac2026/releases/download/v1.0.1/mimac2026-1.0.1-source.zip). Install from the unpacked root in a new Python 3.9+ virtual environment, then run the example in a separate directory. This short run is not the formal 30-seed evaluation.

解压[源码包](https://github.com/jinjiefan2020/mimac2026/releases/download/v1.0.1/mimac2026-1.0.1-source.zip)，在源码根目录用独立的 Python 3.9+ 虚拟环境安装，再到单独的目录试运行。以下短例不代表正式评测结果。

```sh
python -m pip install .
mkdir -p ../mimac-run
cd ../mimac-run
mimac-benchmark --replications 1 --warmup-days 1 --run-days 7 --output-dir quick
```

## 9. Limitations

The simulation uses synthetic parameters. The formal results cover T1 with scheduled maintenance disabled. Tool transfers are instantaneous and batches are grouped by tool group. The results do not establish long-run queue boundedness or validate T2 routing and T3 maintenance policies.

模型使用合成参数。正式结果覆盖 T1 派工，关闭计划维护。设备组间瞬时转运，组批以设备组为单位。有限时长结果无法证明长期队列有界性，也不覆盖 T2 和 T3。

---

## 10. Source and citation / 源码与引用

SemiconFab.org. *MIMAC-2026 Benchmark Testbed*, v1.0.1. Include the exact revision used. 引用时请注明实际使用的代码版本。

[v1.0.1 DOI / 此版本](https://doi.org/10.5281/zenodo.25171172) · [Concept DOI / 全部版本](https://doi.org/10.5281/zenodo.25171171)

[Repository](https://github.com/jinjiefan2020/mimac2026) · [Release](https://github.com/jinjiefan2020/mimac2026/releases/tag/v1.0.1) · [CITATION.cff](https://github.com/jinjiefan2020/mimac2026/blob/v1.0.1/CITATION.cff) · [Specification](https://github.com/jinjiefan2020/mimac2026/blob/v1.0.1/docs/SPEC-v1.0.md) · [Routes](https://github.com/jinjiefan2020/mimac2026/blob/v1.0.1/data/routes.json) · [Website JSON](/benchmark/routes.json)

Simulator code: Apache-2.0. Project-owned benchmark text, synthetic routes and configuration, and formal T1 results: CC BY 4.0. [Terms by file](https://github.com/jinjiefan2020/mimac2026/blob/v1.0.1/LICENSING.md) · [Platform licensing](/licensing).

---

Looking for real equipment data? [Browse the open equipment catalog →](/catalog-demo.html)

想找真实设备数据？[浏览开放设备目录 →](/catalog-demo.html)
