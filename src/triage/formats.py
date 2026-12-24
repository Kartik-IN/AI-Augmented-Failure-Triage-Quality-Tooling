"""XML readers and dependency-free JSON/YAML rule loading."""
from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

from .core import Evidence, Finding, Investigation


def _simple_yaml(text: str):
    """Parse only a flat sequence of scalar mappings; reject YAML features we do not implement."""
    items=[]
    current=None
    seen_keys=set()
    in_rules=False
    for number,raw in enumerate(text.splitlines(),1):
        if "\t" in raw:
            raise ValueError(f"YAML line {number}: tabs are not supported; use spaces")
        line=raw.rstrip()
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if line.strip()=="rules:":
            if in_rules or items or current:
                raise ValueError(f"YAML line {number}: rules: must appear once at the start")
            in_rules=True
            continue
        # Comments start only outside quotes and after whitespace.
        quote=None
        cut=len(line)
        for i,ch in enumerate(line):
            if quote:
                if ch==quote: quote=None
            elif ch in "'\"": quote=ch
            elif ch=="#" and i>0 and line[i-1].isspace(): cut=i; break
        line=line[:cut].rstrip()
        if not line:
            continue
        indent=len(line)-len(line.lstrip(" "))
        body=line[indent:]
        if body.startswith("-"):
            if indent != (2 if in_rules else 0) or not body.startswith("- "):
                raise ValueError(f"YAML line {number}: rule entries must use the expected list indentation and '- '")
            if current is not None: items.append(current)
            current={}; seen_keys=set(); body=body[2:]
        elif current is None or indent != (4 if in_rules else 2):
            raise ValueError(f"YAML line {number}: expected a rule entry or a two-space field indentation")
        if ":" not in body:
            raise ValueError(f"YAML line {number}: expected key: scalar")
        key,value=body.split(":",1); key=key.strip(); value=value.strip()
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_-]*",key):
            raise ValueError(f"YAML line {number}: invalid key")
        if key in seen_keys:
            raise ValueError(f"YAML line {number}: duplicate key {key!r}")
        seen_keys.add(key)
        if not value:
            raise ValueError(f"YAML line {number}: empty/nested values are unsupported")
        if value[0] in "'\"":
            if len(value)<2 or value[-1]!=value[0] or value.count(value[0])!=2:
                raise ValueError(f"YAML line {number}: quoted scalars must be a single-line pair without escapes")
            value=value[1:-1]
        elif re.search(r"(^|\s)[&*!]|[\[\]{}|>]",value) or value in {"~","null","NULL"}:
            raise ValueError(f"YAML line {number}: anchors, aliases, tags, collections, and nulls are unsupported; quote literal text")
        current[key]=value
    if current is not None: items.append(current)
    if not items:
        raise ValueError("YAML rules file contains no rule entries")
    return {"rules":items}

def load_rules(path: Path) -> list[tuple[str,str,str,str]]:
    raw=path.read_text(encoding="utf-8")
    data=json.loads(raw) if path.suffix.lower()==".json" else _simple_yaml(raw)
    if isinstance(data,dict) and "rules" in data: data=data["rules"]
    if not isinstance(data,list): raise ValueError("rules file must contain a JSON/YAML array")
    result=[]
    for item in data:
        if not isinstance(item,dict) or not all(k in item for k in ("pattern","category","severity","remediation")): raise ValueError("each rule requires pattern, category, severity, remediation")
        if item["severity"] not in {"low","medium","high","critical"}: raise ValueError("invalid severity")
        re.compile(item["pattern"])
        result.append((item["pattern"],item["category"],item["severity"],item["remediation"]))
    return result

def analyze_with_rules(text: str, source: str, rules=None) -> Investigation:
    from .core import analyze
    if rules is None: return analyze(text,source)
    if not text.strip(): raise ValueError("input is empty")
    lines=text.splitlines()
    for pattern,category,severity,fix in rules:
        hits=[Evidence(line=i,text=line[:500]) for i,line in enumerate(lines,1) if re.search(pattern,line,re.IGNORECASE)]
        if hits: return Investigation(source=source,finding=Finding(category=category,severity=severity,confidence=.9,summary=hits[0].text,evidence=hits[:10],remediation=[fix]))
    return analyze(text,source)

def _local(tag: str) -> str: return tag.rsplit("}",1)[-1]
def parse_junit_text(text: str) -> str:
    root=ET.fromstring(text); rows=[]
    for case in root.iter():
        if _local(case.tag)!="testcase": continue
        fail=next((x for x in list(case) if _local(x.tag) in {"failure","error"}),None)
        if fail is not None: rows.append(f"FAILED {case.get('classname','')}.{case.get('name','')}: {(fail.get('message') or fail.text or 'test failed').strip()}")
    if not rows: rows.append("JUnit report: no failures")
    return "\n".join(rows)

def parse_junit(path: Path) -> str:
    return parse_junit_text(path.read_text(encoding="utf-8"))

def parse_coverage(path: Path) -> str:
    root=ET.parse(path).getroot(); rate=root.get("line-rate")
    if rate is None:
        lines=covered=0
        for line in root.iter():
            if _local(line.tag)=="line" and line.get("hits") is not None:
                lines+=1; covered+=int(line.get("hits","0"))>0
        if not lines: raise ValueError("coverage XML has no line-rate or Cobertura line hit records")
        pct=covered/lines*100
    else: pct=float(rate)*100
    return f"coverage line-rate: {pct:.2f}%"
