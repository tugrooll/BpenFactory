# Git / GitHub branch workflow

Suggested branch tree:

```text
main
└── develop
    ├── feature/production-hmi
    ├── feature/quality-inspection
    ├── feature/maintenance-cmms
    ├── feature/mes-traceability
    ├── feature/analytics-grafana
    └── feature/auth-roles
```

For the initial publication, commit the current stable v4 code to `main`. Create `develop` from `main`. For each future change, branch from `develop`, commit the change, merge it back into `develop`, then merge tested `develop` into `main` for a release.

Useful history/tree command required by the course Git material:

```bash
git log --oneline --graph --all --decorate
```

The course calendar also mentions a “golden pen merge”. If the instructor provided a specific golden-pen branch/repository, use that exact branch as the merge source; do not invent its remote URL. Ask the instructor or check the class repository for the exact source branch.
