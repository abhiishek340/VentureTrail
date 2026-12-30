> Changed by VentureTrail from the original in alirezarezvani/claude-skills. What and why: catalog/edits.jsonl and tools/build_catalog.py in the VentureTrail repository.

# CI Integration Examples

## GitHub Actions

The upstream commit checker is not included. Use an established tool such as commitlint in a pull-request job, following its current documentation, and compare the branch with `origin/main`.

## GitLab CI

Run the same tool in a job of the `test` stage.
