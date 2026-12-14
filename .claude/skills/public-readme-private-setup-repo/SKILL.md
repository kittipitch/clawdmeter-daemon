---
name: public-readme-private-setup-repo
description: Use when editing the smalltv-mod README or setup docs.
category: documentation
---

# Public README sends users to a third, private repo for their setup

The public onboarding README must name the two public clones (firmware, daemon) and tell each user to keep their own setup details in a private repo they create. Real secrets never go in git, private or not.

- Private repo holds: hostnames, MAC addresses, SSID choice, calendar IDs, daemon flags, per-unit firmware version, what broke.
- Keep the section between First-time setup and the docs index. Use a short table (clone, clone, create your own) and a two-line `git pull` recipe.
- Docs-only README change: no `FW_VERSION` bump, no tag, no release. The release rule in the project CLAUDE.md applies to firmware changes only. Pages rebuild triggers on `docs/**`, so a README-only edit does not rebuild it.
- After pushing, verify live: fetch the README from the public raw URL and grep for the new heading.
- Record the change in the journal so a later session does not read the missing tag as a skipped release.
- Never name a private sibling repo or project in a public README, even without a link. Write it generically ("a terminal panel"). Grep the diff for the private name before any push. A name pushed once stays in history; a history rewrite needs the owner's go-ahead.

Section template: `references/readme-section-template.md`.
