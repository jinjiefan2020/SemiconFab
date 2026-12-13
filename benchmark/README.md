<!-- MIMAC-2026 300mm wafer fab benchmark specification files and route definitions. -->

# Benchmark Data and Specifications

This directory contains the machine-readable route configurations (`routes.json`) and discrete-event simulation engine for the MIMAC-2026 simulation benchmark. The canonical technical specification is located at [/MIMAC-2026-SPEC-v1.0.md](/MIMAC-2026-SPEC-v1.0.md).

## Route versions

- `routes.json` matches SPEC v1.0 and the active simulator configuration. The test suite checks both operation counts and exact simulator order.
- `routes-v1.1.json` preserves the alternative passivation and pad-open tails. These routes change tool-group visit counts and are not used for the v1.0 baseline.
