# Revit agent skills

Skills that teach AI agents to work with Autodesk Revit, published by inbld. Each skill is a folder
with a `SKILL.md` of plain instructions and, where it helps, a small script and synthetic sample
files. The skills work on ordinary files: no Revit add-in, plugin or server is needed. They are free
to use, copy and change under the MIT licence.

## Install

### Claude

Paste this to Claude and it installs the skill for you:

```text
Install the skill "revit-journal-analysis" from https://github.com/inbld/revit-agent-skills
(the folder skills/revit-journal-analysis). Copy the whole folder as it is.
- If you can write to my computer (Claude Code): put it in ~/.claude/skills/revit-journal-analysis/
  and check that SKILL.md, scripts/ and samples/ are there.
- If you cannot (Claude app, Cowork): make me a zip with the revit-journal-analysis folder at its
  root and tell me where to upload it.
```

By hand: download this repo (Code > Download ZIP), then

- **Claude Code**: copy `skills/revit-journal-analysis` into `~/.claude/skills/` (Windows:
  `%USERPROFILE%\.claude\skills\`). If it does not show up, run `/reload-skills`.
- **Claude apps and Cowork**: zip the `revit-journal-analysis` folder (the folder at the zip's root)
  and upload it in **Customize > Skills**, with code execution on. Cowork uses the same skills.

### Other agents

ChatGPT, Gemini, Grok and others: attach `SKILL.md` and the journal to the chat and ask your
question. If the agent runs Python, attach `scripts/journal_scan.py` too.

### Optional: let the agent read your files

With a local file and terminal tool such as
[Desktop Commander](https://github.com/wonderwhy-er/DesktopCommanderMCP), the agent finds and reads
the journal on your PC by itself. Not required, but recommended.

## Feedback

Wrong diagnosis, something missed, or an idea?
[Open an issue](https://github.com/inbld/revit-agent-skills/issues/new/choose) (needs a
[GitHub account](https://github.com/signup)). Or ask your agent to report it: it writes the summary
and opens the issue with `gh issue create`, or gives you the text to paste.

Never attach the original journal. Send the diagnosis and the few lines that matter, or a masked copy
you have read (the skill makes one, see "Sharing a journal" in its SKILL.md). Masked journals of real
problems are welcome as examples.

## Skills

- [`revit-journal-analysis`](skills/revit-journal-analysis/SKILL.md): reads a Revit journal file and
  gives a short diagnosis of a crash, a hang, a slow open, a failing add-in or a cloud link problem.
  It can also write the diagnosis as a self-contained HTML report to keep or send.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/report-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="docs/report-light.png">
  <img alt="An HTML report of a slow model open: a red Problem found banner, a TL;DR, and the first sections" src="docs/report-light.png" width="720">
</picture>

Example reports from the synthetic sample journals, to download and open in a browser:
[crash](skills/revit-journal-analysis/examples/journal.0101.report.html) and
[slow open](skills/revit-journal-analysis/examples/journal.0102.report.html).
