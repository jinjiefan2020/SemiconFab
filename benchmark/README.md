# MIMAC-2026 demo and routes

The [simulator and source](https://github.com/jinjiefan2020/mimac2026), [release](https://github.com/jinjiefan2020/mimac2026/releases/tag/v1.0.1) and [specification](https://github.com/jinjiefan2020/mimac2026/blob/v1.0.1/docs/SPEC-v1.0.md) are maintained upstream.

- `routes.json` is generated from the pinned [route definitions](https://github.com/jinjiefan2020/mimac2026/blob/v1.0.1/data/routes.json). Do not edit the generated copy. The site keeps `/benchmark/routes.json` available.
- `routes-v1.1.json` is a historical experiment. The top-level `MIMAC-2026-SPEC-v1.0.md` is also historical. Neither is an alternative source for the demo or the current upstream specification.
- See [vendor inventory](../vendor/VENDOR.md) for the website snapshot.

The website uses a read-only runtime mirror. The browser worker loads the pinned engine from `vendor/mimac2026/`; the seven engine files are not maintained here. Make changes upstream, never in the mirror. Only after an upstream release, refresh the pins, rerun [vendor sync](../vendor/VENDOR.md) and check the hashes in CI.

The formal T1 [protocol and replications](https://github.com/jinjiefan2020/mimac2026/blob/v1.0.1/results/formal-t1/validation.json) and [metrics](https://github.com/jinjiefan2020/mimac2026/blob/v1.0.1/results/formal-t1/metrics.csv) are maintained only in the simulator repository. A browser run does not reproduce that evaluation.
