"""Scan a Revit journal and print the facts a diagnosis needs.

Optional helper for the revit-journal-analysis skill. Standard library only, no install.

    python -I journal_scan.py <journal file | Journals or CER folder | .zip>

A folder: the journals in it are listed and the newest one is scanned.
"""
import heapq
import re
import sys
import zipfile
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

TS = re.compile(r"^'[CEH] (\d{2}-[A-Za-z]{3}-\d{4} \d{2}:\d{2}:\d{2})\.\d+;\s*(.*)$")
SPAN = re.compile(r"^'\s+(\d+\.\d+)(!*)\s+\d+:(?:<+|!!!BIG_GAP)\s*;?(.*)$")
EXCEPTION_CODES = {
    "0xe0434352": "unhandled .NET exception (usually an add-in or a managed part of Revit; "
                  "in Revit 2024 and earlier also a corrupt user.config)",
    "0xc0000005": "access violation in native code (Revit, a native library or a graphics driver)",
    "0xe06d7363": "unhandled C++ exception in native code",
    "0x80000003": "breakpoint exception; Autodesk sees it before an unrecoverable error, cause not determined",
}
# Plain strings from Autodesk's journal search list and support articles (see SKILL.md section 4).
SIGNATURES = [
    ("corruption", "CorruptElemStream", "corrupt element stream; Autodesk: not repairable"),
    ("corruption", "Data corruption in file", "corruption found while reading"),
    ("corruption", "TaskDialog_Corrupt_Model_Detected_On_Synchronize_With_Central", "corruption found during sync"),
    ("corruption", "verifyClass: unexpected runtime class", "an element of the wrong type in the file"),
    ("corruption", "Missing ESSchema", "a schema the model refers to is missing"),
    ("corruption", "mirrorId duplicate", "duplicated element ids"),
    ("corruption", "has an invalid partition", "sync stops at Reload Latest"),
    ("corruption", 'Model server state = "Model Corrupted"', "the cloud service marks the model corrupt"),
    ("disk", "Insufficient disk space to create the temporary files that Revit needs", "disk full"),
    ("disk", "There is not enough space on the disk.", "disk full"),
    ("disk", "GetLastError returned 112", "disk full (Windows error 112)"),
    ("memory", "Insufficient Memory for Load", "Revit's low-memory dialog on open"),
    ("memory", "Not Enough Memory to Save", "Revit's low-memory dialog on save"),
    ("memory", "does not have enough memory to", "Revit's low-memory dialog"),
    ("crash", "Exception in drawing thread", "crash in the drawing thread: graphics"),
    ("crash", "Unexpected structured EXCEPTION_ACCESS_VIOLATION", "access violation"),
    ("crash", "System exception in generateViewSpecificGRep", "fault while drawing a view"),
    ("crash", "GIncrementalDrawTask::executeInMainThread() called from unexpected thread", "drawing fault"),
    ("dialog", "TaskDialog_Serious_Error_Occurred", "serious error: an action was rolled back"),
    ("dialog", "TaskDialog_Operation_Could_Not_Be_Completed", "an operation could not be completed: read the lines before it"),
    ("dialog", "String_Revit_FileNotSaved", "a save failed"),
    ("add-in", "Duplicated addin id", "two add-ins share one id"),
    ("add-in", "Collaborate.dll is not signed", "the cloud collaboration module is damaged or replaced"),
    ("worksharing", "RW busy", "the central model was busy"),
    ("worksharing", "RW gaveUp", "a worksharing operation was abandoned"),
    ("worksharing", "central has a new version", "another user synced first; Reload Latest starts over"),
    ("file server", "FileAccessSleep", "Revit waited for a file in use"),
    ("file server", "The Central Model is busy", "another user is syncing"),
    ("file server", "Reading entire permission file from server", "network or host trouble"),
    ("file server", "Encountered a sharing violation while accessing", "file permissions or antivirus"),
    ("file server", "IOException, Access to the path", "no rights on the share"),
    ("file server", "More data was expected, but EOF was reached.", "a file was cut short: network or disk"),
    ("file server", "Could not connect to net.tcp://", "Revit Server not reached (port 808)"),
    ("file server", "TCP error code 10060", "network timeout"),
    ("cloud", "Failed to refresh cached central file", "a linked cloud model was deleted or is corrupt"),
    ("cloud", "HttpRequestFailedException", "a cloud request failed: see its status"),
    ("cloud", "Response status code does not indicate success: 403 (Forbidden)", "no rights to the item"),
    ("cloud", "GetHubs: Unable to get hubs", "cannot list the hubs: sign-in or network"),
    ("cloud", "MD5 digest does not agree on upload after many retries", "uploads arrive damaged: network, proxy, antivirus"),
    ("cloud", "Could not create SSL/TLS secure channel", "TLS blocked: proxy, firewall or Windows settings"),
    ("cloud", "There was no endpoint listening at", "the service was not reached"),
    ("cloud", "The remote name could not be resolved", "DNS: the service name was not found"),
    ("cloud", "An existing connection was forcibly closed by the remote host", "the connection was cut"),
]
SPAN_KIND = [
    ("open", ("openFromModelPath", "handWrittenOpenDocumentFile", "openOntoDesktop", "postLoadDocument")),
    ("links", ("loadLinkedDocuments", "reloadLinkedInstances")),
    ("read file", ("LoadFromStorage", "loadSerialize", "readStreams")),
    ("upgrade", ("docUpgrade",)),
    ("regenerate", ("regenerating", "EndOrAbortUndoTransaction")),
    ("redraw", ("PERF;MISC;drawing", "updateGReps")),
    ("save", ("storeDocument", "storeStreams", "saveToStorage")),
    ("worksharing", ("TWC get lock", "transactWithCentral", "acquirePermissionsLocks")),
    ("add-in command", ("API External Command Time",)),
    ("start-up", ("configureFolders",)),
]
LOAD_ERRORS = ("FileNotFoundException", "FileLoadException", "MissingMethodException",
               "TypeLoadException", "BadImageFormatException")


