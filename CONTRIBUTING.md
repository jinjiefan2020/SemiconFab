# Contributing to SemiconFab.org

## Platform issues

Please open an [issue](https://github.com/jinjiefan2020/SemiconFab/issues) for bugs, corrections and feature requests. Include reproducible steps and the expected result. Do not share confidential material. We do not accept external platform code pull requests by default. A separately agreed contribution process would be required before accepting platform code.

Submit simulator or validator changes to [MIMAC-2026](https://github.com/jinjiefan2020/mimac2026/blob/v1.0.1/CONTRIBUTING.md) or the [Equipment Schema repository](https://github.com/jinjiefan2020/semiconfab-equipment-schema/blob/v1.0.1/CONTRIBUTING.md). Follow the relevant repository's sign-off and licensing instructions.

## Equipment records

Use the [equipment form](https://semiconfab.org/add-equipment) or send a data-only issue, email or record submission. Provide a source for each claim and distinguish measured, inferred and synthetic values. Do not submit confidential quotes, third-party documents, personal contact details or material you cannot authorize for public display. Use a public attribution name.

Include this statement with each new submission:

> I have the right to submit this record. I authorize SemiconFab.org to verify it and display the submitted data publicly. I do not grant commercial database rights through this submission.

> 我有权提交这条记录，并授权 SemiconFab.org 核验和公开展示所提交的数据。本次提交不授予商业数据库使用权。

Commercial database use requires separate, explicit permission. Neither silence nor a local download or copy grants permission. These submission terms do not change rights in historical records. Maintainers must check that the statement accompanies each incoming record before considering it for publication.

Install the [validator release](https://github.com/jinjiefan2020/semiconfab-equipment-schema/releases/tag/v1.0.1) in a virtual environment, then run:

```sh
python -m pip install https://github.com/jinjiefan2020/semiconfab-equipment-schema/releases/download/v1.0.1/schemavalidator-1.0.1-py3-none-any.whl
schemavalidator validate record.json
```

See [the submission runbook](SUBMISSION.md) for checks and [the license map](https://semiconfab.org/licensing) for scope.
