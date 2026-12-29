# CaseMatch — repository foundation

CaseMatch is a research-literature discovery project for finding and comparing published clinical cases using hybrid retrieval and evidence-grounded RAG. It is not a clinical decision support or diagnosis system. Do not enter identifiable patient information.

**Milestone:** repository foundation (Phase 0). No application, corpus, model, cloud account, or deployment is included yet.

## Local setup (Windows PowerShell)

Extract this folder into a new `$HOME\Projects\casematch` directory. Keep the earlier `casematch-phase0` experiment separate. Run the following from the extracted folder:

```powershell
node --version
npm.cmd --version
python --version
git --version
npm.cmd ci --ignore-scripts
npm.cmd run check
git init -b main
git status --short
```

The dependency-free checks need Node 24.x, Python 3.12.x, npm and Git. The initial npm lockfile contains no external dependencies. GitHub and Cloudflare setup are deferred. Review the files before staging and committing. If Git requests identity, configure your own name and email locally; do not paste credentials or tokens into chat.

## Start here
- [Architecture](docs/architecture.md)
- [Engineering guardrails](AGENTS.md)
- [Decision record](docs/decisions/0001-v1-architecture.md)
- [Feasibility test plan](docs/feasibility.md)
- [Implementation checklist](docs/implementation-checklist.md)
- [Data provenance](docs/data-provenance.md)
- [Third-party notices](THIRD_PARTY_NOTICES.md)

## Foundation verification tools
- `python scripts/verify_artifacts.py assets PATH`: check flat per-file size and total file count throughout a deployment directory.
- `python scripts/verify_artifacts.py snapshot PAYLOAD_DIR MANIFEST.json`: create a content integrity manifest outside the payload directory.
- `python scripts/verify_artifacts.py verify PAYLOAD_DIR MANIFEST.json`: compare a restored payload against the original manifest.

These are local integrity checks, not evidence of a Cloudflare deployment or Kaggle checkpoint recovery. See the test plan for the live gates.

Source licensing for the project itself is undecided; do not publish the repository until the owner chooses a license and checks third-party notices.

## Development status

CaseMatch flagship development is progressing on the restart/local-first branch. Public deployment and final validation are pending.
