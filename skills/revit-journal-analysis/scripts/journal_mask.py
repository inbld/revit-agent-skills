"""Write a masked copy of a Revit journal, to share it.

Optional helper for the revit-journal-analysis skill, used only when the user wants to share a journal
or to hide names from an outside AI service. The analysis always runs on the original. Standard
library only, no install.

    python -I journal_mask.py <journal file | .zip> [--out=<file>] [--words=<word>,<word>]

Writes <journal name>.masked.txt in the current folder (or --out) and prints what was masked and the
words still worth checking. The original is never changed.
--words: more words to mask, such as project or client codes (whole words only).
"""
import re
import sys
import zipfile
from collections import Counter
from pathlib import Path
from urllib.parse import unquote

CLOUD = r"(?:cld|cloud models|autodesk docs|bim 360|rsn)"
ALIAS_KIND = {".rvt": "model", ".rfa": "family", ".rte": "template", ".rft": "template"}
GUID = r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"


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


class Masker:
    """Makes a masked copy of a whole journal to share. Whole words only: ordinary words, version
    numbers, add-in names, exception text and the line shapes the skill reads are left as they are.
    Each model, family or template file gets a stable alias (model-1.rvt, family-1.rfa,
    template-1.rte, ...), so the copy still says which file. The summary lists what may still be a
    name; the user checks the copy before sending it."""
    SEP = r"[\\/]"
    SEG = r"(?:[^\"'\r\n\\/<>|*:]|:(?=[\\/]))"  # a folder or file name; a ':' only before a separator
    EXT = (r"(?:rvt|rfa|rte|rft|nwc|nwd|dwg|dxf|ifc|rws|dll|exe|addin|txt|log|ini|xml|json|dmp|zip|pdf"
           r"|csv|xlsx?|docx?|png|jpe?g|bmp|tmp|dat|bak|config|cache)")
    PATH = re.compile(
        rf"(?:(?i:\b{CLOUD}):{SEP}{{0,2}}|\b[A-Za-z]:{SEP}|\\\\(?=[^\\\s\"]+\\)|(?:\.\.{SEP})+|%\w+%{SEP})"
        rf"(?:{SEG}*{SEP}+)*(?:{SEG}*?\.(?i:{EXT})(?!\w)|[^\"'\s\\/<>|*:,;]*)")
    MODEL_FILE = re.compile(r"(?<![\w-])[^\s\"'\[\]\\/{}:<>]+\.(?:rvt|rfa|rte|rft|nwc|dwg|ifc)\b", re.I)
    KEEP_FILES = (".dll", ".exe", ".addin")
    NOT_NAMES = {"revit", "autodesk", "model", "project", "project1", "level", "view", "sheet", "family",
                 "template", "central", "local", "link", "links", "site", "default", "public", "user",
                 "users", "admin", "all users", "default user", "us", "emea", "global"}

    NOT_CODES = {"ADSK", "API", "ARC", "ARCH", "AUTODESK", "BIM", "CAD", "COPY", "DBG", "DWG", "EMEA",
                 "GUI", "HTTP", "IFC", "JRN", "LOD", "MEP", "NEW", "OLD", "PDF", "PERF", "REVIT", "RFA", "RVT",
                 "SEL", "SLOG", "STR", "TEST", "TMP", "TWC", "URL", "WIP"}

    def __init__(self, words=()):
        self.codes = set()  # project codes taken from model names, matched case-sensitively
        self.aliases = {}  # file name -> alias
        self.alias_n = Counter()
        self.count = Counter()
        self.terms = {}  # literal -> mask
        self.words = [w.strip() for w in words if w.strip()]

    def alias(self, name):
        name = unquote(name.strip())
        bare = re.sub(r"^\{" + GUID + r"\}", "", name)
        name = bare if Path(bare).stem else name
        if re.fullmatch(r"(?:model|family|template|file)-\d+\.\w+", name):  # already masked
            return name
        key = name.lower()
        if key not in self.aliases:
            ext = Path(name).suffix.lower()
            kind = ALIAS_KIND.get(ext, "file")
            self.alias_n[kind] += 1
            self.aliases[key] = f"{kind}-{self.alias_n[kind]}{ext}"
        return self.aliases[key]

    def _term(self, value, mask):
        value = value.strip()
        letters = re.sub(r"[^A-Za-z0-9]", "", value)
        if (len(letters) >= 3 and len(value) <= 120 and not re.search(r"[\r\n]", value)
                and value.lower() not in self.NOT_NAMES and not re.fullmatch(GUID, value)):
            self.terms.setdefault(value, mask)

    def _file(self, name):
        alias = self.alias(name)
        for v in {name, unquote(name), re.sub(r"^\{" + GUID + r"\}", "", unquote(name))}:
            self._term(v, alias)
            self._term(v.replace(" ", "%20"), alias)
        stem = Path(unquote(name)).stem
        stem = re.sub(r"^\{" + GUID + r"\}", "", stem)
        if len(stem) >= 4:
            self._term(stem, Path(alias).stem)
        code = re.split(r"[-_ .]", stem)[0]
        if (Path(alias).suffix in (".rvt", ".rte", ".rft") and re.fullmatch(r"[A-Z][A-Z0-9]{2,9}", code)
                and sum(c.isalpha() for c in code) >= 2 and code not in self.NOT_CODES):
            self.codes.add(code)

    def collect(self, text):
        # Files first, in the order Revit created their model paths (model-1 is the first one opened).
        for m in re.finditer(r'ModelPath Created:.*?Path = "([^"\r\n]*)"', text):
            last = re.split(r"[\\/]", m.group(1))[-1]
            if re.search(r"\.(?:rvt|rfa|rte|rft)$", last, re.I):
                self._file(last)
        for m in self.PATH.finditer(text):
            parts = re.split(r"[\\/]+", m.group(0))
            last = parts[-1]
            if re.search(r"\.(?:rvt|rfa|rte|rft|nwc|dwg|ifc)$", last, re.I):
                self._file(last)
            start = next((i for i, p in enumerate(parts) if re.fullmatch(rf"(?i){CLOUD}:", p.strip())), None)
            if start is not None:
                for seg in parts[start + 1:-1]:  # cloud project folders
                    seg = re.sub(r"^\{" + GUID + r"\}", "", unquote(seg)).strip()
                    self._term(seg, "<project>")
                    self._term(seg.replace(" ", "%20"), "<project>")
        for m in re.finditer(r"""(?:document |[\["'])['"]?([^'"\[\]\\/\r\n]{1,120}?\.(?:rvt|rfa|rte|rft))['"\]]""",
                             text, re.I):
            self._file(m.group(1))
        users = re.findall(r'"Username"\s*,\s*"(.*?)"', text) + re.findall(r'\buser="([^"\r\n]+)"', text)
        users += re.findall(r"User's Name (.+?),", text)
        users += re.findall(r"(?i)[\\/]Users[\\/]([^\\/\"'\s]+)", text)
        for u in set(users):
            if u.lower() not in self.NOT_NAMES:
                self._term(u, "<user>")
        machines = re.findall(r"Machine Name (.+?),", text) + re.findall(r"found for host ([^:\s]+):", text)
        for name in set(machines):
            self._term(name, "<machine>")
        for ids in set(re.findall(r"(?i)x-ads-ctx-user=([^,}\s\"]+)", text)):
            for i in ids.split(";"):
                self._term(i, "<user-id>")
        for i, w in enumerate(self.words, 1):
            self.terms[w] = f"<word-{i}>"

    def _path(self, m):
        s = m.group(0)
        kind = ("cloud" if re.search(rf"(?i)\b{CLOUD}:", s) else
                "server" if s.startswith("\\\\") else "local")
        self.count[kind + " paths"] += 1
        last = re.split(r"[\\/]", s)[-1]
        ext = Path(last).suffix.lower()
        if re.fullmatch(r"\.(?:rvt|rfa|rte|rft|nwc|nwd|dwg|dxf|ifc)", ext):
            return f"<{kind} path>/" + self.alias(last)
        if ext in self.KEEP_FILES:
            return f"<{kind} path>/" + last
        return f"<{kind} path>/<file>{ext}" if ext else f"<{kind} path>"

    def _url(self, m):
        self.count["web addresses"] += 1
        host = re.match(r"(?i)https?://([^/\s\"'<>]+)", m.group(0))
        if host and re.search(r"(?i)(^|\.)(autodesk\.com|autodesk\.io)$", host.group(1)):
            return f"https://{host.group(1)}/<...>"
        return "<url>"

    def _sub(self, pattern, repl, text, kind, flags=0):
        text, n = re.subn(pattern, repl, text, flags=flags)
        self.count[kind] += n
        return text

    def mask(self, text):
        self.collect(text)
        text = re.sub(r"(?i)\bhttps?://[^\s\"'<>]+", self._url, text)
        text = self.PATH.sub(self._path, text)
        text = self._sub(r"(found for host )[^:\s]+(:[ \t]*)[^\s]*", r"\1<machine>\2<ip>", text, "host lines")
        text = self._sub(r"(?i)\b((?:host|server)=)(?:[0-9a-f]*:[0-9a-f:.%]+|\d{1,3}(?:\.\d{1,3}){3})(?![\w.])",
                         r"\1<ip>", text, "host lines")
        text = self._sub(r"(?i)(x-ads-ctx-user=)[^,}\s\"]+", r"\1<user-id>", text, "account ids")
        text = self._sub(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)*\.[A-Za-z]{2,}", "<email>", text, "e-mail addresses")
        if self.terms:
            terms = sorted(self.terms, key=len, reverse=True)
            rx = re.compile(r"(?<!\w)(?:" + "|".join(map(re.escape, terms)) + r")(?!\w)", re.I)
            lower = {}
            for k, v in self.terms.items():
                lower.setdefault(k.lower(), v)

            def repl(m):
                mask = lower[m.group(0).lower()]
                kind = {"<user>": "user names", "<machine>": "machine names", "<project>": "project folders"}
                self.count[kind.get(mask, "your words" if mask.startswith("<word-") else "file names")] += 1
                return mask
            text = rx.sub(repl, text)

        if self.codes:
            text = self._sub(r"(?<!\w)(?:" + "|".join(sorted(self.codes, key=len, reverse=True)) + r")(?!\w)",
                             "<project>", text, "project codes")

        def model(m):
            self.count["file names"] += 1
            return self.alias(m.group(0))
        return re.sub(self.MODEL_FILE, model, text)

    def to_check(self, text):
        """Words in the masked copy that may still be names: for the user to look at."""
        names = Counter()
        for rx in (r"document '([^']{2,80})'", r'Jrn\.Activate\s+"([^"]*)"\s*,\s*_?\s*"([^"]*)"',
                   r"\b(?:Floor Plan|Ceiling Plan|Structural Plan|Area Plan|Section|Elevation|3D View|Sheet|"
                   r"Schedule|Drafting View|Legend|Detail View|Rendering): ([^\"\]\r\n]{2,60})"):
            for m in re.finditer(rx, text):
                for g in m.groups():
                    if g and not re.fullmatch(r"\[?(?:<[^>]+>|(?:model|family|template|file)-\d+)[^\w]*\]?(\.\w+)?\]?", g):
                        names[g.strip()] += 1
        non_latin = Counter(re.findall(r"[^\x00-\x7F\uFFFD]+", text))
        unreadable = sum(1 for line in text.splitlines() if re.search(r"\?{2,}", line))
        return names, non_latin, unreadable


