# Revit agent skills

Skills that teach AI agents to work with Autodesk Revit, published by inbld. Each skill is a folder
with a `SKILL.md` of plain instructions and, where it helps, a small script and synthetic sample
files. The skills work on ordinary files: no Revit add-in, plugin or server is needed. They are free
to use, copy and change under the MIT licence.

To install a skill, copy its folder from `skills/` into your agent's skills folder, for example
`~/.claude/skills/revit-journal-analysis/` for Claude Code, or upload the folder as a zip where your
agent accepts skills. An agent without skill support can read the skill's `SKILL.md` as instructions,
together with the files it should work on.

Skills:

- [`revit-journal-analysis`](skills/revit-journal-analysis/SKILL.md): reads a Revit journal file and
  gives a short diagnosis of a crash, a hang, a slow open, a failing add-in or a cloud link problem,
  with names and paths masked.
