> Changed by VentureTrail from the original in alirezarezvani/claude-skills. What and why: catalog/edits.jsonl and tools/build_catalog.py in the VentureTrail repository.

# Commit series checklist (before push)

Branch: ________________   Upstream: ________________   Date: ________

## Plan
- [ ] Commit plan agreed; commits planned: ____
- [ ] No `.env`, key or state files staged; `.gitignore` updated where needed
- [ ] Moves carry their callers' import edits
- [ ] Formatting is its own commit; mixed files were staged with `git add -p`
- [ ] Each behaviour change carries its tests

## Gate
- [ ] Staged changes read for secrets before every commit
- [ ] Anything that was ever pushed or shared and looked like a secret has been rotated

## Messages
- [ ] Every subject is specific and under 72 characters
- [ ] Every commit over ~40 lines says why in its body
- [ ] No fixup!/squash!/WIP commits left (`git rebase -i --autosquash <upstream>`)

## Proof
- [ ] `git rebase -x "<test command>" <upstream>` passed at every commit

Signed off by: ________________ (a person, not the agent)