def span_kind(label):
    for kind, keys in SPAN_KIND:
        if any(k in label for k in keys):
            return kind
    return "other"


def read_text(path):
    if path.suffix.lower() == ".zip":
        with zipfile.ZipFile(path) as z:
            names = [n for n in z.namelist() if "journal" in n.lower()] or z.namelist()
            data = z.read(names[0])
    else:
        data = path.read_bytes()
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16")
    return data.decode("utf-8", errors="replace")


def scan(lines):
    r = {
        "build": "", "release": "", "version": "", "parent": "", "licence": "",
        "start": None, "last": None, "ending": "stops", "last_line": "",
        "models": {}, "manifests": {}, "started": {}, "disabled": [], "last_event": "", "duplicated": [], "load_errors": [],
        "asm_conflicts": 0, "commands": [], "handler_errors": defaultdict(list),
        "other_api_errors": Counter(), "crash": [], "crash_ts": None, "antecedent": "",
        "spans": [], "big_gaps": 0, "dialogs": [], "transactions": [], "dx": set(),
        "retries": 0, "http": Counter(), "http_bad": [], "not_found": Counter(),
        "timeouts": [], "ram_min": None, "gdi_max": None, "lowmem": [], "reload_lines": [],
        "signatures": {}, "syncs": [], "recent_noise": Counter(), "gfx": {},
    }
    sync = None  # [start, reload-latest count] of the sync in progress
    ts = None
    pending = None  # add-in command started and not yet returned
    prev = ""
    script = ""
    for raw in lines:
        s = raw.strip()
        if not s:
            continue
        r["last_line"] = s
        # Script statements may continue over several lines ending in " _".
        if not s.startswith("'"):
            script += " " + s
            if s.endswith("_"):
                continue
            stmt, script = script.strip(), ""
            m = re.match(r'Jrn\.Command "(\w+)"\s*,\s*"(.*?)"\s*$', stmt)
            if m:
                r["commands"].append([ts, m.group(1), m.group(2), None])
            m = re.match(r'Jrn\.RibbonEvent "Execute external command:(.*)"', stmt)
            if m:
                cls = m.group(1).rsplit(":", 1)[-1]
                pending = [ts, "Add-in button", cls, "never returned"]
                r["commands"].append(pending)
            m = re.match(r'Jrn\.Directive "Version"\s*,\s*"(.*?)"', stmt)
            if m:
                r["version"] = m.group(1)
            m = re.search(r'"TaskDialogResult"\s*,\s*"(.*?)"\s*,\s*_?\s*"(.*?)"', stmt)
            if m and r["dialogs"]:
                r["dialogs"][-1][2] = m.group(2)
            m = re.search(r'"Transaction Successful"\s*,\s*"(.*?)"', stmt)
            if m:
                r["transactions"].append((ts, m.group(1)))
            if re.search(r"(?i)reload ?latest|updateToLatestFromCentral", stmt):
                r["reload_lines"].append((ts, stmt))
            continue

        m = TS.match(s)
        if m:
            ts = datetime.strptime(m.group(1), "%d-%b-%Y %H:%M:%S")
            r["last_event"] = s
            r["start"] = r["start"] or ts
            r["last"] = ts
        m = SPAN.match(s)
        if m:
            secs, label = float(m.group(1)), m.group(3).strip()
            r["spans"].append((secs, label, ts))
            r["big_gaps"] += "BIG_GAP" in s
            if label.startswith("API External Command Time") and pending:
                pending[3] = f"returned in {secs:.2f} s"
                pending = None
        if "finished recording journal file" in s:
            r["ending"] = "normal"
        elif "program terminated" in s:
            r["ending"] = "caught crash"
        if s.startswith("' Build:"):
            r["build"] = s.split(":", 1)[1].strip()
        elif s.startswith("' Release:"):
            r["release"] = s.split(":", 1)[1].strip()
        if m := re.search(r"ParentProcess: (\S+)", s):
            r["parent"] = m.group(1)
        if m := re.search(r"License mode: (.*)", s):
            r["licence"] = m.group(1)
        if "ModelPath Created:" in s:
            model = r["models"].setdefault(s.split("Path = ", 1)[-1].strip('"'), [ts, 0, ""])
            model[1] += 1
        if m := re.search(r"Rvt\.Attr\.Worksharing: (.+?) Rvt\.Attr\..*?RevitBuildVersion: Autodesk Revit (\d{4})", s):
            if r["models"]:
                model[2] = f"{m.group(1)}, saved by Revit {m.group(2)}"
        if m := re.search(r"AddInType: (\S+) Rvt\.Attr\.AddInName: (.+?) Rvt\.Attr", s):
            r["manifests"][m.group(2)] = m.group(1)
        if m := re.search(r"Starting External (?:DB )?Application: ([^,]+),.*?Vendor ?: ?([\w.-]*)", s):
            r["started"][m.group(1).strip()] = m.group(2).strip()
        if m := re.search(r"DisabledUserAddIn\] Rvt\.Attr\.AddInName: (.+?) Rvt\.Attr", s):
            r["disabled"].append(m.group(1))
        if m := re.search(r"The addin file -(.+?)- .*duplicated", s):
            r["duplicated"].append(m.group(1))
        if "Assembly version conflict" in s or "Addin's module" in s:
            r["asm_conflicts"] += "Assembly version conflict" in s
        elif "was thrown from a handler of" in s:
            text = s if "API_ERROR" in s else prev + " " + s
            exc = re.search(r"([\w.]+) exception\(", text)
            evt = re.search(r"handler of (?:[\w.]+\.)?(\w+?)(?:EventArgs)?(?:Proxy)? event", text)
            app = re.search(r"registered by application (.+?) \(", text)
            key = (app.group(1) if app else "?", exc.group(1) if exc else "?", evt.group(1) if evt else "?")
            r["handler_errors"][key].append(ts)
        elif "API_ERROR" in s:
            r["other_api_errors"][re.sub(r"\s+", " ", s.split("API_ERROR", 1)[1])[:160]] += 1
        if any(e in s for e in LOAD_ERRORS) and "API_ERROR" not in s:
            r["load_errors"].append((ts, s))
        if m := re.search(r"ExceptionCode ?= ?(0x[0-9a-fA-F]+)", s):
            r["crash"].append((ts, f"ExceptionCode {m.group(1).lower()}"))
        if m := re.search(r"captureTryCrash (0x[0-9a-fA-F]+)", s):
            r["crash"].append((ts, f"captureTryCrash {m.group(1).lower()}"))
        for marker in (">Crash", "TaskDialog_Fatal_Error", "unrecoverable error",
                       "unhandledExceptionFilter", "Expect a soft crash"):
            if marker in s:
                r["crash"].append((ts, marker))
        if r["crash"] and not r["crash_ts"]:
            r["crash_ts"] = ts
        if prev.endswith("ANTECEDENT:") and s.startswith("'editor"):
            r["antecedent"] = s[1:]
        if m := re.search(r'TaskDialog "(.*)"', s):
            r["dialogs"].append([ts, m.group(1), ""])
        if s.startswith("'Id :") and r["dialogs"]:
            r["dialogs"][-1][1] = s.split(":", 1)[1].strip() + "  (" + r["dialogs"][-1][1][:70] + ")"
        if m := re.search(r"DX Device: (.*)", s):
            r["dx"].add(m.group(1).strip())
        if "PatientOperationRetryAlgo" in s:
            r["retries"] += 1
        if m := re.search(r"HTTP request after ([\d.]+)ms - (\d{3})", s):
            r["http"][m.group(2)] += 1
            if not m.group(2).startswith("2"):
                r["http_bad"].append((ts, m.group(2), float(m.group(1)) / 1000))
        if m := re.search(r"File not found exception: (.*)", s):
            r["not_found"][m.group(1)] += 1
        elif (("path's format is not supported" in s or "volume label syntax is incorrect" in s)
              and (m := re.search(r"File not found exception: (.*)", prev))):
            r["not_found"][m.group(1)] -= 1  # the Home screen's recent-models list: noise
            r["recent_noise"][m.group(1)] += 1
        for group, text, meaning in SIGNATURES:
            if text in s:
                r["signatures"].setdefault(text, [group, meaning, ts, 0])[3] += 1
        if m := re.search(r"SLOG \S+ (\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)\.\d+ ([<>])STC(\S*)", s):
            at = datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S")
            if m.group(2) == ">" and not m.group(3):
                sync = [at, 0]
            elif m.group(2) == ">" and m.group(3) == ":RL" and sync:
                sync[1] += 1
            elif m.group(2) == "<" and not m.group(3) and sync:
                r["syncs"].append((sync[0], (at - sync[0]).total_seconds(), sync[1]))
                sync = None
        if m := re.search(r"^'\s*\d+:<\s+(Use Hardware|DriverVersion|DriverDate) ?: ?(.*)", s):
            r["gfx"].setdefault(m.group(1), set()).add(m.group(2).strip())
        if re.search(r"(?i)timed out|timeout", s):
            r["timeouts"].append((ts, s))
        if re.search(r"(?i)low memory|out of memory|insufficient memory|enough memory", s):
            r["lowmem"].append((ts, s))
        if m := re.search(r"RAM: Avail (?:[-+]?\d+ -> )?(\d+) MB", s):
            v = int(m.group(1))
            if r["ram_min"] is None or v < r["ram_min"][0]:
                r["ram_min"] = (v, ts)
        if m := re.search(r"GDI: Avail \d+, Used (\d+)", s):
            v = int(m.group(1))
            if r["gdi_max"] is None or v > r["gdi_max"][0]:
                r["gdi_max"] = (v, ts)
        if re.search(r"(?i)reload ?latest|updateToLatestFromCentral", s) and "API_SUCCESS" not in s:
            r["reload_lines"].append((ts, s))
        prev = s
    if r["ending"] == "stops" and "unhandledExceptionFilter" in r["last_line"]:
        r["ending"] = "hard crash"
    return r


