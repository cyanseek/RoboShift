"""Compile only cited entries in first-use order. Full metadata lives in sources.bib."""
from pathlib import Path
import re

here = Path(__file__).resolve().parent
bib = (here/"sources.bib").read_text(encoding="utf8")
manuscript = "\n".join((here/f).read_text(encoding="utf8") for f in ("main.tex","appendix.tex","supplement.tex","field.tex"))
used = list(dict.fromkeys(k.strip() for group in re.findall(r'\\cite\{([^}]+)\}',manuscript) for k in group.split(",")))
entries = {}
for block in re.split(r'(?m)^@',bib)[1:]:
    key = block.split("{",1)[1].split(",")[0]
    entries[key] = dict(re.findall(r'(?m)^\s*(\w+)\s*=\s*\{(.*)\},?$',block))


def person(name):
    if name.startswith("{"):
        return name[1:-1]
    if "," not in name:
        return name
    last,first = name.split(",",1)
    return " ".join(w[0]+"." for w in first.strip().split())+" "+last


def clean(s):
    return re.sub(r'(?<!\\)([&#%_])',r'\\\1',s)


out=[r"\begingroup\small\begin{thebibliography}{99}\setlength{\itemsep}{4.0pt}\setlength{\parskip}{0pt}"]
for k in used:
    if used.index(k) in (18, 35):
        out.append(r"\newpage")
    d=entries[k]
    names=d["author"].split(" and ")
    people=(", ".join(map(person,names[:3]))+r", et al.") if len(names)>4 else ", ".join(map(person,names))
    venue = d.get("journal",d.get("booktitle",d.get("howpublished","")))
    if "eprint" in d:
        venue = r"arXiv:"+d["eprint"]
    if "booktitle" in d or "journal" in d:
        venue = r"\emph{"+venue+"}"
        if "volume" in d:
            venue += " "+d["volume"]
        if "eid" in d:
            venue += ", article "+d["eid"]
        if "pages" in d:
            venue += ", "+d["pages"]
    people=people.rstrip(".")+"."
    title=d["title"].removesuffix(".")
    punctuation = "" if title.endswith(("?", "!")) else "."
    out.append(r"\bibitem{"+k+"} "+clean(people)+r" \href{"+d["url"]+"}{"+clean(title)+"}"+punctuation+" "+clean(venue)+", "+d["year"]+".")
out.extend([r"\end{thebibliography}\endgroup",""])
(here/"references.tex").write_text("\n".join(out),encoding="utf8")
print(len(used),"sources")
