<!-- SemiconFab.org — Source-available 300mm Wafer Fab Digital Twin Platform -->

# SemiconFab · Website v2.0

SemiconFab is a source-available 300mm logic semiconductor wafer fabrication digital twin and equipment catalog platform combining first-principles cleanroom visualization, discrete-event scheduling benchmarks, and crowdsourced equipment taxonomy.

**[Website](https://semiconfab.org/)** · [Licensing and data use](https://semiconfab.org/licensing) · [Contributing](CONTRIBUTING.md)

| Component | Scope and source |
| --- | --- |
| Platform and digital twin | [PolyForm Noncommercial 1.0.0](LICENSE), source-available |
| [MIMAC-2026](https://github.com/jinjiefan2020/mimac2026) | Simulator code Apache-2.0; project specification, synthetic routes/configuration and formal T1 results CC BY 4.0. [Release 1.0.1](https://github.com/jinjiefan2020/mimac2026/releases/tag/v1.0.1) |
| [Equipment Schema](https://github.com/jinjiefan2020/semiconfab-equipment-schema) | JSON Schema 1.0 Apache-2.0; validator code MIT; upstream specification and diagram CC BY 4.0. [Release 1.0.1](https://github.com/jinjiefan2020/semiconfab-equipment-schema/releases/tag/v1.0.1) |

The 167 published estimates remain accessible under their existing terms. Visibility does not open the entire commercial database. Missing estimates are unknown, not zero.

---

## Architecture Map

```
┌────────────────────────────────────────────────────────────────────────┐
│                        SemiconFab Platform                             │
├────────────────────────────────┬───────────────────────────────────────┤
│ 1. 3D Digital Twin             │ Cleanroom ballroom, subfab MEP loops, │
│    (/twin, twin.html)          │ SEMI E10 stack lights, AMHS monorail  │
├────────────────────────────────┼───────────────────────────────────────┤
│ 2. Equipment Catalog           │ 253 equipment records,                │
│    (/catalog-demo.html,        │ 5 provenance tiers, 24 process        │
│     catalog.json, schema.json) │ categories, Schema v1.0 standard      │
├────────────────────────────────┼───────────────────────────────────────┤
│ 3. MIMAC-2026 Benchmark        │ 18 tool groups, 217 machines, 3 logic │
│    (/benchmark, benchmark.html,│ products (A/B/C), Gym API (FabEnv),   │
│     vendor/mimac2026/)         │ SimPy discrete-event simulation engine │
├────────────────────────────────┼───────────────────────────────────────┤
│ 4. Submission & Verification   │ Crowdsourced equipment prefill form,  │
│    (/add-equipment,            │ client-side Schema v1.0 validation,   │
│     /verification)             │ field-level provenance information  │
├────────────────────────────────┼───────────────────────────────────────┤
│ 5. Pure Static Hosting         │ Cloudflare Pages global static edge,  │
│    (wrangler.toml)             │ zero serverless runtime, zero DB      │
└────────────────────────────────┴───────────────────────────────────────┘
```

- **Fab Data Layer (`/fab-data-layer`, `fab-data-layer.html`)**: 5-layer fab data flow architecture and shop-floor signal propagation teaching model.
- **Fab Operations (`/fab-operations`, `fab-operations.html`)**: Unified map of semiconductor fab operational domains, available modules, and planned topics.
- **MES & Dispatch (`/fab-mes`, `fab-mes.html`)**: Interactive teaching explainer on how MES routes, queues, dispatches, executes, tracks, and holds wafer lots.
- **APC, Yield & Metrology (`/fab-apc-yield-metrology`, `fab-apc-yield-metrology.html`)**: Interactive teaching model explaining SPC control charts, FDC trace fault detection, run-to-run recipe feedback, inline metrology, defect Pareto signatures, and yield waterfall accounting.

> **Cleanroom Digital Twin Sandbox Scope**:  
> 本洁净室为 SemiconFab 概念验证与全谱系设备编目孪生沙盒，集成了前道与后道代表性设备，但机台数量显著少于实际先进制程Fab。_(This cleanroom serves as a SemiconFab proof-of-concept and full-spectrum equipment catalog digital twin sandbox, integrating representative front-end and back-end equipment, with machine counts significantly lower than an actual high-volume advanced node semiconductor fab.)_

---

## Local Development in 3 Steps

1. **Clone the repository and install formatter/linter tools**:

   ```bash
   git clone https://github.com/jinjiefan2020/SemiconFab.git
   cd SemiconFab
   npm install
   ```

2. **Use an isolated Python environment** (optional). Follow the [simulator](https://github.com/jinjiefan2020/mimac2026/releases/tag/v1.0.1) or [validator](https://github.com/jinjiefan2020/semiconfab-equipment-schema/releases/tag/v1.0.1) release instructions. For example:

   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   python -m pip install https://github.com/jinjiefan2020/semiconfab-equipment-schema/releases/download/v1.0.1/schemavalidator-1.0.1-py3-none-any.whl
   ```

3. **Serve locally**:
   ```bash
   npx serve .
   # or
   python3 -m http.server 8000
   ```
   Open `http://localhost:8000/` or `http://localhost:8000/twin.html` in any modern web browser.

---

## Updating the browser demo

[MIMAC-2026](https://github.com/jinjiefan2020/mimac2026) is the only source of the simulator, its configuration and the baseline routes. The Pyodide worker loads the local runtime from `vendor/mimac2026/` in the browser. The seven files in `_engine/` are frozen upstream. This repository is not a second simulator project.

Treat `vendor/`, `benchmark/routes.json`, the embedded twin routes and the schema mirrors as read-only. Never patch them by hand. Propose changes in the appropriate upstream repository. After an upstream release, review its tag, commit and checksums, update the release pins and rerun [vendor sync](vendor/VENDOR.md). Run `python3 scripts/sync_vendor.py --check` and require the CI hash checks to pass.

The [formal T1 protocol and replications](https://github.com/jinjiefan2020/mimac2026/blob/v1.0.1/results/formal-t1/validation.json) and [metrics](https://github.com/jinjiefan2020/mimac2026/blob/v1.0.1/results/formal-t1/metrics.csv) stay upstream. The browser demo runs an illustrative simulation, not the formal evaluation.

## Directory Map

| Path                   | Contents                                                                                   |
| :--------------------- | :----------------------------------------------------------------------------------------- |
| `benchmark/` | Pyodide demo and generated `routes.json` compatibility endpoint |
| `vendor/` | Pinned upstream files and [checksums](vendor/VENDOR.md). Use `scripts/sync_vendor.py`; do not edit generated copies. |
| `schema.json` | Generated compatibility copy of Equipment Schema 1.0 |
| `data/`                | Master equipment databases (`semiconductor_equipment_database.json`, `.csv`)               |
| `diagrams/`            | Standalone SVG architectural diagrams and benchmark illustrations                          |
| `downloads/` | [Versioned download links](downloads/README.md) |
| `js/`                  | Client-side internationalization dictionaries (`translations.js`, `i18n.js`)               |
| `output/`              | Schema v1.0 migration audit trail and reports (`migration_report.md`, `README.md`)         |
| `scripts/`             | Data synthesis and event trace generation utilities (`generate_twin_events.py`)            |
| `tools/`               | Catalog build pipeline (`build_catalog.py`) and migration tools (`migrate.py`)             |
| `twin/`                | Operational trace event logs (`events-t1-fifo.jsonl`) consumed by the 3D twin              |

---

## Contributing & Code Style

Open issues for platform changes. Platform code pull requests are not accepted by default. To submit data, read [CONTRIBUTING.md](CONTRIBUTING.md) and [SUBMISSION.md](SUBMISSION.md). Contribute simulator or validator changes in the corresponding upstream repository.

Use a branch for site changes, run the repository checks and review the Pages preview before merging. Merging to `main` publishes the website. Use a reviewed revert to roll back the website without changing upstream releases.

## License

See [LICENSE](LICENSE), [third-party notices](THIRD-PARTY-NOTICES.md) and [trademark policy](TRADEMARK.md). Commercial licensing: info@semiconfab.org.
