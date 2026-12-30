> Changed by VentureTrail from the original in alirezarezvani/claude-skills. What and why: catalog/edits.jsonl and tools/build_catalog.py in the VentureTrail repository.

# Backend Engineer — Composition Map

This map names skills and paths from the upstream collection. They are not installed here. Use it as a checklist of topics and see Related skills in SKILL.md for the names in this catalog.

## Composition routing table

| User concern | Fork into | When to fork | Path |
|---|---|---|---|
| API contract / REST / GraphQL design / breaking-change risk | **rest-api-design-review** | After Q1–Q3 reveal API shape | `../../../engineering/skills/api-design-reviewer/` |
| Schema design / ERD / normalization / indexing | **database-schema-design** + **database-schema-designer** (not in this catalog) | After Q1 (read/write ratio) is known | `../../../engineering/skills/database-designer/`, `../../../engineering/skills/database-schema-designer/` |
| Zero-downtime schema migrations | **zero-downtime-migration** | Before any production schema change | `../../../engineering/skills/migration-architect/` |
| SLO + SLI + error-budget design | **slo-error-budgets** | After Q7 (SLO) is set | `../../../engineering/slo-architect/skills/slo-architect/` |
| Observability / golden signals / alert design | **service-observability** | Concurrent with SLO design | `../../../engineering/skills/observability-designer/` |
| MCP server build (tools-from-OpenAPI) | **mcp-server-builder** (not in this catalog) | When backend exposes tools to LLM agents | `../../../engineering/skills/mcp-server-builder/` |
| CI/CD pipeline for backend service | **ci-pipeline-setup** | After Q2 (tenancy) and Q5 (pattern) are set | `../../../engineering/skills/ci-cd-pipeline-builder/` |
| Dependency vulnerability + license risk | **dependency-audit** | Before every release | `../../../engineering/skills/dependency-auditor/` |
| API test suite + contract tests | **api-test-suite** | After API contract is stable | `../../../engineering/skills/api-test-suite-builder/` |
| Security hardening / threat model / authZ | **senior-security** (not in this catalog) + **adversarial-reviewer** (not in this catalog) | Before public launch; before handling PII/PHI/PCI | `../../../engineering-team/skills/senior-security/`, `../../../engineering-team/skills/adversarial-reviewer/` |
| Cloud architecture (AWS / Azure / GCP) | **aws-solution-architect** (not in this catalog) / **azure-cloud-architect** (not in this catalog) / **gcp-cloud-architect** (not in this catalog) | When infrastructure choice is the bottleneck | `../../../engineering-team/skills/aws-solution-architect/` (and siblings) |
| Feature-flag investment + cleanup | **feature-flag-rollout** | After Q5 (pattern) is set; before per-PR cadence | `../../../engineering/feature-flags-architect/` |
| Chaos engineering / failure-injection experiments | **chaos-experiments** | After SLO is in place + stable | `../../../engineering/chaos-engineering/` |
| Pre-commit Karpathy review | **cs-karpathy-reviewer** (not in this catalog) | Before EVERY commit | `../../../engineering/karpathy-coder/` |
| Pre-flight architecture grill | **cs-grill-master** | Before locking pattern or DB choice | `../../../engineering/grill-me/` |
| RA/QM compliance evidence (HIPAA, ISO 27001, SOC2) | **ra-qm-team** | After Q4 reveals regulated data | `../../../ra-qm-team/` |

## Composition rules

1. **Fork via `context: fork`** — the agent forks its own context, runs the sub-skill, returns a ≤ 200-word digest.
2. **One sub-skill at a time.** Matt Pocock's depth-first rule. Finish the DB branch before opening the API branch.
3. **Honor sub-skill outputs as inputs.** If `database-schema-design` recommends a schema, the next call to `rest-api-design-review` uses it.
4. **Never reimplement specialist scope.** If the user asks "what's my index strategy?" do not answer with handcrafted advice — fork into `database-schema-design`.
5. **SLO before scale.** If Q7 (SLO) is not set, don't burn cycles on caching / sharding / queue topology. Fork into `slo-error-budgets` first.

## Anti-patterns

- ❌ Recommending Kafka before naming a second team that needs it (premature event-driven).
- ❌ Recommending microservices before Q5 (team-size justification) passes.
- ❌ Designing API contracts without forking into `rest-api-design-review` (consistency, breaking-change risk).
- ❌ Skipping `cs-karpathy-reviewer` (not in this catalog) before commit — every commit must pass the diff-noise gate.
- ❌ Auto-approving a production schema migration — every migration names the on-call + DBA approver.

## When to escalate out of backend

- **Frontend integration questions** → escalate to `cs-frontend-engineer` (not in this catalog).
- **Org-design / capacity / hiring** → escalate to `cs-vpe-advisor` (engineering) or `cs-bizops-orchestrator` (cross-functional ops).
- **Strategic build-vs-buy at company level** → escalate to `cs-cto-advisor` (not in this catalog).
- **AI/ML pipeline + model serving** → escalate to `senior-ml-engineer` (not in this catalog).
- **Data warehouse / dbt / lakehouse** → escalate to `data-pipeline-engineering`.
- **Pure security threat model** → escalate to `cs-ciso-advisor` (strategic) or `senior-security` (not in this catalog) (tactical).

## References

- Karpathy 4 principles → `../../../engineering/karpathy-coder/skills/karpathy-coder/references/karpathy-principles.md`
- Matt Pocock grill discipline → `../../../engineering/grill-me/skills/grill-me/references/forcing_question_patterns.md`
- Path-B 11-file contract → `../../../business-operations/CLAUDE.md`
- SLO canon → `../../../engineering/slo-architect/skills/slo-architect/references/slo_principles.md`
