> Changed by VentureTrail from the original in alirezarezvani/claude-skills. What and why: catalog/edits.jsonl and tools/build_catalog.py in the VentureTrail repository.

# Secrets at commit time, and what to do when one got out

A secret is cheapest to stop before the commit exists. After a push it is in
every clone, fork and CI cache, and deleting it in a later commit removes it from
nothing but the tip.

## What to look for

Check the lines a commit adds, and the names of staged files:

- Tokens and keys from cloud, code hosting, payment, chat and AI providers, private key blocks, and passwords in URLs
- `api_key`, `secret`, `token` or `password` set to a long literal value rather than a placeholder or environment read
- `.env` (but not `.env.example`), `*.pem`, `*.key`, keystores, SSH keys, `credentials.json`, `.netrc`, `*.tfstate`
- Conflict markers

**Limits, stated plainly.** Pattern scanners miss secrets with no known shape
and simple passwords, and cannot tell a live key from a revoked one. Checking at
commit time is not an audit of history. For a
deeper scan of history, an open-source scanner such as gitleaks (MIT) or Yelp's
detect-secrets (which OWASP names) does more.

## When a secret has already been committed

Order matters:

1. **Revoke or rotate it first.** OWASP: "Keys that were exposed should undergo immediate revocation", then a replacement is issued. GitHub's guide on removing sensitive data says the same, and that once the secret is revoked or rotated, rewriting history "may not be warranted".
2. **Only then consider rewriting history** with `git filter-repo` (GitHub recommends it; `--sensitive-data-removal` needs 2.47+). A rewrite of a shared branch changes every later commit id and needs everyone to re-clone, so it is a team decision.
3. **Check where else it went:** CI logs, build artifacts, forks, chat pastes.
4. **Add a pre-commit secret scanner** (such as gitleaks) so the next one stops at the keyboard.

Not yet pushed? `git reset --soft HEAD~1` (or an interactive rebase on local
commits), remove the value, and commit again. Rotate anyway if it was ever in a
shared place such as a CI run or a screen share.

## Sources

1. OWASP, *Secrets Management Cheat Sheet* (8.1 detection before commit; 9.2 revocation and rotation). https://cheatsheetseries.owasp.org/cheatsheets/Secrets_Management_Cheat_Sheet.html
2. GitHub Docs, *Removing sensitive data from a repository*. https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/removing-sensitive-data-from-a-repository
3. MITRE, *CWE-798: Use of Hard-coded Credentials*. https://cwe.mitre.org/data/definitions/798.html
4. Git, `githooks` (pre-commit, commit-msg, pre-push). https://git-scm.com/docs/githooks
5. git-filter-repo (MIT). https://github.com/newren/git-filter-repo
6. gitleaks (MIT). https://github.com/gitleaks/gitleaks
7. Yelp, detect-secrets (Apache-2.0). https://github.com/Yelp/detect-secrets
