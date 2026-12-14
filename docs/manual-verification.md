# Manual verification

## Local verification

Use Python 3.14 and Evok 0.7.0 or later:

```sh
ev install --group dev --locked-wheels .gitlab/native-wheels.lock
ev sync
ev env verify
ev exec peaches check src tests
ev exec peaches lint src tests --profile wispsy-core-v1
ev exec peaches test tests --backend unittest
ev exec python scripts/check_distribution.py --frontend ev --output-dir dist
```

Install Evok outside the project environment so it is on PATH. The portable
wheel snapshot pins Peaches and its parser dependency by hash; Evok resolves
the local editable against those exact wheels, then replays the environment
lock. Evok Build is the isolated build backend.

The 23 cases use standard-library unittest, run by Peaches in hosted jobs.
Pytest is available only as an optional local comparison:
`uv run --locked --group reference python -m pytest -q`. An independent runner
with no pytest dependency is `PYTHONPATH=src python -m unittest discover -s tests`.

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
