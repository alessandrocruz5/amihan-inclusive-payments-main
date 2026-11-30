# 08: Deploy configuration and CI

**What to build:** The app is ready to deploy on Vercel with Neon, and every pull request is checked automatically. Spec: Implementation Decisions (Deployment).

**Blocked by:** 02, 03, 06

**Status:** ready-for-agent

- [ ] Vercel config pins the Singapore region and a 120 s function limit, bundles the static pages and synthetic samples, and excludes tests
- [ ] Preview deployments run with no API key (offline reading)
- [ ] A CI workflow on pull requests and `main` runs on Python 3.12 with a Postgres service: applies migrations, runs pytest (contract suite included, nothing skipped) and the check scripts against both stores
- [ ] An `.env.example` lists every setting by name with no values
- [ ] A pull request shows CI green