def write_masked(text, out, words):
    m = Masker(words)
    masked = m.mask(text)
    out.write_text(masked, encoding="utf-8", newline="")
    names, non_latin, unreadable = m.to_check(masked)
    print(f"Masked copy: {out.resolve()}")
    print("Masked: " + (", ".join(f"{n} {k}" for k, n in m.count.most_common() if n) or "nothing"))
    if m.codes:
        print("Project codes taken from model names: " + ", ".join(sorted(m.codes)))
    print("Kept on purpose: add-in names, command ids, ids (GUIDs), exception text, times, versions.")
    print("\nCheck before you send it. This tool does not promise the copy is clean.")
    if names:
        print("Document, view and sheet names still in the copy (mask any that are private with --words):")
        for name, n in names.most_common(20):
            print(f"- {n}x {name}")
    if non_latin:
        print("Words in non-Latin script: " + ", ".join(f"{w} ({n}x)" for w, n in non_latin.most_common(15)))
    if unreadable:
        print(f"{unreadable} lines hold '??' runs: Revit wrote non-Latin names as '?'. Look at what is left around them.")
    if not (names or non_latin or unreadable):
        print("No document, view, sheet or non-Latin names found. Still read the copy once.")


def main(argv):
    sys.stdout.reconfigure(errors="replace")  # journals hold non-Latin names; never fail on printing them
    args = [a for a in argv if not a.startswith("--")]
    if len(args) != 1:
        sys.exit(__doc__)
    path = Path(args[0])
    opts = dict(a[2:].split("=", 1) for a in argv if a.startswith("--") and "=" in a)
    out = Path(opts.get("out") or path.stem.split(".txt")[0] + ".masked.txt")
    if out.resolve() == path.resolve():
        sys.exit("The masked copy must not overwrite the journal.")
    write_masked(read_text(path), out, opts.get("words", "").split(","))


if __name__ == "__main__":
    main(sys.argv[1:])
