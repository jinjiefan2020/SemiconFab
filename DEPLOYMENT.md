# SemiconFab.org — Production Deployment Guide (Website v2.0)

This document describes the standard deployment procedure for **SemiconFab.org** on Cloudflare Pages.

---

## Architecture: Purely Static

SemiconFab is architected as a **purely static application**:

- **Zero Serverless Functions**: No Cloudflare Workers or Pages Functions runtime.
- **Zero Database Overhead**: No Cloudflare D1 edge database; all legacy database bindings and edge scripts decommissioned.
- **Revalidation**: Inspect `_headers` on the preview. The schema endpoints, `/benchmark/routes.json`, `/benchmark/pyodide-worker.js` and `/vendor/*` use `max-age=0, must-revalidate`; they are not immutable URLs.
- **Review gate**: Require the Site integrity check before merging. Test critical URLs and actual response bodies on the Pages preview. Excluded routes must return 404, not an HTML fallback or restricted file. A static ignore file or a local test alone does not prove the deployed behavior.

---

## 1. Standard Deployment Method: Cloudflare Pages Git Integration (Connect to Git)

The primary and standard production deployment pipeline is automated via Cloudflare Pages GitHub integration:

- **Git Provider**: GitHub (`jinjiefan2020/SemiconFab`)
- **Production Branch**: `main`
- **Build Preset**: `None`
- **Build Command**: `(none / empty)`
- **Build Output Directory**: `.`

Review the Pages preview and required checks on a branch. Only an approved merge into `main` publishes the site. Upstream releases do not deploy it. Roll back with a reviewed revert.

---

## 2. Blue-Green Deployment & Zero-Downtime Rollout

For major releases or infrastructure migrations, a blue-green deployment strategy ensures zero downtime:

1. **Deploy New Project (Green)**:
   - Create a clean Pages project connected to the repository (`Connect to Git`), tracking branch `main`.
   - Verify all routes and assets on the assigned `*.pages.dev` preview domain.
2. **Smoke Verification on Green**:
   - Spot-check key endpoints: `/`, `/twin`, `/benchmark`, `/catalog-demo.html`, `/add-equipment`, `/data-standard`, `/verification`.
   - Confirm zero console errors, correct provenance rendering, and 200 HTTP responses.
3. **Switch Custom Domain**:
   - In Cloudflare Pages Dashboard, navigate to Custom Domains on the Green project.
   - Attach `semiconfab.org` (and `www.semiconfab.org`). Cloudflare updates DNS routing instantaneously with zero downtime.
4. **Retain Blue as Rollback**:
   - Keep the previous project (Blue) in standby for 30 days as an instant rollback target if unforeseen regressions arise.

---

## 3. Isolated preview only

The live Git preview served files matching `.pagesignore`. That file is an **offline inventory**, not an access control. The root-output settings above describe the inherited production configuration, not a safe upload procedure. Do **not** upload this checkout or use its unfiltered Git preview as release evidence. Do not merge until an approved production workflow also passes the exclusion checks.

Build from a clean, reviewed checkout with Git and Python 3.12. The two destination paths must not exist. No credentials, network or Cloudflare configuration are needed to build.

```sh
python3 -B scripts/check_site.py
python3 -B scripts/build_pages.py --output ../semiconfab-preview --zip ../semiconfab-preview.zip
```

- `scripts/pages-public.txt` is a sorted, literal list of approved paths, including the Pages controls `_headers` and `_redirects`. Review additions individually. Never regenerate this list from a directory scan. Classify everything else in `.pagesignore`. Git history and the public repository remain visible independently of these choices.
- The builder takes only tracked, matching Git blobs. Missing files, unsafe paths, symlinks, policy disagreement or existing destinations stop the build. The archive has fixed metadata and no top-level directory. The CI check builds temporary files only, without uploading or publishing them.
- Use only the generated folder or ZIP for a separately authorized static preview. Do not place the ZIP, QA evidence, scripts or config in the upload. No Workers, Functions, production domain changes or dashboard edits are required for the build itself.
- Before accepting a preview, compare decoded responses to the approved bytes. Check the home page, benchmark and Twin, schema, routes, local wheel, vendor, all six public data files and redirects; verify revalidation headers. Every excluded route and a missing control must return **HTTP 404**, not a successful HTML fallback. The root 404 page must also work at nested URLs. Local checks do not establish deployed behavior.

---

## 4. Custom Domain & Global Edge Network

The production site is bound to the apex domain `semiconfab.org`:

- Custom Domain: `https://semiconfab.org`
- Pages Dev Preview: `https://semiconfab.pages.dev`

SSL/TLS certificates and global CDN edge routing are managed automatically by Cloudflare.

---

## 5. Equipment Submission Flow

Equipment contributions and taxonomy extensions do not use server-side submission endpoints:

1. **Contributor Web Interface**: Users author equipment specifications through `/add-equipment` (`add-equipment.html`), which validates against `schema.json` entirely in-browser.
2. **Submission Protocol**:
   - Primary: **Download JSON** / **GitHub Issue / PR** generated by the client-side prefill link.
   - Secondary: Direct email export to `info@semiconfab.org`.
3. **Maintainer ingestion**: Verify the authorization in [CONTRIBUTING.md](CONTRIBUTING.md). Use the [released validator](https://github.com/jinjiefan2020/semiconfab-equipment-schema/releases/tag/v1.0.1) and run `schemavalidator validate record.json` before the catalog review.
