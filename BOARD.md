# Board

What must change. The goal is zero. **Completion is deletion** — no closed state, no archive; git history is the
record. Context lives in [`docs/`](docs/index.md), never here: a line that cannot be completed is documentation, and
belongs on a docs page instead.

`BOARD.md` holds only work actionable now (no waiting state). Anything waiting on a date, person, external event, or
live deploy goes to `WATCH.md` beside `BOARD.md` (created only when needed: when, what to check, what each outcome does).

**Order is priority**, and priority is decided by these rules, top down:

1. **Blocks someone else** — another person, another repo, another line.
2. **User-visible breakage.**
3. **User-visible feature.**
4. **Internal cleanup.**

Ties break to the smaller line.

---

- Migrate repo secrets from ansible-vault and raw age to sops. Replace ansible/vault.yml, ansible/secrets/vault-pass.age, ansible/secrets/dev-env.age, ansible/secrets/age-recipients.txt, and ansible.cfg's vault_password_file with .sops.yaml + sops-encrypted secret files, update .pre-commit-config.yaml and .github/workflows/deploy.yml (switching GitHub production secret ANSIBLE_VAULT_PASSWORD to SOPS_AGE_KEY); done when sops decrypts the dev .env and deploy token, pre-commit refuses plaintext secrets, and ansible-playbook deploy.yml --syntax-check passes without .vault_pass. Doc-impact: operations.md, hazards.md.

<!-- cycles-since-upkeep: 3 -->
