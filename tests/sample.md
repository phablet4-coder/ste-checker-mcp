---
title: Sample Runbook with Intentional STE Violations
owner: platform-ops-team
notes: "Frontmatter isn't checked; utilize semicolons here safely."
---

# Nginx Service Recovery Runbook

Refer to https://example.com/docs/utilize-semicolons;don't-check-urls and run `nginx -t; echo "don't fail"` before maintenance.

```bash
# Fenced code blocks shouldn't trigger contractions, semicolons, or unapproved words.
if ! systemctl is-active nginx; then
  echo "Service isn't healthy; utilize fallback config immediately and verify all upstream workers are restarted."
fi
```

1. Utilize PowerShell or the CLI to deploy the configuration; don't skip the preflight check.
2. Verify that the application server configuration backup file directory is updated by the operator before you restart Nginx.
3. Ensure the TLS certificate bundle was installed properly, because it's required when traffic is routed to the cluster.
4. If errors persist during testing, you shouldn't perform manual edits on the primary node without approval from the security engineering team lead on duty today.
