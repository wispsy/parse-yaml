# Manual verification

## Local verification

Use Python 3.14 and Evok 0.7.0 or later:

```sh
ev install --group dev
ev env verify
ev exec peaches check src tests
ev exec peaches lint src tests --profile wispsy-core-v1
ev exec python -W error::ResourceWarning -m pytest -q
ev exec python scripts/check_distribution.py --frontend ev --output-dir dist
```

Install Evok outside the project environment so it is on PATH. Only the
development group uses Peaches and pytest; Evok Build is the isolated build
backend. The independent pytest suite is retained to avoid losing existing
fixture and exception-matching coverage.

## Hosted verification

- GitHub: dispatch **Checks** on the intended ref.
- GitLab: create a web pipeline on the intended branch and play **verify**.
  The mirror never publishes. Check the source commit and reports.

Normal pushes, PRs, tags, and schedules do not start these workflows on refs
with this policy. Historical refs retain their historical configurations.

## Release

Dispatch **Release** on the exact version tag from reviewed main to qualify
the distributions. Tags alone do not publish. The upload job additionally
requires an explicit `publish: true` decision and a protected version tag.
The existing GitHub Actions environment and Trusted Publisher remain in
place. Check that the version is unused; never replace an existing release.
