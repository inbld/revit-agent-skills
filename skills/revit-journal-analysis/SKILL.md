---
name: revit-journal-analysis
description: Read Autodesk Revit journal files (journal.NNNN.txt, crash-report copies) and give a short diagnosis of what happened in a Revit session and its likely cause - a crash, a hang, a slow open, sync or save, an add-in that failed or did nothing, cloud or link trouble, graphics or memory. Use when someone shares a Revit journal, asks why Revit crashed, froze or was slow, or asks which add-in or command caused a problem. Works from the plain file; no Revit, API, plugin or MCP needed.
---

# Revit journal analysis

A Revit journal records one Revit session: every command, add-in button, dialog, opened model, timed
operation and, if it came to that, the crash. This skill turns one journal into a short diagnosis:
**what happened, the likely cause, and what to check next.** Look for the cause, not a workaround.

Everything here works on the text of the file. The script in `scripts/journal_scan.py` is an optional
speed-up; without it, follow the method below by reading the file.

**Read journals; never run one.** A journal is also a replay script: opening it in Revit repeats the
session.

## 1. Get the right journal

Journals belong to a Revit **session and version**, not to a model. One file holds everything that
session did: local and cloud models, links, families.

| Where | What |
|---|---|
| `%LOCALAPPDATA%\Autodesk\Revit\Autodesk Revit 2026\Journals` | session journals, one folder per Revit year (change the year). `journal.0212.txt` = one session; the number grows by one per session. The newest file by modified time is the current or last session |
| `%LOCALAPPDATA%\Autodesk\CER` | crash reports. `CER\<long id>\<n>\` = one crash report. Holds a copy of the crashed session's journal: `journal.NNNN.txt`, `...copy.txt`, `...abbrev` (start and end kept, middle cut at `File abbreviated.`) or the same zipped as `...extra.zip`. **Best source for a crash** |

- In the Journals folder, `journal.NNNN.txt.copy.txt`, `.abbrev` or `journal.NNNN.0001.dmp` next to a
  journal mean that session crashed. `journal.NNNN.worker1.log` is a background worker: rarely needed.
- `.dmp` files are memory dumps for Autodesk; they are not readable as text. Skip `dmpuserinfo.xml`
  (it holds the user's e-mail) and the other reporter files.
- A batch or automation tool that starts Revit may write the journal into its own (often temporary)
  folder. Ask the tool where.
- Not a journal folder: the cloud model cache (`CollaborationCache`, set in `Revit.ini`). Never send it
  and never delete it as part of this work.

**If you cannot read the user's disk**, ask them to paste the folder text above into the Windows
Explorer address bar, press Enter, sort by "Date modified", and attach:
- for a crash: the newest folder in `CER`, the numbered folder inside it, its `journal...` file (if it
  has none, the session journal from the same time);
- otherwise: the `journal.NNNN.txt` whose time matches the problem.

Other ways to get the file, if you have them: a local shell or file tool, or an MCP tool that reads
journals (for example inbld MCP's `journal_tail`). None is required.

**Tell the user before they send it:** a journal holds their user name, computer name, file paths,
project and model names and the add-ins they use.

**Pick the session:** the right Revit year, then the journal whose time span covers the problem (it
starts at `started recording journal file`; times are the computer's local time), then the one that
opened the model in question.

## 2. Line shapes

| Line | Meaning |
|---|---|
| `'C 07-Dec-2026 09:14:02.118;  started recording journal file` | timestamped note. `'E` = a user/UI event follows; `'H` = a recorded data entry follows |
| `' 0:< some message` | untimed message. The number is a nesting level, **not a severity** |
| `'  12.345678   1:<<<label` | timed span: `label` took 12.3 s |
| `'  48.200713!!!!!! 2:!!!BIG_GAP label` | same, flagged long by Revit (1 s or more) |
| `Jrn.Command "Ribbon"  , "Create a wall , ID_OBJECTS_WALL"` | a command; the source is `Ribbon`, `KeyboardShortcut`, `AccelKey`, `Internal`, `ProjectBrowser`, ... |
| `Jrn.RibbonEvent "Execute external command:...%ExampleTools%Model%CheckRooms%...:ExampleTools.Commands.CheckRooms"` | an **add-in button**; the text after the last `:` is the add-in's command class |
| `'  0.138421   1:<<<API External Command Time` | the add-in command above returned after 0.14 s |
| `' 0:< TaskDialog "..."` then `'Id : TaskDialog_...` then `Jrn.Data "TaskDialogResult" , "...", "OK"` | a dialog, its id, the button pressed |
| `Jrn.Data "Transaction Successful" , "Wall"` | a completed change to the model |
| `ModelPath Created: Is server path = True, ... Path = "CLD://..."` | a model path Revit worked with (`CLD://` or `cld:\` = cloud; a drive or network path = local or file server): an open or a link. Dozens at once at start-up with no open command are probably the Home screen's recent-models list (seen once, not confirmed) |
| `[Jrn.BasicFileInfo] Rvt.Attr.Worksharing: Cloud Central ... RevitBuildVersion: Autodesk Revit 2024` | model kind (`Cloud Central`, `File-Based Central`, `File-Based Local`, `Not enabled`, ...) and the version that last saved it; an older version means it is upgraded on open |
| `Delta VM: ... RAM: Avail -37 -> 19774 MB` / `GUI Resource Usage GDI: Avail 8519, Used 1481` | free physical memory; drawing handles (limit 10000 per process) |

Lines starting with `'` are Revit's trace; lines without it are the replay script, often continued over
several lines ending in ` _`. Non-Latin characters in names often show as `?`.

The **header** (first ~100 lines) gives `Build:` and `Release:` (patch level matters), `Username`,
`Rvt.Attr.ParentProcess:` (`explorer.exe` = a person started Revit; another exe = a batch or
automation tool), licence mode, graphics (`DX Device:`), and the add-ins: `[Jrn.AddInManifest]` lines
(found), `Starting External Application: <Name>, Class: ..., Vendor : <ID>(...)` (started; vendor
`ADSK` = Autodesk's own) and `[Jrn.DisabledUserAddIn] Rvt.Attr.AddInName: <Name>` (turned off by the
user). These lines can come in any order. `Registering <Event> event by application <Name>` shows
which add-ins hook events such as `Idling` or `DocumentOpened`.

## 3. Method

A journal can be many MB. Do not read it top to bottom. In this order:

1. **The end** (last ~200 lines). How did the session end?
   - `finished recording journal file` (usually after `ID_APP_EXIT`): normal exit.
   - `program terminated` after a fatal-error dialog: a crash Revit caught (section 4.1).
   - The file just stops (often at `unhandledExceptionFilter is executed in a non-main thread`): a hard
     crash, a killed process or a power loss - or, if it is the newest journal and Revit is still open,
     a session still running. A crash-report copy (`CER`) may hold more lines; read both. No exception
     code is written; the last timestamped event and the block after it show what Revit was doing
     (for example a list of printer properties means it was reading the printers). That is where it
     died, not yet why: say so.
2. **The header** (first ~100 lines): version, build, who started Revit, add-ins, graphics.
3. **Search for the signals** in section 4, starting with the ones that match the complaint.
4. **Walk back from the problem** in time: the last commands and add-in buttons, dialogs, long spans,
   errors in the minutes before it.
5. **Separate cause from noise** (section 5). A fault that repeats all session long is rarely the cause
   of one crash at the end.
6. **Write the diagnosis** (section 7), quoting only redacted lines (section 6).

## 4. Signals

### 4.1 Crash

```
' 0:< ANTECEDENT:
'editor ArrowEditor
' 0:< Exception occurred
'C 07-Dec-2026 15:22:10.507;   0:< ExceptionCode=0xe0434352 ExceptionFlags=0x00000081 ...
'C 07-Dec-2026 15:22:10.507;  captureTryCrash 0xc0000005
' 2:< SLOG $1a2b3c4d 2026-12-07 15:22:10.540 >Crash
' 0:< TaskDialog "Revit has experienced a fatal error and cannot continue. "
'C 07-Dec-2026 15:22:18.002;  program terminated
```

| `ExceptionCode=` | Kind of fault |
|---|---|
| `0xe0434352` | unhandled **.NET exception**: usually an add-in, or a managed part of Revit |
| `0xc0000005` | access violation in native code: Revit, a native library, a graphics driver |
| `0xe06d7363` | unhandled **C++ exception** in native code |

Take the code from the `ExceptionCode=` line. `ANTECEDENT:` + `'editor <Name>` names the editor that
was active (`ArrowEditor` = ordinary selection). `Expect a soft crash after this warning.` sometimes
comes just before.

### 4.2 Which add-in or command ran before a crash or hang

Walk back from the end:
1. The last `Jrn.RibbonEvent "Execute external command:...:<Namespace.Class>"` or `Jrn.Command` names
   the last thing the user started.
2. If no `API External Command Time` follows that add-in button, **the command never returned**: it
   hung or crashed inside the add-in. That is the prime suspect.
3. If it returned, but the crash came soon after with no other user action, it is still the first
   suspect (it may have left a window or background task running).
4. With no user action at all before the fault, suspect add-ins that registered `Idling` or document
   events (section 2, header).

A batch run can crash with nothing in the journal; then the last model or command named is the lead.

### 4.3 Add-in errors that show no dialog

Revit swallows exceptions thrown in add-in event handlers, `ExternalEvent` callbacks and `Idling`. The
journal is the only record ("the button did nothing"):

```
' 3:< API_ERROR {  System.NullReferenceException exception(Object reference not set to an instance of an object.) was thrown from a handler of Autodesk.Revit.Proxy.DB.Events.DocumentOpenedEventArgsProxy event. The API event handler was registered by application ExampleTools (1b2c3d4e-...). }
```

It names the exception, the event and the add-in. A long message can wrap onto the next line.

### 4.4 Add-in did not load

- `DBG_WARN: The addin file -ExampleTools.addin- in all user folder is duplicated.`: installed twice. A
  real fault, easy to fix.
- An add-in in a `[Jrn.AddInManifest]` line (type `ExternalApplication`) with no `Starting External
  Application: <Name>` after it did not start; look for an exception line between the two.
- `FileNotFoundException`, `FileLoadException`, `MissingMethodException`, `TypeLoadException` naming an
  add-in's assembly.
- `Assembly version conflict ...` / `Addin's module ... conflicts ...` lines are **usually noise**
  (thousands per journal from add-ins that work fine). They matter only when the same add-in then fails
  as above.

### 4.5 Slow open, regeneration, save, sync

Search for `BIG_GAP`, then compare the timed spans by length:

| Span label | Time spent on |
|---|---|
| `openFromModelPath`, `handWrittenOpenDocumentFile`, `[Cloud]openOntoDesktop`, `postLoadDocument` | opening a model |
| `loadLinkedDocuments`, `reloadLinkedInstances [i/n]` | loading links (often most of a slow open) |
| `LoadFromStorage`, `loadSerialize`, `TrustedUtility::readStreams` | reading the file |
| `ADocumentUpgrade::docUpgrade` | upgrading a file saved by an older version |
| `PERF;MISC;regenerating`, `EndOrAbortUndoTransaction()` | regeneration after a change |
| `PERF;MISC;drawing`, `updateGReps` | redraw |
| `ModelStorer::storeDocument()`, `storeStreams()`, `TrustedUtility::saveToStorage` | saving |
| `TWC get lock`, `transactWithCentral`, `acquirePermissionsLocks` | talking to the central model (worksharing) |
| `API External Command Time` | an add-in command |
| `wait for ForgeUnitsAdapter::configureFolders` | start-up; 2 to 8 s is normal |

Spans nest: an open contains its link loading. Find the **innermost** long span; that is where the time
went. Scale seen on one workstation: a large cloud model with links opened in up to about 11 minutes,
regeneration up to 45 s, a save up to 66 s. These are not limits.

*Not confirmed:* the exact `Jrn.Command` lines for Synchronize with Central and Reload Latest. Search
for `Central`, `Synchroniz` and `Reload` near the time of the problem and read what is there; do not
assume a line format.

### 4.6 Cloud, network and links

```
' 0:< Operation - PatientOperationRetryAlgo.retryMethod: SessionToken: User's Name jdoe, User's Machine Name WS-01, ...
'C 07-Dec-2026 11:02:13.401;   0:< End processing HTTP request after 281.5675ms - 200
'Rvt.Attr.CollectException: {"message":"Request failed with status code 403", ...}
' 0:< File not found exception: cld://US/{...}Example Project/{...}Tower-A.rvt
```

- `PatientOperationRetryAlgo`: a cloud operation retried. A few are normal; long runs around a slow or
  failed open or sync point to the network, the service or access rights.
- `HTTP request after N ms - <status>`: 200 = fine; 401/403 = no rights or an expired sign-in;
  5xx = the service. Long waits (tens of seconds each) add up.
- `File not found exception: cld://...` or a path: a model or link could not be reached (moved,
  deleted, no rights, not downloaded). It repeats once per attempt. Match it to the `ModelPath Created`
  line of the same model to see which link it is and when Revit started on it.
- *Not confirmed:* the wording of a network timeout. Search for `timed out` and `Timeout` and read what
  is there.

### 4.7 Graphics

`DX Device: DirectX 11, WARP` means Windows' software renderer. Normal for batch, remote or background
sessions; in a normal session (`ParentProcess: explorer.exe`) on a computer with a graphics card it
means the card or its driver was not used.

### 4.8 Memory

- `RAM: Avail` in the `Delta VM` lines falling towards zero before the problem: the computer ran out
  of memory.
- `GDI ... Used` climbing towards 10000: Revit's UI breaks near that limit.
- *Not confirmed:* the text of Revit's low-memory warning. Search for `memory` near the problem.

## 5. Noise

Skip, or only count:
- `Delta VM` and `GUI Resource Usage` lines (only their trend near the problem matters);
- `Assembly version conflict` and `Addin's module ... conflicts` lines;
- `API_SUCCESS { Registering ... }` lines, except as a list of who hooks which event;
- `[Jrn.AddInManifest]` lines of Autodesk's own add-ins; `DBG_INFO` lines;
- mouse, wheel, key, `ProjToPage`, `WindowSize`, `GlobalToProj`, `[Jrn.Tooltip]` lines;
- `ContentCatalog [EXCEPTION]`, `DEBUG: RIA:`, `TaggedInLinkRehosting`, `Third Party Updater ... registered`;
- the same `API_ERROR` from the same add-in repeated all session: a real fault for that add-in's
  developer, rarely the user's problem. Report it once, with its count, as a separate finding.

## 6. Redact before quoting

Never quote a journal line back unchanged. Before quoting, replace:
- the Revit user name (`Jrn.Directive "Username"`, `User's Name ...`) with `<user>`;
- the computer name (`User's Machine Name ...`) with `<machine>`;
- drive, network and cloud paths (`C:\...`, `\\server\...`, `CLD://...`, `Autodesk Docs://...`) with
  `<path>`, keeping only what the finding needs;
- project and model names with neutral aliases (`model-1.rvt`, `model-2.rvt`, ...), the same alias for
  the same model every time, so the diagnosis can still say which model;
- e-mail addresses with `<email>`.

Add-in names, command ids, dialog ids, exception types and times may stay: they carry the diagnosis.
An in-house add-in's name can itself be private; ask if unsure. Quote only the few lines that carry the
finding.

## 7. The diagnosis

Short. In this shape:

```
What happened: <one or two sentences: session, version, how it ended, when>
Likely cause:  <the add-in / command / link / setting, and the evidence line(s), redacted>
Also seen:     <separate real faults, each once with its count - or "nothing else">
Check next:    <1-3 concrete checks that would confirm or fix the cause>
Confidence:    <high / medium / low, and what would raise it>
```

- Name the cause by what the journal shows: the add-in and its command class, the command id, the
  link, the span and its seconds, the HTTP status.
- Say what is not known. A journal shows what Revit did, not why an add-in's code failed: for that, the
  add-in's developer needs the exception line and the steps.
- Do not suggest deleting caches, reinstalling Revit or disabling all add-ins unless the evidence points
  there.

## 8. Optional: the script

`scripts/journal_scan.py` does sections 3 to 6 mechanically: it prints the session facts, the leads,
last commands, crash markers, API errors, longest spans, dialogs, cloud and memory figures, with names
and paths masked (model names become `model-1.rvt`, ... in the order the journal opened them; families
`family-1.rfa`, templates `template-1.rte`).
Python 3.8+, standard library only:

```
python -I scripts/journal_scan.py <journal file | Journals or CER folder | .zip>
```

Given a folder it lists the journals and scans the newest. `--no-redact` shows real names, for the
user's own screen only. Its leads are pointers, not the diagnosis: check each against the lines it
cites, then write section 7 yourself.

## 9. Sharing a journal

To send a journal to someone (a forum, Autodesk support, IT, an add-in's developer, an issue here),
send a masked copy, never the original:

```
python -I scripts/journal_scan.py <journal> --mask [--words=<code>,<code>]
```

It writes `<journal>.masked.txt` and leaves the original as it is. It prints what it masked and what may
still be a name: document, view and sheet names, non-Latin words, and `??` runs (Revit writes non-Latin
names as `?`). Show that list to the user, ask which words are private (project or client codes) and run
again with `--words`. The user reads the copy and decides; the tool does not promise a clean copy.

Without Python, mask by hand as in section 6, whole words only, plus: machine names on
`found for host <name>: <ip>` lines (name and IP), `x-ads-ctx-user=<id>` (the account id), every path
(also `..\`, `Cloud Models://`, `BIM 360://`), project folders and project codes from model names.
Keep add-in names, command ids, exception text, times and version numbers.

## 10. Feedback

If the diagnosis turned out wrong, missed something, or the user has an idea for this skill, offer to
open an issue at https://github.com/inbld/revit-agent-skills/issues. Show the user the text first and
open it only if they agree.

- Write: what was asked, your diagnosis, what was wrong or missing, and the few lines that matter,
  redacted (section 6).
- Never attach or paste the original journal. A masked copy (section 9) only after the user has read
  it. No names of people, computers, companies or projects.
- If `gh` is installed and signed in: `gh issue create --repo inbld/revit-agent-skills --title "..."
  --body "..."`. Otherwise give the user the text and the link
  https://github.com/inbld/revit-agent-skills/issues/new (a GitHub account is needed).

## Samples

`samples/journal.0101.txt` and `samples/journal.0102.txt` are synthetic journals (made-up names and
ids, real line shapes) to try the method on.