def t(ts):
    return ts.strftime("%H:%M:%S") if ts else "--:--:--"


def leads(r):
    out = []
    # Revit catches some exceptions (captureTryCrash) and goes on: a crash marker counts only if the session did not end normally.
    crashed = r["ending"] in ("caught crash", "hard crash") or (r["ending"] == "stops" and bool(r["crash"]))
    end_ts = r["crash_ts"] or r["last"]
    codes = [c.split()[-1] for _, c in r["crash"] if c.startswith("ExceptionCode")]
    if crashed:
        what = "; ".join(f"{c} = {EXCEPTION_CODES.get(c, 'see the code')}" for c in codes) or "no exception code"
        out.append(f"Revit crashed at {t(end_ts)} ({what}).")
    elif r["crash"]:
        out.append(f"Revit caught {len(r['crash'])} exceptions (first at {t(r['crash_ts'])}) and went on: "
                   "not a crash. Look at them only if the user saw a problem then.")
    elif r["ending"] == "stops":
        out.append("The journal just stops: a hard crash, a killed process, a power loss, or Revit is still running.")
    if crashed or r["ending"] == "stops":
        addins = [c for c in r["commands"] if c[1] == "Add-in button"]
        last = r["commands"][-1] if r["commands"] else None
        if addins and addins[-1][3] == "never returned":
            c = addins[-1]
            out.append(f"Prime suspect: add-in command {c[2]}, started {t(c[0])}, never returned before the end.")
        elif addins and end_ts and addins[-1][0] and (end_ts - addins[-1][0]).total_seconds() < 300:
            c = addins[-1]
            gap = (end_ts - c[0]).total_seconds()
            out.append(f"First suspect: add-in command {c[2]} at {t(c[0])} ({c[3]}), {gap:.0f} s before the end.")
        if last:
            out.append(f"Last command before the end: {last[2]} ({last[1]}) at {t(last[0])}.")
        if r["antecedent"]:
            out.append(f"Active editor at the fault: {r['antecedent']}.")
    order = ["corruption", "disk", "memory", "crash", "dialog", "add-in", "worksharing", "file server", "cloud"]
    for text, (group, meaning, ts, n) in sorted(r["signatures"].items(), key=lambda x: order.index(x[1][0])):
        out.append(f"Autodesk-documented ({group}): '{text}' {n}x, first {t(ts)}: {meaning}.")
    for start, secs, rl in r["syncs"]:
        if secs >= 300 or rl >= 2:
            out.append(f"Sync with Central at {t(start)} took {secs:.0f} s" + (f", Reload Latest {rl}x (other users synced"
                       " first)" if rl >= 2 else "") + ".")
    for (app, exc, evt), times in r["handler_errors"].items():
        near = end_ts and crashed and any(x and 0 <= (end_ts - x).total_seconds() < 120 for x in times)
        if near:
            out.append(f"Suspect: {app} threw {exc} in its {evt} handler just before the crash.")
        else:
            out.append(f"Separate fault: {app} throws {exc} in its {evt} handler ({len(times)}x, "
                       f"{t(times[0])}-{t(times[-1])}). Real, but for its developer; not a crash by itself.")
    by_kind = defaultdict(float)
    for secs, label, _ in r["spans"]:
        if secs >= 30:
            k = span_kind(label)
            by_kind[k] = max(by_kind[k], secs)
    for k, secs in sorted(by_kind.items(), key=lambda x: -x[1]):
        flag = (" (over Autodesk's 16-minute flag)" if secs >= 1000 else
                " (over Autodesk's 5-minute flag)" if secs >= 300 else "")
        out.append(f"Long {k}: up to {secs:.0f} s{flag}.")
    if by_kind.get("links", 0) >= 0.5 * by_kind.get("open", 1e9):
        out.append("Link loading is most of the open time: look at which link was slow (below).")
    bad = Counter(code for _, code, _ in r["http_bad"])
    for code, n in bad.items():
        meaning = {"401": "not signed in / sign-in expired", "403": "no rights to the item, or sign-in expired",
                   "404": "item not found"}.get(code, "service error" if code.startswith("5") else "")
        waited = sum(sec for _, c, sec in r["http_bad"] if c == code)
        out.append(f"Cloud: {n} web calls failed with HTTP {code} ({meaning}), {waited:.0f} s spent waiting on them.")
    if r["retries"] >= 5:
        out.append(f"Cloud: {r['retries']} retried operations (PatientOperationRetryAlgo).")
    for path, n in r["not_found"].most_common(3):
        if n > 0:
            out.append(f"Could not reach {n}x: {path}")
    if any("WARP" in d for d in r["dx"]) and r["parent"].lower() == "explorer.exe":
        out.append("Graphics ran on WARP (software) in a normal session: the graphics card or its driver was not used.")
    if "OFF" in r["gfx"].get("Use Hardware", ()) and r["parent"].lower() in ("explorer.exe", ""):
        out.append("Use Hardware: OFF - hardware acceleration was off in this session.")
    for name in r["duplicated"]:
        out.append(f"Add-in installed twice: {name}.")
    for name, kind in r["manifests"].items():
        if kind in ("ExternalApplication", "ExternalDBApplication", "DBApplication") and name not in r["started"]:
            out.append(f"Add-in {name} is in a manifest but has no start line: it may have failed to load.")
    if r["ram_min"] and r["ram_min"][0] < 2048:
        out.append(f"Low free RAM: {r['ram_min'][0]} MB at {t(r['ram_min'][1])}.")
    if r["gdi_max"] and r["gdi_max"][0] > 9000:
        out.append(f"GDI handles near the 10000 limit: {r['gdi_max'][0]} at {t(r['gdi_max'][1])}.")
    if not out:
        out.append("No failure signature found. Ask what the user saw and when, and read the lines around that time.")
    return out


