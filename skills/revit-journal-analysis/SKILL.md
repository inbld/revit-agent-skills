---
name: revit-journal-analysis
description: Read Autodesk Revit journal files (journal.NNNN.txt, crash-report copies) and give a short diagnosis of what happened in a Revit session and its likely cause - a crash, a hang, a slow open, sync or save, an add-in that failed or did nothing, model corruption, cloud, file-server or link trouble, graphics, memory or disk. Use when someone shares a Revit journal, asks why Revit crashed, froze or was slow, or asks which add-in or command caused a problem. Works from the plain file; no Revit, API, plugin or MCP needed.
---

# Revit journal analysis

A Revit journal records one Revit session: every command, add-in button, dialog, opened model, timed
operation and, if it came to that, the crash. This skill turns one journal into a short diagnosis:
**what happened, the likely cause, and what to check next.** Look for the cause, not a workaround.

Everything here works on the text of the file. The script in `scripts/journal_scan.py` is an optional
speed-up; without it, follow the method below by reading the file. The analysis always runs on the
original journal, with its real names and paths. `templates/report.html` is an optional HTML form of
the diagnosis (section 7).

**Read journals; never run one.** A journal is also a replay script: opening it in Revit repeats the
session.

**Where this comes from.** Autodesk publishes no journal format and does not support any use of
journal files [S8]. The line shapes below come from our own journals (155 sessions, Revit 2022-2027,
one workstation) and from Autodesk's support articles. Strings marked **(doc)** are quoted from
Autodesk's documentation and were **not seen in our journals**: match them as text; the line around
them may look different.

## 1. Get the right journal

Journals belong to a Revit **session and version**, not to a model. One file holds everything that
session did: local and cloud models, links, families.

