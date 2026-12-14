---
name: smalltv-daemon-painted-screens
description: Use when designing a SmallTV screen or its daemon push.
category: device-display
---

# SmallTV screens: daemon paints, device stores nothing

Directive: the daemon renders the whole 240×240 frame and pushes it as one picture. The device keeps only the current frame, never lists, records or source data. Layout changes are then daemon-only, with no firmware flash.

- Transport: same path as the album. Multipart `frame` POST to `/api/album`; `album_push_loop` in `clawdmeter-daemon/clawdmeter_daemon.py` sends one frame per device rotation. The device replies `next` seconds and the daemon sleeps until then.
- Storage: the user stated it directly: "dont keep it on device daemon push only to save space". Do not add a data list, cache or font pack to firmware for a new page.
- Sensor values the device cannot sample itself (the panel has no framebuffer to read back): the daemon measures them and packs them into spare frame bytes. Worked case: poster top-band mean luminance rides in the frame's final trailer byte (was always-0 padding) so the device can pick a readable title colour; frame size unchanged, and an old/zero byte defaults to the pre-feature behaviour. Check field boundaries and length caps before reusing a padding byte.
- Title colour (owner 2026-11-01): mean RGB of the poster's top 20% (48 rows), then reverse each channel (`255 - c`). Nothing else: no colour wheel, no default colour, no contrast tweak. Measured on 36 cached posters, plain reverse left 19/36 posters with over 25% of title pixels under 3:1; 180° wheels were worse; plain yellow over the top 40 rows dimmed to 35% gave 0/36. Any new colour rule must be measured per poster before it is defaulted or shipped; show the table, then ask which rule to build.
- Layout priority: on a movie page the poster is the hero. A 2:3 poster is 160×240 at full height; scores go in the 80 px side column. The user asked for the biggest poster possible.
- Text: the daemon draws digits and icons with a real font. Match the device's pixel look only if the user asks for it.
- Data labels: show what the user asked for (for example the release year). Confirm which year when a source shows several dates.
- When the user asks "is X better than Y?", answer with a short trade-off table (firmware work, layout changes, look, bytes per push, device storage) and one recommendation, then ask for the go-ahead.
- Mockups: write HTML under `.superpowers/brainstorm/`. That directory is gitignored in `mini_tv_claude_quota`; keep it out of commits.