def report(path, r):
    p = print
    p(f"# {path.name}")
    dur = (r["last"] - r["start"]) if r["start"] and r["last"] else None
    p(f"Revit {r['release'] or r['version']} build {r['build']} | started by {r['parent'] or '?'} | licence {r['licence'] or '?'}")
    p(f"Session {r['start']} -> {r['last']} ({dur}) | ending: {r['ending']}")
    p(f"Last timestamped line: {r['last_event'][:150]}")
    p(f"Last line: {r['last_line'][:150]}")
    p("\n## Leads (check each against the lines below)")
    for line in leads(r):
        p("- " + line)
    p("\n## Model paths (opens, links; first time, times seen)")
    for mp, (ts, n, kind) in r["models"].items():
        p(f"- {t(ts)} {mp} x{n} {kind}")
    p("\n## Last commands")
    for ts, src, text, state in r["commands"][-8:]:
        p(f"- {t(ts)} [{src}] {text}" + (f" -> {state}" if state else ""))
    if r["crash"]:
        p("\n## Crash markers")
        for ts, c in r["crash"]:
            p(f"- {t(ts)} {c}")
    if r["syncs"]:
        p("\n## Syncs with Central (SLOG >STC to <STC)")
        for start, secs, rl in r["syncs"][-8:]:
            p(f"- {t(start)} {secs:.0f} s, Reload Latest {rl}x")
    if r["handler_errors"] or r["other_api_errors"]:
        p("\n## API errors")
        for (app, exc, evt), times in r["handler_errors"].items():
            p(f"- {len(times)}x {app}: {exc} in {evt} handler, {t(times[0])}-{t(times[-1])}")
        for text, n in r["other_api_errors"].most_common(5):
            p(f"- {n}x {text}")
    p(f"  (assembly version conflict lines: {r['asm_conflicts']}, usually loader noise)")
    if r["load_errors"]:
        p("\n## Load errors")
        for ts, s in r["load_errors"][:5]:
            p(f"- {t(ts)} {s[:200]}")
    p(f"\n## Longest spans ({r['big_gaps']} BIG_GAP lines)")
    for secs, label, ts in heapq.nlargest(10, r["spans"], key=lambda x: x[0]):
        p(f"- {secs:9.1f} s  {span_kind(label):<14} {label}  (ended {t(ts)} or later)")
    if r["dialogs"]:
        p("\n## Dialogs (last 8)")
        for ts, d, ans in r["dialogs"][-8:]:
            p(f"- {t(ts)} {d}" + (f" -> {ans}" if ans else ""))
    if r["transactions"]:
        p("\n## Last changes: " + ", ".join(f"{t(ts)} {n}" for ts, n in r["transactions"][-6:]))
    p("\n## Environment")
    p(f"- Graphics: {' | '.join(sorted(r['dx'])) or '?'}")
    if r["gfx"]:
        p("- " + "; ".join(f"{k}: {', '.join(sorted(v))}" for k, v in r["gfx"].items()))
    if r["ram_min"]:
        p(f"- Lowest free RAM: {r['ram_min'][0]} MB at {t(r['ram_min'][1])}")
    if r["gdi_max"]:
        p(f"- Highest GDI handles used: {r['gdi_max'][0]} of 10000 at {t(r['gdi_max'][1])}")
    others = sorted(n for n, v in r["started"].items() if v.upper() not in ("ADSK", "RPCA"))
    p(f"- Add-ins started: {len(r['started']) - len(others)} by Autodesk; others: {', '.join(others) or 'none'}")
    if r["disabled"]:
        p(f"- Add-ins disabled by the user: {', '.join(r['disabled'])}")
    if r["retries"] or r["http"] or r["not_found"]:
        p(f"- Cloud: {r['retries']} retries, HTTP status counts {dict(r['http'])}")
        for ts, code, secs in r["http_bad"][:5]:
            p(f"  - {t(ts)} HTTP {code} after {secs:.1f} s")
    if r["recent_noise"]:
        p(f"- Recent-models list: cloud paths rejected as file paths {sum(r['recent_noise'].values())}x; "
          "noise unless the user opened that model:")
        for path, n in r["recent_noise"].most_common(5):
            p(f"  - {n}x {path}")
    unconfirmed = [("Reload Latest lines", r["reload_lines"]), ("Timeout lines", r["timeouts"]),
                   ("Memory warning lines", r["lowmem"])]
    for title, rows in unconfirmed:
        if rows:
            p(f"\n## {title} (line shape not confirmed: read them yourself)")
            for ts, s in rows[:5]:
                p(f"- {t(ts)} {s[:200]}")


def main(argv):
    sys.stdout.reconfigure(errors="replace")  # journals hold non-Latin names; never fail on printing them
    if len(argv) != 1:
        sys.exit(__doc__)
    path = Path(argv[0])
    if path.is_dir():
        files = sorted((f for f in path.iterdir() if f.is_file() and f.name.lower().startswith("journal")
                        and not f.name.lower().endswith((".dmp", ".log"))),
                       key=lambda f: f.stat().st_mtime, reverse=True)
        if not files:
            sys.exit(f"No journal files in {path}")
        print("Journals here, newest first (scanning the first):")
        for f in files[:10]:
            print(f"- {f.name}  {f.stat().st_size // 1024} KB  {datetime.fromtimestamp(f.stat().st_mtime):%Y-%m-%d %H:%M}")
        print()
        path = files[0]
    r = scan(read_text(path).splitlines())
    report(path, r)


if __name__ == "__main__":
    main(sys.argv[1:])