| Where | What |
|---|---|
| `%LOCALAPPDATA%\Autodesk\Revit\Autodesk Revit 2026\Journals` | session journals, one folder per Revit year (change the year). `journal.0212.txt` = one session; the number grows by one per session. The newest file by modified time is the current or last session |
| `%LOCALAPPDATA%\Autodesk\CER` | crash reports. `CER\<long id>\<n>\` = one crash report. Holds a copy of the crashed session's journal: `journal.NNNN.txt`, `...copy.txt`, `...abbrev` (start and end kept, middle cut at `File abbreviated.`) or the same zipped as `...extra.zip`. **Best source for a crash**. Autodesk publishes nothing on this folder; this row is from our own crash reports |

Other files in the Journals folder [S3]:
- `journal.NNNN.0001.dmp` (a memory dump; dumps "can be created when the program crashes") or
  `journal.NNNN.txt.copy.txt` next to a journal: that session crashed. Dumps are for Autodesk, not
  readable as text. Skip `dmpuserinfo.xml` (it holds the user's e-mail) and the other reporter files.
- `.abbrev` is **not** a crash sign: Revit writes an abbreviated journal when "certain operations record
  a lot of entries".
- `journal.NNNN.worker1.log`: worker processes, used for multi-threaded regeneration and printing.
  Read them for print and view-regeneration crashes; otherwise rarely needed. `DUMP*.txt` also belong to
  crashes.
- Backup copies of families and non-workshared projects saved to a network location can sit here. They
  are models, not journals, and private: never send them.

**Journals may be gone.** Revit deletes old journals (Options, journal file cleanup; `Revit.ini`
`[Backups]` `JournalShelfCapacity` / `JournalShelfLife`, default 10 - Autodesk's pages disagree on
which key is the count and which the days) [S3]. Before collecting journals across a firm, raise it.

- A batch or automation tool that starts Revit may write the journal into its own (often temporary)
  folder. Ask the tool where.
- Not a journal folder: the cloud model cache (`CollaborationCache`, set in `Revit.ini`). Never send it
  and never delete it as part of this work.

**If you cannot read the user's disk**, ask them to paste the folder text above into the Windows
Explorer address bar, press Enter, sort by "Date modified", and attach:
- for a crash: the newest folder in `CER`, the numbered folder inside it, its `journal...` file (if it
  has none, the session journal from the same time);
- otherwise: the `journal.NNNN.txt` whose time matches the problem.

With a local file and terminal tool such as Desktop Commander
(https://github.com/wonderwhy-er/DesktopCommanderMCP), the agent finds and reads the journal on your PC
by itself. Not required, but recommended. An MCP tool that reads journals (for example inbld MCP's
`journal_tail`) is another way.

**Tell the user before they send it:** a journal holds their user name, computer name, file paths,
project and model names and the add-ins they use. The analysis reads it as it is. Only if they choose
not to share those names with an outside AI service can they send a masked copy instead (section 9);
the diagnosis then cannot see what was masked.

**Pick the session:** the right Revit year, then the journal whose time span covers the problem (it
starts at `started recording journal file`; times are the computer's local time), then the one that
opened the model in question.

## 2. Line shapes

| Line | Meaning |
|---|---|
| `'C 07-Dec-2026 09:14:02.118;  started recording journal file` | timestamped note. `'E` seems to precede a user/UI event and `'H` a recorded data entry (seen on one PC, not documented) |
| `' 0:< some message` | untimed message. The number looks like a nesting level, **not a severity** (seen on one PC, not documented) |
| `'  12.345678   1:<<<label` | timed span: `label` took 12.3 s |
| `'  48.200713!!!!!! 2:!!!BIG_GAP label` | same, flagged long by Revit (1 s or more) |
| `Jrn.Command "Ribbon"  , "Create a wall , ID_OBJECTS_WALL"` | a command; the source is `Ribbon`, `KeyboardShortcut`, `AccelKey`, `Internal`, `ProjectBrowser`, `StatusBar`, `SystemMenu`, `StartupPage`, `PrintPreviewUI`, ... |
| `' 0:< The above Jrn.Command comes from QAT with CommandId [ID_REVIT_FILE_SAVE]` | the command above was clicked on the Quick Access Toolbar |
| `Jrn.RibbonEvent "Execute external command:...%ExampleTools%Model%CheckRooms%...:ExampleTools.Commands.CheckRooms"` | an **add-in button**; the text after the last `:` is the add-in's command class |
| `'  0.138421   1:<<<API External Command Time` | the add-in command above returned after 0.14 s |
| `' 0:< TaskDialog "..."` then `'Id : TaskDialog_...` then `Jrn.Data "TaskDialogResult" , "...", "OK"` | a dialog, its id, the button pressed |
| `Jrn.Data "Transaction Successful" , "Wall"` | a completed change to the model |
| `ModelPath Created: Is server path = True, ... Path = "CLD://..."` | a model path Revit worked with (`CLD://` or `cld:\` = cloud; a drive or network path = local or file server): an open, a link - or the Home screen's recent-models list (section 4.7) |
| `[Jrn.BasicFileInfo] Rvt.Attr.Worksharing: Cloud Central ... RevitBuildVersion: Autodesk Revit 2024` | model kind (`Cloud Central`, `File-Based Central`, `File-Based Local`, `Not enabled`, ...) and the version that last saved it; an older version means it is upgraded on open |
| `' 0:< File was saved in Autodesk Revit 2024 (Build: ...)` | version and build that last saved the model being opened |
| `'  3.2   1:<<Load linked file: <path>` | time to load one link |
| `' 2:< SLOG $1a2b3c4d 2026-12-07 15:22:10.540 >STC` | worksharing log step (section 4.5) |
| `Jrn.ESSchemaOpenRoster` / `[Jrn.ESSchemaEvent] Rvt.Attr.ESSchemaEventConflicting: ...` | extensible-storage schemas; a conflict means two add-ins or versions wrote the same schema id differently (Autodesk names Revit 2024.3 schema conflicts as a cloud open failure [S14]) |
| `Delta VM: ... RAM: Avail -37 -> 19774 MB` / `GUI Resource Usage GDI: Avail 8519, Used 1481` | free physical memory; drawing handles (limit 10000 per process) |

Lines starting with `'` are Revit's trace; lines without it are the replay script, often continued over
several lines ending in ` _`. Non-Latin characters in names often show as `?`.

The **header** (first ~100 lines) gives `Build:` and `Release:` (patch level matters), `Username`,
`Rvt.Attr.ParentProcess:` (`explorer.exe` = a person started Revit; another exe = a batch or
automation tool; not in every version), licence mode, memory (`TotalVisibleMemorySize`,
`FreePhysicalMemory`), graphics (`DX Device:`, and a `Revit Graphics Information` / `VIDEO CARD
ENVIRONMENT` block with `Use Hardware: ON`, `DriverVersion :`, `DriverDate :`), and the add-ins:
`[Jrn.AddInManifest]` lines (found), `Starting External Application: <Name>, Class: ..., Vendor :
<ID>(...)` (started; vendor `ADSK` or `RPCA` = Autodesk's own) and `[Jrn.DisabledUserAddIn]
Rvt.Attr.AddInName: <Name>` (turned off by the user). These lines can come in any order. `Registering
<Event> event by application <Name>` shows which add-ins hook events such as `Idling` or
`DocumentOpened`.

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
3. **Search for the signals** in section 4, starting with the ones that match the complaint. Then
   match the lines near the problem against **Autodesk's own journal search list**,
   [Search_v8_b.xml](https://help.autodesk.com/sfdcarticles/attachments/Search_v8_b.xml) (270 strings,
   most with the support article that explains them), linked from Autodesk's article
   [How to read the journal file](https://www.autodesk.com/support/technical/article/caas/sfdcarticles/sfdcarticles/How-to-read-the-journal-file-Revit.html).
   Fetch it if you can; cite the matching article in the diagnosis. Do not copy the list anywhere.
   Some of its strings are also in healthy sessions (`FCDetectingTask Start detecting...`, `Model
   server state = "Not Applicable"`): a match is a lead; read the line around it.
4. **Walk back from the problem** in time: the last commands and add-in buttons, dialogs, long spans,
   errors in the minutes before it.
5. **Separate cause from noise** (section 5). A fault that repeats all session long is rarely the cause
   of one crash at the end.
6. **Write the diagnosis** (section 7), quoting the few lines that carry it (section 6).

**Many journals** (several users, several crashes): first list each journal's ending and its last
timestamped lines, group the journals that end the same way, and count the groups. Diagnose each group
once, the largest first: count the distinct crash conditions before fixing anything [S4].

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
| `0xe0434352` | unhandled **.NET exception**: usually an add-in, or a managed part of Revit; in Revit 2024 and earlier also a corrupt `user.config` [S5] |
| `0xc0000005` | access violation in native code: Revit, a native library, a graphics driver |
| `0xe06d7363` | unhandled **C++ exception** in native code |
| `0x80000003` | a breakpoint exception; Autodesk sees it before an "unrecoverable error", cause "has not been determined"; test with add-ins disabled [S6] |

Take the code from the `ExceptionCode=` line; Autodesk also writes `ExceptionCode = 0xe06d7363` with
spaces (doc). `ANTECEDENT:` + `'editor <Name>` names the editor that was active (`ArrowEditor` =
ordinary selection). `Expect a soft crash after this warning.` sometimes comes just before. A
`captureTryCrash` line in a session that goes on and ends normally is an exception Revit caught, not a
crash.

Drawing and graphics crashes [S2, S17]: `Exception in drawing thread: ExceptionCode=0xe06d7363` (doc),
`Unexpected structured EXCEPTION_ACCESS_VIOLATION` (doc), `System exception in
generateViewSpecificGRep` (doc), `GIncrementalDrawTask::executeInMainThread() called from unexpected
thread` (doc). Lines that only begin `generateViewSpecificGRep for ...` or `GIncrementalDrawTask exec=`
are ordinary timings.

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
`Can not subscribe to an event during execution of that event!` in such a line: Autodesk links it to
Revit closing on save [S2].

### 4.4 Add-in did not load

- `DBG_WARN: The addin file -ExampleTools.addin- in all user folder is duplicated.`: installed twice. A
  real fault, easy to fix.
- `DBG_WARN: Duplicated addin id` (doc): two add-ins share one id; Autodesk links it to unrecoverable
  errors [S2].
- `Collaborate.dll is not signed` (doc): the cloud collaboration module is damaged or replaced [S2].
- An add-in in a `[Jrn.AddInManifest]` line (type `ExternalApplication`) with no `Starting External
  Application: <Name>` after it did not start; look for an exception line between the two.
- `FileNotFoundException`, `FileLoadException`, `MissingMethodException`, `TypeLoadException` naming an
  add-in's assembly.
- `Assembly version conflict ...` / `Addin's module ... conflicts ...` lines are **usually noise**
  (thousands per journal from add-ins that work fine). They matter only when the same add-in then fails
  as above.

### 4.5 Slow open, regeneration, save, sync

Search for `BIG_GAP`, then compare the timed spans by length. Autodesk's own list flags spans of
**300 s or more** ("Excessive delay (over 5 minutes)") and **1000 s or more** ("over 16 minutes") [S2].

| Span label | Time spent on |
|---|---|
| `openFromModelPath`, `handWrittenOpenDocumentFile`, `[Cloud]openOntoDesktop`, `postLoadDocument` | opening a model |
| `loadLinkedDocuments`, `reloadLinkedInstances [i/n]`, `Load linked file:` | loading links (often most of a slow open) |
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

**Synchronize with Central** starts with `ID_FILE_SAVE_TO_MASTER` [S2]:
`Jrn.Command "Internal" , "Save the active project back to the Central Model , ID_FILE_SAVE_TO_MASTER"`
(doc), or `The above Jrn.Command comes from QAT with CommandId [ID_FILE_SAVE_TO_MASTER]` (doc) [S10];
its dialog is `Dialog_Revit_PartitionsSaveToMaster` (doc). Then the worksharing log (`SLOG`) steps:

| SLOG step | Meaning |
|---|---|
| `>STC` ... `<STC` | one sync, start to end: its length is the sync time |
| `>STC:Save`, `>STC:Save:Relinquish`, `>STC:STL` | saving to central, giving back borrowed elements, saving the local file |
| `>STC:RL`, `>STC:RL:Read` | Reload Latest inside the sync: other users' changes read in. `:DP` = changes being merged [S11] |
| `CentralModelManaer: central has a new version` (doc, spelled so) | another user synced first: Reload Latest starts over. Several `>STC:RL` in one sync = sync collisions [S11] |
| `RW busy` (doc) / `RW gaveUp` (doc) | the central was busy / the operation was abandoned |
| `>OpenLink` | a link being opened |

Not confirmed: a stand-alone **Reload Latest** command line (no public source and none in our
journals; Autodesk's list has `updateToLatestFromCentral` without saying what it is). Search for
`Reload` near the time and read what is there.

### 4.6 Model corruption

All (doc) [S2, S12]. Check next: audit the model, open from a backup, or make a new local; a corrupt
cloud model goes to Autodesk support.

| String | Meaning |
|---|---|
| `Rvt.Attr.ModelState: CorruptElemStream` | corrupt element stream; Autodesk: Revit 2019.2 and later, not repairable |
| `Data corruption in file` | corruption found while reading |
| `TaskDialog_Corrupt_Model_Detected_On_Synchronize_With_Central` | corruption found during sync |
| `verifyClass: unexpected runtime class` | an element of the wrong type in the file |
| `Missing ESSchema: GUID` | an extensible-storage schema the model refers to is missing |
| `mirrorId duplicate` | duplicated element ids |
| `Element -1 has an invalid partition` | sync stops at Reload Latest [S12] |
| `Model server state = "Model Corrupted"` | the cloud service marks the model corrupt (the same field reads `"Not Applicable"` in healthy sessions) |

`FCDetectingTask Start detecting...` is a routine check in healthy sessions, not a finding.

### 4.7 Cloud, network and links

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
- **Recent-models list noise.** At start-up, and while a batch tool runs, Revit walks its Home screen's
  recent-models list: dozens of `ModelPath Created` lines with no open command, and sometimes
  `File not found exception: <cloud path>` followed by `The given path's format is not supported.` or
  `The filename, directory name, or volume label syntax is incorrect.` (Revit tried the cloud path as a
  file path). These are **noise unless the user opened that model** in this session. Never make one the
  headline.

More cloud failures [S2, S13, S14, S15]:

| String | Meaning |
|---|---|
| `Failed to refresh cached central file` (doc), with `Internal Server Error` | a linked cloud model was deleted or is corrupt [S15] |
| `HttpRequestFailedException "403"` (doc) | open, sync or reload freezes on a 403 [S13] |
| `Response status code does not indicate success: 403 (Forbidden)` (doc) | no rights to the item |
| `GetHubs: Unable to get hubs` (doc) | cannot list the user's hubs: sign-in or network |
| `MD5 digest does not agree on upload after many retries` (doc) | an upload kept arriving damaged: network, proxy or antivirus |
| `Could not create SSL/TLS secure channel` (doc) | TLS blocked: proxy, firewall, Windows TLS settings; Autodesk also lists `FIPS` (Windows crypto policy) |
| `There was no endpoint listening at` (doc), `The remote name could not be resolved` (doc), `Retry Count: 0 . Caught exception:` (doc) | the service address was not reached: DNS, proxy, firewall [S10] |
| `SocketException: An existing connection was forcibly closed by the remote host` (doc) | the connection was cut |

No Autodesk source or journal of ours shows the words "timed out" for a cloud model. For file servers
and Revit Server see 4.8.

### 4.8 File server and Revit Server

For worksharing on a network share or Revit Server [S2, S7]:

| String | Meaning |
|---|---|
| `FileAccessSleep` | Revit waited for a file in use (seen in our journals as `FileAccessSleep <n>`) |
| `The Central Model is busy` (doc) | another user is syncing |
| `Failover` (doc) | Revit Server accelerator fault |
| `Reading entire permission file from server` (doc) | network or host trouble |
| `Encountered a sharing violation while accessing` (doc) | file permissions or antivirus |
| `IOException, Access to the path` (doc) | no rights on the share |
| `More data was expected, but EOF was reached.` (doc) | a file was cut short: network or disk |
| `EndpointNotFoundException: Could not connect to net.tcp://` (doc), `TCP error code 10060` (doc), `A connection attempt failed because the connected party did not properly respond after a period of time` (doc) | Revit Server not reached (port 808): the network timeout wording [S7] |

### 4.9 Graphics

- `DX Device: DirectX 11, WARP` means Windows' software renderer. Normal for batch, remote or
  background sessions; in a normal session (`ParentProcess: explorer.exe`) on a computer with a graphics
  card it means the card or its driver was not used.
- `Use Hardware: OFF` in the `Revit Graphics Information` block: hardware acceleration was off.
- `DriverVersion :` and `DriverDate :` give the graphics driver; an old driver is a lead for drawing
  crashes (section 4.1).

### 4.10 Memory and disk

- `RAM: Avail` in the `Delta VM` lines falling towards zero before the problem: the computer ran out
  of memory. The header's `TotalVisibleMemorySize` and `FreePhysicalMemory` give the start.
- `GDI ... Used` climbing towards 10000: Revit's UI breaks near that limit.
- Low-memory dialogs [S16]: "Insufficient Memory for Load" / "This computer does not have enough
  memory to open ..." and "Not Enough Memory to Save" / "This computer does not have enough memory to
  save ...". Not confirmed how they appear in a journal (probably as a `TaskDialog` line); search for
  `enough memory`.
- Disk full (doc) [S2]: `Insufficient disk space to create the temporary files that Revit needs`,
  `There is not enough space on the disk.`, `GetLastError returned 112`.

### 4.11 Dialogs that stop an action

(doc) [S2, S9]. These cancel one action; the session goes on.

| Dialog id | Meaning |
|---|---|
| `TaskDialog_Serious_Error_Occurred` | "serious error": the action was rolled back |
| `TaskDialog_Operation_Could_Not_Be_Completed` | "This operation could not be completed": read the lines just before it (cloud, links, sync) |
| `String_Revit_FileNotSaved` | a save failed |

## 5. Noise

Skip, or only count:
- `Delta VM` and `GUI Resource Usage` lines (only their trend near the problem matters);
- `Assembly version conflict` and `Addin's module ... conflicts` lines;
- `API_SUCCESS { Registering ... }` lines, except as a list of who hooks which event;
- `[Jrn.AddInManifest]` lines of Autodesk's own add-ins; `DBG_INFO` lines;
- mouse, wheel, key, `ProjToPage`, `WindowSize`, `GlobalToProj`, `[Jrn.Tooltip]` lines;
- `ContentCatalog [EXCEPTION]`, `DEBUG: RIA:`, `TaggedInLinkRehosting`, `Third Party Updater ... registered`;
- the recent-models list: `ModelPath Created` bursts and `File not found exception` + a path-format
  error for models the user did not open (section 4.7);
- routine timings: `FCDetectingTask`, `generateViewSpecificGRep for ...`, `GIncrementalDrawTask exec=`,
  `ModelServerState ... "Not Applicable"`;
- the same `API_ERROR` from the same add-in repeated all session: a real fault for that add-in's
  developer, rarely the user's problem. Report it once, with its count, as a separate finding.

## 6. Quoting lines

The diagnosis is for the user, about their own journal: quote the real lines, with their names and
paths. A path or a name is often the evidence itself (for example a path Revit rejected with `The given
path's format is not supported.`: its characters are the answer). Quote only the few lines that carry
the finding. Mask only when the text leaves the user (section 9).

## 7. The diagnosis

Lead with the answer. The reader should know from the first line whether anything is wrong.

1. **Verdict**, the first line of the answer, in bold, one of:
   - **Problem found:** [the finding in a few words]
   - **No problem found:** [for example "normal session, normal exit"]
   - **Can't tell from this journal:** [what is missing, for example "the file stops before the crash"]
2. **TL;DR**: one or two sentences: what went wrong (or that nothing did), the cause, the first thing
   to do.
3. **Sections**, as Markdown headings or bold labels:
   - **What happened**: session, version, how it ended, when.
   - **Likely cause**: the add-in / command / link / setting, and the evidence: the few journal lines
     that carry it (section 6), in a code block or a table of time, line and meaning.
   - **Also seen**: separate real faults, each once with its count, or "nothing else".
   - **Check next**: 1-3 concrete checks that would confirm or fix the cause.
   - **Confidence**: high / medium / low, and what would raise it.

This is the minimum, not a limit. Add sections, tables, a timeline or more detail whenever the case
needs it (several crashes, many journals, a long sync history), and give a simple case a short answer.

Form:
- Plain Markdown in the chat is the default; it works in every agent.
- Nothing before the verdict: no "I'll start by reading..." or other progress lines in the answer.
- Never put the whole answer in a code block. Only quoted journal lines go in code blocks.

**HTML report (optional).** When you can write or show a file (an agent with a file tool, Claude Code,
Claude artifacts, Cowork, ChatGPT canvas), or the user asks for a report to keep or send, also write
the diagnosis as one HTML file from `templates/report.html`. Fill its frame (verdict banner, TL;DR,
the sections above), add any further sections at its marked place, quote the lines as they are
(HTML-escaped), and keep it self-contained: no links to fonts, scripts or styles on the web. Save it
where the user asks, otherwise in the working folder (not in the Journals or CER folder), named after
the journal (`journal.0101.report.html` for `journal.0101.txt`). In the chat, still give the verdict
and the TL;DR, and say where the file is. The report is a file on the user's side: it quotes real
names and paths, so never publish it as a web page or share it anywhere unless the user asks. If the
user wants to share it outside, point them to section 9 (a masked journal) first.

Content:
- Name the cause by what the journal shows: the add-in and its command class, the command id, the
  link, the span and its seconds, the HTTP status. Cite the Autodesk article when a string matched one.
- If nothing failed, say so: a normal exit with only noise is a healthy session.
- Say what is not known. A journal shows what Revit did, not why an add-in's code failed: for that, the
  add-in's developer needs the exception line and the steps.
- Do not suggest deleting caches, reinstalling Revit or disabling all add-ins unless the evidence points
  there.

## 8. Optional: the scripts

Two separate scripts, both optional. Python 3.8+, standard library only.

### `journal_scan.py`: the analysis

Reads the journal and prints what it finds as it is, real names and paths included: no masking, no flag.

```
python -I scripts/journal_scan.py <journal file | Journals or CER folder | .zip>
```

It does sections 3 to 5 mechanically: the session facts, the leads, last commands, crash markers, API
errors, longest spans, sync times, dialogs, the documented strings it found (section 4), cloud,
graphics and memory figures. Given a folder it lists the journals and scans the newest. Its leads are
pointers, not the diagnosis: check each against the lines it cites, then write section 7 yourself. It
does not read Autodesk's search list (step 3).

### `journal_mask.py`: only to share a journal

A separate tool, used only when the user chooses to share a journal (a GitHub sample or issue, a forum,
Autodesk support, IT, an add-in vendor): never part of the analysis. See section 9.

## 9. Sharing a journal

Masking is only for sharing, never part of the analysis. Use it when the user wants to send a journal
to someone (a forum, Autodesk support, IT, an add-in's developer, an issue here), or chooses to hide
names from an outside AI service. Send a masked copy, never the original:

```
python -I scripts/journal_mask.py <journal> [--words=<code>,<code>]
```

It writes `<journal>.masked.txt` and leaves the original as it is. It prints what it masked and what may
still be a name: document, view and sheet names, non-Latin words, and `??` runs (Revit writes non-Latin
names as `?`). Show that list to the user, ask which words are private (project or client codes) and run
again with `--words`. The user reads the copy and decides; the tool does not promise a clean copy.

A masked copy hides whatever masking removed: a path's characters, a model's real name, a user or
computer name. Whoever reads it cannot diagnose a fault that lies in those. Diagnose on the original;
share the masked copy.

Without Python, mask by hand, whole words only, the same alias for the same thing every time:
- the Revit user name (`Jrn.Directive "Username"`, `User's Name ...`, `\Users\<name>`) with `<user>`;
- the computer name (`User's Machine Name ...`, `found for host <name>: <ip>`, name and IP) with
  `<machine>` and `<ip>`;
- every path (drive, network, `..\`, `CLD://`, `Cloud Models://`, `Autodesk Docs://`, `BIM 360://`)
  with `<local path>`, `<server path>` or `<cloud path>`, keeping the file name's alias;
- model, family and template names with `model-1.rvt`, `family-1.rfa`, `template-1.rte`, ...;
- project folders and project codes from model names with `<project>`;
- `x-ads-ctx-user=<id>` (the account id) with `<user-id>`, e-mail addresses with `<email>`.

Keep add-in names, command ids, dialog ids, exception text, times and version numbers. An in-house
add-in's name can itself be private; ask if unsure.

## 10. Feedback

If the diagnosis turned out wrong, missed something, or the user has an idea for this skill, offer to
open an issue at https://github.com/inbld/revit-agent-skills/issues. Show the user the text first and
open it only if they agree.

- Write: what was asked, your diagnosis, what was wrong or missing, and the few lines that matter,
  masked (section 9).
- Never attach or paste the original journal. A masked copy (section 9) only after the user has read
  it. No names of people, computers, companies or projects.
- If `gh` is installed and signed in: `gh issue create --repo inbld/revit-agent-skills --title "..."
  --body "..."`. Otherwise give the user the text and the link
  https://github.com/inbld/revit-agent-skills/issues/new (a GitHub account is needed).

## Sources

Autodesk support articles (`https://www.autodesk.com/support/technical/article/<name>`):
- [S1] `caas/sfdcarticles/sfdcarticles/How-to-read-the-journal-file-Revit.html` and its attachment
  [Search_v8_b.xml](https://help.autodesk.com/sfdcarticles/attachments/Search_v8_b.xml)
- [S2] Search_v8_b.xml itself: each (doc) string not given another source
- [S3] Revit help, journal files and journal cleanup:
  https://help.autodesk.com/cloudhelp/2014/ENU/Revit-LT/files/GUID-477C6854-2724-4B5D-8B95-9657B636C48D.htm
  and `Location-of-journal-files`
- [S4] `Revit-Troubleshooting-Crashes`
- [S5] `Revit-journal-records-ExceptionCode-0xe0434352`
- [S6] `Unrecoverable-error-when-launching-or-working-with-Revit`
- [S7] `This-operation-could-not-be-completed-Please-try-again-when-browsing-Revit-Server`
- [S8] The Building Coder, 2022: https://raw.githubusercontent.com/jeremytammik/tbc/gh-pages/a/2022_logging.html
- [S9] `Revit-serious-error`, `Revit-crashes-Not-project-specific`
- [S10] `Sync-with-central-failed-This-operation-could-not-be-completed-infrequently-received-when-syncing-from-Revit`
- [S11] `Collaboration-for-Revit-Slow-performance-when-more-users-in-a-model`
- [S12] `The-synchronization-process-stops-at-the-Reload-Latest-stage-for-the-specified-Revit-Cloud-Workshared-model`
- [S13] `Opening-syncing-and-reloading-latest-freeze-in-BIM-360-Revit-model`
- [S14] `Error-This-operation-could-not-be-completed-Please-try-again-when-opening-a-model-on-BIM-360-in-Revit`
- [S15] `C4R-error-when-opening-This-operation-could-not-be-completed-please-try-again`
- [S16] `This-computer-does-not-have-enough-memory-to-open-save-file-in-Revit`
- [S17] Revit 2023 help, fatal errors:
  https://help.autodesk.com/cloudhelp/2023/ENU/Revit-Troubleshooting/files/GUID-8945E2B0-2605-4F2F-B0BC-4A059D6B298D.htm

Line classes and SLOG terms also follow Journalysis (https://github.com/andydandy74/Journalysis, MIT).

## Samples

`samples/journal.0101.txt` and `samples/journal.0102.txt` are synthetic journals (made-up names and
ids, real line shapes) to try the method on.
