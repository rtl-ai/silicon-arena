#!/usr/bin/env python3
"""Provisional SKY130HD pre-layout NAND2-equivalent area judge for verified dot8 RTL.

Run only reviewed RTL (or a resource-bounded, credential-free isolated worker).
The score is the area of the actual technology-mapped cells, not physical die area.
"""
import argparse
from collections import Counter, defaultdict
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time

from fast_judge import REF_HASH, Rejected, validate_source, design_json, algebraic_proof
from verify_kernels import inference_vectors
from functools import lru_cache
from concurrent.futures import ThreadPoolExecutor, as_completed

ROOT = Path(__file__).resolve().parents[1]
LIB_COMMIT = "ab3f839e9229a2276ae3d50084233c7431d7bd2b"
LIB_SHA = "ec0e1067a35c8bf20b11e58d1e8ac53326067e4dac84a125cc1b917a3518d0d9"
LIB_URL = ("https://raw.githubusercontent.com/The-OpenROAD-Project/OpenROAD-flow-scripts/"
           + LIB_COMMIT + "/flow/platforms/sky130hd/lib/sky130_fd_sc_hd__tt_025C_1v80.lib")
NAND = "sky130_fd_sc_hd__nand2_1"
NAND_AREA = Decimal("3.7536")
YOSYS_SHA = "88c0a12bb814a1a8716b1ae10b482e35d3005ed558e1f5f626b3dc983ea3abd0"
MAP_ABC_SHA = "001a99fb8648794076dd238e42f3bd8c5112a4b8bd89660883325a7e0d006043"
CEC_ABC_SHA = "e7ab203c8579e6b9d2dc19f6dbd002470c1255d60752aed9f4fe0e891dabc642"
ABC_SCRIPT = "strash\ndc2\n&get -n\n&nf\n&put\n"
# Ordinary single-output combinational logic families only. No clock, isolation,
# level shifting, tri-state, retention, sequential, physical-only or multi-output cells.
FAMILY = re.compile(r"sky130_fd_sc_hd__(?:a[0-9]+(?:bb|b)?[oi]+|o[0-9]+(?:bb|b)?[ai]+|and[234]b{0,2}|or[234]b{0,2}|nand[234]b{0,2}|nor[234]b{0,2}|xor[23]|xnor[23]|mux[24]i?|maj3|buf|inv)_[0-9]+")
CELL = re.compile(r'^    cell \("([^"]+)"\) \{', re.M)
PIN = re.compile(r'^        pin \("([^"]+)"\) \{', re.M)
PORTS = {"a": ("input", 64), "b": ("input", 64), "result": ("output", 32)}
# Fixed, explicitly versioned rules: no user-selected mapping options or libraries.
SYNTH = ("read_verilog -sv -noautowire design.sv; hierarchy -check -top dot8; "
         "proc; opt; check -assert; write_json structural.json; "
         "synth -top dot8 -noabc; write_json preabc.json; abc -script abc-script -liberty cells.lib; clean; "
         "write_json mapped.json; stat -liberty cells.lib")
CAP = 200000
M = 1 << 32

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def require(ok, message):
    if not ok:
        raise Rejected(message)

def boolean_function(expression, values):
    """Strict Liberty subset, independent of ABC/Yosys Boolean interpretation."""
    tokens = re.findall(r"[A-Za-z_][A-Za-z0-9_]*|[01!&|^()]", expression)
    require("".join(tokens) == re.sub(r"\s+", "", expression), "unsupported Liberty Boolean token")
    pos = 0
    def atom():
        nonlocal pos
        require(pos < len(tokens), "incomplete Liberty function")
        t = tokens[pos]; pos += 1
        if t == "!": return 1 ^ atom()
        if t == "(":
            v = combine("|")
            require(pos < len(tokens) and tokens[pos] == ")", "unbalanced Liberty function")
            pos += 1
            return v
        if t in ("0", "1"): return int(t)
        require(t in values, "unknown Liberty input")
        return values[t]
    def combine(op):
        nonlocal pos
        if op is None: return atom()
        child = {"|":"^", "^":"&", "&":None}[op]
        value = combine(child)
        while pos < len(tokens) and tokens[pos] == op:
            pos += 1
            rhs = combine(child)
            value = {"|":lambda: value | rhs, "^":lambda: value ^ rhs, "&":lambda: value & rhs}[op]()
        return value
    out = combine("|")
    require(pos == len(tokens), "trailing Liberty function tokens")
    return out

def blocks(text, regex):
    matches = list(regex.finditer(text))
    return [(m.group(1), text[m.start():(matches[i+1].start() if i+1 < len(matches) else len(text))])
            for i,m in enumerate(matches)]

def parse_library(raw, verify=True):
    if verify:
        require(sha(raw) == LIB_SHA, "wrong SKY130 Liberty SHA-256")
    text = raw.decode("ascii")
    cells = blocks(text, CELL)
    require(len(cells) > 0, "Liberty contains no cells")
    header = text[:next(CELL.finditer(text)).start()]
    allowed, selected = {}, []
    for name, block in cells:
        if not FAMILY.fullmatch(name):
            continue
        if re.search(r'^        dont_use\s*:\s*(?:true|"true")\s*;', block, re.M):
            continue
        require(not re.search(r'^        (?:ff|latch|statetable)\s*\(', block, re.M), "sequential library cell")
        areas = re.findall(r'^        area\s*:\s*([0-9.]+)\s*;', block, re.M)
        require(len(areas) == 1 and Decimal(areas[0]) > 0, "invalid cell area")
        inputs, output = [], []
        for pin, pb in blocks(block, PIN):
            direction = re.findall(r'^            direction\s*:\s*"([^"]+)"\s*;', pb, re.M)
            require(len(direction) == 1, "invalid library direction")
            if direction == ["input"]: inputs.append(pin)
            elif direction == ["output"]:
                fn = re.findall(r'^            function\s*:\s*"([^"]+)"\s*;', pb, re.M)
                require(len(fn) == 1 and not re.search(r'^            three_state\s*:',pb,re.M), "non-Boolean library output")
                output.append((pin, fn[0]))
            else: raise Rejected("inout library port")
        require(0 < len(inputs) <= 8 and len(set(inputs)) == len(inputs) and len(output) == 1, "unexpected library interface")
        out, fn = output[0]
        vals = [boolean_function(fn, {p:(mask >> i)&1 for i,p in enumerate(inputs)})
                for mask in range(1 << len(inputs))]
        # Multilinear integer polynomial via subset Moebius transform.
        coef = vals[:]
        for i in range(len(inputs)):
            for mask in range(len(coef)):
                if mask & (1 << i): coef[mask] -= coef[mask ^ (1 << i)]
        allowed[name] = {"area":Decimal(areas[0]),"inputs":tuple(inputs),"output":out,
                         "truth":tuple(vals),"polynomial":tuple((tuple(inputs[i] for i in range(len(inputs)) if mask & (1<<i)),c)
                                                                for mask,c in enumerate(coef) if c)}
        # Remove the library closing brace from the last cell, if selected.
        if block.rstrip().endswith("\n}"):
            block = block.rstrip()[:-1].rstrip() + "\n"
        selected.append(block)
    require(NAND in allowed and allowed[NAND]["area"] == NAND_AREA
            and allowed[NAND]["truth"] == (1,1,1,0), "NAND2 reference mismatch")
    return allowed, (header + "".join(selected) + "}\n").encode("ascii")

def load_netlist(path, library):
    obj = json.loads(path.read_text())
    require(set(obj["modules"]) == {"dot8"}, "unexpected mapped hierarchy")
    m = obj["modules"]["dot8"]
    require({k:(v["direction"],len(v["bits"])) for k,v in m["ports"].items()} == PORTS, "mapped interface changed")
    inputs = [n for p in ("a","b") for n in m["ports"][p]["bits"]]
    require(len(set(inputs)) == len(inputs) and all(type(n) is int for n in inputs), "invalid input nets")
    def valid_net(n): return type(n) is int or n in ("0","1")
    drivers, counts = {}, Counter()
    for c in m["cells"].values():
        name = c["type"]
        require(name in library and not c.get("parameters"), "unknown or parameterized mapped cell")
        model = library[name]; con = c["connections"]
        require(set(con) == set(model["inputs"])|{model["output"]} and all(len(v)==1 and valid_net(v[0]) for v in con.values()), "invalid mapped connection")
        n = con[model["output"]][0]
        require(type(n) is int and n not in drivers and n not in inputs, "duplicate or invalid driver")
        drivers[n] = (name, {p:con[p][0] for p in model["inputs"]}); counts[name] += 1
    require(drivers and all(valid_net(n) for n in m["ports"]["result"]["bits"]), "empty/undefined mapped design")
    return m, inputs, drivers, counts

def prove(m, inputs, drivers, library, cap=CAP):
    """Prove exact signed result mod 2^32 on actual Liberty netlist.

    Canonicalize structurally identical Boolean functions for the proof only,
    without removing any cells from the area score. Detect cycles and undriven
    nets including dead logic. A resource limit never yields a verified score.
    """
    order=[]; active=set(); done=set(inputs)|{"0","1"}
    for root in list(drivers)+m["ports"]["result"]["bits"]:
        stack=[(root,False)]
        while stack:
            n,after=stack.pop()
            if n in done: continue
            require(n in drivers,"undriven net")
            if after:
                active.remove(n); done.add(n); order.append(n); continue
            require(n not in active,"combinational cycle")
            active.add(n); stack.append((n,True))
            stack.extend((x,False) for x in drivers[n][1].values() if x not in done)
    alias={v:v for v in inputs+["0","1"]}
    defs={}; signatures={}
    for n in order:
        name,con=drivers[n]; model=library[name]
        polynomial=defaultdict(int)
        for ports,c in model["polynomial"]:
            nets=[alias[con[p]] for p in ports]
            if "0" in nets: continue
            polynomial[frozenset(x for x in nets if x!="1")]+=c
        f={s:c%M for s,c in polynomial.items() if c%M}
        if not f: alias[n]="0"; continue
        if f=={frozenset():1}: alias[n]="1"; continue
        if len(f)==1:
            s,c=next(iter(f.items()))
            if len(s)==1 and c==1: alias[n]=next(iter(s)); continue
        sig=tuple(sorted((tuple(sorted(s)),c) for s,c in f.items()))
        if sig in signatures: alias[n]=signatures[sig]; continue
        alias[n]=n; signatures[sig]=n; defs[n]=f
    outputs=[alias[n] for n in m["ports"]["result"]["bits"]]
    # High outputs identical to sign net: only 19 bits need polynomial expansion.
    # Otherwise use all 32 output bits directly; no assumption about sign extension.
    width=19 if all(n==outputs[18] for n in outputs[19:]) else 32
    modulus=1<<width
    users=defaultdict(list)
    for n,f in defs.items():
        for x in set().union(*f.keys()):
            if x in defs: users[x].append(n)
    depth={}
    for n in reversed(defs):
        depth[n]=1+max([depth[u] for u in users[n]] or [0])
    P=defaultdict(int)
    for k,n in enumerate(outputs[:width]):
        if n!="0": P[frozenset() if n=="1" else frozenset([n])]+=1<<k
    P={s:c%modulus for s,c in P.items() if c%modulus}
    occ=defaultdict(set)
    for s in P:
        for n in s: occ[n].add(s)
    peak=len(P)
    for n in sorted(reversed(defs),key=lambda n:depth[n]):
        for term in list(occ.pop(n,())):
            c=P.pop(term)
            for x in term:
                if x!=n: occ[x].discard(term)
            base=term-{n}
            for monomial,fc in defs[n].items():
                newmon=base|monomial; old=P.get(newmon,0); new=(old+c*fc)%modulus
                if new:
                    if not old:
                        for x in newmon: occ[x].add(newmon)
                    P[newmon]=new
                elif old:
                    del P[newmon]
                    for x in newmon: occ[x].discard(newmon)
            if len(P)>cap:
                return None, peak
        peak=max(peak,len(P))
    a,b=inputs[:64],inputs[64:]
    weights=[1<<i for i in range(7)]+[-128]
    spec={frozenset((a[8*l+i],b[8*l+j])):(weights[i]*weights[j])%modulus
          for l in range(8) for i in range(8) for j in range(8)}
    return P == spec, peak

@lru_cache(maxsize=1)
def vector_masks():
    rows=list(inference_vectors())
    digest=sha(("\n".join(rows)+"\n").encode("ascii"))
    require(len(rows)==75540 and digest=="10fdd1936a39fbfc1006889a8162b5be347cee37caa02ef5c6c587706f7d3b6a","test vector drift")
    arrays=[bytearray((len(rows)+7)//8) for _ in range(160)]
    for i,row in enumerate(rows):
        a,b,r=map(lambda x:int(x,16),row.split())
        v=a|(b<<64)|(r<<128); off=i//8; mask=1<<(i%8)
        while v:
            low=v&-v; arrays[low.bit_length()-1][off]|=mask; v-=low
    return len(rows),digest,tuple(int.from_bytes(x,"little") for x in arrays)

def simulate(m, inputs, drivers, library):
    """Independently simulate the actual Liberty netlist on fixed golden vectors."""
    count,digest,masks=vector_masks()
    allmask=(1<<count)-1
    vals={"0":0,"1":allmask}
    vals.update(zip(inputs,masks[:128]))
    pending=dict(drivers)
    while pending:
        ready=[n for n,(_,con) in pending.items() if all(x in vals for x in con.values())]
        require(ready,"cycle in mapped simulation")
        for n in ready:
            name,con=pending.pop(n); model=library[name]
            v=0
            for mask,truth in enumerate(model["truth"]):
                if not truth: continue
                t=allmask
                for i,p in enumerate(model["inputs"]):
                    x=vals[con[p]]; t &= x if mask>>i&1 else allmask^x
                v |= t
            vals[n]=v
    result=[vals[n] for n in m["ports"]["result"]["bits"]]
    expected=list(masks[128:])
    return count,digest,result==expected,[result[0]^allmask]+result[1:]!=expected

GENERIC_FUNCS={
 "BUF":(("A",),"A"), "NOT":(("A",),"!A"),
 "AND":(("A","B"),"A&B"),"NAND":(("A","B"),"!(A&B)"),
 "OR":(("A","B"),"A|B"),"NOR":(("A","B"),"!(A|B)"),
 "XOR":(("A","B"),"A^B"),"XNOR":(("A","B"),"!(A^B)"),
 "ANDNOT":(("A","B"),"A&!B"),"ORNOT":(("A","B"),"A|!B"),
 "MUX":(("A","B","S"),"(A&!S)|(B&S)"),"NMUX":(("A","B","S"),"!((A&!S)|(B&S))"),
}
def generic_models():
    models={}
    for name,(pins,fn) in GENERIC_FUNCS.items():
        truth=tuple(boolean_function(fn,{p:(mask>>i)&1 for i,p in enumerate(pins)})
                    for mask in range(1<<len(pins)))
        models["$_"+name+"_"]={"inputs":pins,"output":"Y","truth":truth}
    return models

def export_blif(m, inputs, drivers, library, path, mutant=False):
    """Deterministic bit-precise ON-set BLIF, independently constructed from Liberty truth tables."""
    aliases={n:f"i{k}" for k,n in enumerate(inputs)}
    aliases.update({"0":"k0","1":"k1"})
    def net(n): return aliases[n] if n in aliases else f"n{n}"
    lines=[".model dot8",".inputs "+" ".join(aliases[n] for n in inputs),
           ".outputs "+" ".join(f"o{i}" for i in range(32)),".names k0",".names k1","1"]
    for n,(name,con) in drivers.items():
        model=library[name]; pins=model["inputs"]
        lines.append(".names "+" ".join([net(con[p]) for p in pins]+[net(n)]))
        lines.extend("".join(str((mask>>i)&1) for i in range(len(pins)))+" 1"
                     for mask,v in enumerate(model["truth"]) if v)
    for i,n in enumerate(m["ports"]["result"]["bits"]):
        lines.extend([f".names {net(n)} o{i}","0 1" if mutant and i==0 else "1 1"])
    lines.append(".end")
    path.write_text("\n".join(lines)+"\n")

def prove_by_cec(abc, work, mapped, inputs, drivers, lib):
    """Prove technology mapping preserves the pre-ABC synthesized gates.

    Source eligibility separately requires the fixed existing generic proof and exact RTL hash.
    """
    pre=design_json(work/"preabc.json",True)
    reference=algebraic_proof(pre)
    require(reference is not False,"pre-ABC algebraic disproof")
    gm=generic_models()
    pm,pi,pd,_=load_netlist(work/"preabc.json",gm)
    export_blif(pm,pi,pd,gm,work/"pre.blif")
    export_blif(mapped,inputs,drivers,lib,work/"mapped.blif")
    export_blif(mapped,inputs,drivers,lib,work/"mutant.blif",True)
    def cec(other):
        proc=subprocess.run([abc,"-c",f"cec -T 90 -C 1000000 pre.blif {other}"],
                            cwd=work,env={"PATH":"/usr/bin:/bin","HOME":str(work),"LANG":"C"},
                            capture_output=True,timeout=110)
        log=proc.stdout+proc.stderr
        (work/(other+".cec.log")).write_bytes(log)
        if proc.returncode!=0: return None
        if re.search(rb"Networks are NOT EQUIVALENT",log,re.I): return False
        if re.search(rb"Networks are equivalent",log,re.I): return True
        return None
    exact=cec("mapped.blif")
    bad=cec("mutant.blif")
    require(bad is False,"formal negative control did not produce counterexample")
    return exact,reference,sha((work/"mapped.blif.cec.log").read_bytes()),sha((work/"mutant.blif.cec.log").read_bytes())

def evaluate(exe, abc, raw, lib, filtered, work, timeout=120):
    validate_source(raw)
    work.mkdir()
    (work/"design.sv").write_bytes(raw)
    (work/"cells.lib").write_bytes(filtered)
    (work/"abc-script").write_text(ABC_SCRIPT)
    env={"PATH":os.environ.get("PATH","/usr/bin:/bin"),"HOME":str(work),"XDG_CACHE_HOME":str(work.parent/".cache"),"TMPDIR":str(work),"LANG":"C"}
    with (work/"synth.log").open("wb") as log:
        p=subprocess.run([exe,"-Q","-T","-p",SYNTH],cwd=work,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=timeout)
    require(p.returncode==0 and (work/"mapped.json").is_file(),"technology mapping failed")
    design_json(work/"structural.json")
    m,inputs,drivers,counts=load_netlist(work/"mapped.json",lib)
    area=sum((lib[name]["area"]*count for name,count in counts.items()),Decimal(0))
    match=re.search(rb"Chip area for module .*?: ([0-9.]+)",(work/"synth.log").read_bytes())
    require(match and abs(Decimal(match.group(1).decode())-area)<=Decimal("0.0001"),"Yosys stat area does not match independent Liberty sum")
    # Check independent simulation and algebraic proof of actual tech cells.
    vec,vector_hash,passed,bad=simulate(m,inputs,drivers,lib)
    require(passed and bad,"mapped simulation/negative control failed")
    cec,pre_exact,ceclog,badlog=prove_by_cec(abc,work,m,inputs,drivers,lib)
    require(cec is not False,"technology-mapping formal counterexample")
    verdict=cec;method="ABC CEC against pre-ABC gates";peak=None
    if cec is None:
        verdict,peak=prove(m,inputs,drivers,lib)
        if verdict is True: method="direct Liberty polynomial equivalence"
    return {"rtl_sha256":sha(raw),"mapped_sha256":sha((work/"mapped.json").read_bytes()),
            "standard_cells":sum(counts.values()),"cell_types":dict(sorted(counts.items())),
            "area_um2":str(area),"nand2_equivalent":str(area/NAND_AREA),
            "mapped_proof":verdict,"proof_method":method,"preabc_polynomial_exact":pre_exact,"mapped_cec":cec,"cec_log_sha256":ceclog,"formal_negative_log_sha256":badlog,"proof_peak_terms":peak,"mapped_simulation_vectors":vec,"vectors_sha256":vector_hash,
            "mapped_simulation_pass":passed,"negative_control_rejected":bad,
            "pvt":"tt 25 C 1.80 V","post_route":None,"delay_ns":None}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--liberty",required=True,type=Path)
    p.add_argument("--yosys",default="yosys")
    p.add_argument("--abc",default="berkeley-abc")
    p.add_argument("--output",required=True,type=Path)
    p.add_argument("--workdir",required=True,type=Path)
    pick=p.add_mutually_exclusive_group()
    pick.add_argument("--pr",type=int,action="append",help="pilot only; omit for all verified designs")
    pick.add_argument("--candidate",type=Path,help="reviewed local candidate preview; never official rank")
    p.add_argument("--jobs",type=int,default=2,choices=range(1,5))
    p.add_argument("--source-commit",help="CI checked-out source SHA")
    args=p.parse_args()
    exe=shutil.which(args.yosys)
    require(exe,"Yosys unavailable")
    exe=str(Path(exe).resolve())
    require(sha(Path(exe).read_bytes())==YOSYS_SHA and sha(Path(exe).with_name("yosys-abc").read_bytes())==MAP_ABC_SHA,"unmatched pinned native mapping binaries")
    abc=shutil.which(args.abc);require(abc,"independent ABC unavailable")
    abc=str(Path(abc).resolve());require(sha(Path(abc).read_bytes())==CEC_ABC_SHA,"unmatched pinned independent CEC binary")
    work=args.workdir.resolve();work.mkdir(parents=True,exist_ok=False)
    env={"PATH":os.environ.get("PATH","/usr/bin:/bin"),"HOME":str(work),"XDG_CACHE_HOME":str(work/".cache"),"TMPDIR":str(work),"LANG":"C"}
    version=subprocess.run([exe,"-V"],env=env,capture_output=True,text=True,timeout=90,check=True).stdout.strip()
    require(re.match(r"Yosys 0\.33 \(git sha1 2584903a0",version),"unmatched Yosys build")
    rawlib=args.liberty.read_bytes();lib,filtered=parse_library(rawlib)
    require(sha(filtered)=="6ef9195cff8fa22bcf6bc69875ba7b7be53f927c2d7c423cce710d815a771377","filtered library drift")
    vector_masks()
    ref=(ROOT/"inference/dot8.sv").read_bytes();require(sha(ref)==REF_HASH,"reference hash changed")
    board=json.loads((ROOT/"docs/leaderboard.json").read_text());require(board["challenge"]=="inference-002" and board["baseline"]==4069,"board mismatch")
    sources=[(None,"rtl-ai",str(ROOT/"inference/dot8.sv"),REF_HASH,4069,None)]
    for row in board["records"]:
        if args.candidate: continue
        if args.pr and row["pr"] not in args.pr: continue
        require(row["exact_proof"] is True and row["negative_control"] is True and row["vectors"]==75540 and row["reference_sha256"]==REF_HASH and row["vectors_sha256"]=="10fdd1936a39fbfc1006889a8162b5be347cee37caa02ef5c6c587706f7d3b6a","unverified generic record")
        path=row["path"];require(re.fullmatch(r"submissions/[A-Za-z0-9][A-Za-z0-9_-]{0,79}/dot8\.sv",path),"bad candidate path")
        sources.append((row["pr"],row["author"],str(ROOT/path),row["rtl_sha256"],row["cells"],row["merge_sha"]))
    require(not args.pr or set(args.pr)=={p for p,*_ in sources if p is not None},"unknown PR")
    if args.candidate:
        local=args.candidate.resolve();sources.append((0,"local",str(local),sha(local.read_bytes()),None,None))
    source_commit=args.source_commit or subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True,timeout=10).strip()
    require(re.fullmatch(r"[0-9a-f]{40}",source_commit),"invalid source commit")
    result={"source_commit":source_commit,"schema_version":1,"challenge":"inference-001-gc-pilot","status":"provisional","mapping_version":"sky130hd-gc-v0.1",
            "library_url":LIB_URL,"library_sha256":LIB_SHA,"filtered_library_sha256":sha(filtered),
            "library_cells":len(lib),"nand2_cell":NAND,"nand2_area_um2":str(NAND_AREA),
            "yosys":version,"yosys_sha256":YOSYS_SHA,"mapping_abc_sha256":MAP_ABC_SHA,"abc_sha256":CEC_ABC_SHA,"mapping_script":SYNTH,"abc_script":ABC_SCRIPT,"generic_board_sha256":sha((ROOT/"docs/leaderboard.json").read_bytes()),"records":[]}
    def save(): args.output.write_text(json.dumps(result,indent=2)+"\n")
    def run_one(source):
        pr,author,path,expected,generic,merge=source
        row={"pr":pr,"author":author,"path":"local-candidate.sv" if pr==0 else str(Path(path).relative_to(ROOT)),"generic_cells":generic,"merge_sha":merge,"source_status":"reference" if pr is None else ("local preview only" if pr==0 else "verified Inference-002 source")}
        try:
            data=Path(path).read_bytes();require(sha(data)==expected,"RTL hash mismatch")
            row.update(evaluate(exe,abc,data,lib,filtered,work/("baseline" if pr is None else str(pr))))
        except (Rejected,subprocess.SubprocessError,OSError,ValueError,KeyError) as err:
            row.update({"error":str(err) if isinstance(err,Rejected) else type(err).__name__,"mapped_proof":None,"nand2_equivalent":None,"area_um2":None})
        return row
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        jobs={pool.submit(run_one,source):source[0] for source in sources}
        for future in as_completed(jobs):
            row=future.result()
            result["records"].append(row)
            result["records"].sort(key=lambda r:0 if r["pr"] is None else r["pr"])
            save()
            print(row["pr"],row.get("nand2_equivalent"),row.get("mapped_proof"),row.get("error",""),flush=True)
    baseline=next(r for r in result["records"] if r["pr"] is None)
    require(baseline.get("mapped_proof") is True and Decimal(baseline["nand2_equivalent"])==Decimal("6180"),"fixed reference GC did not reproduce; no eligible scoreboard")
    if not all(r.get("mapped_proof") is True for r in result["records"]): raise SystemExit(2)

if __name__=="__main__":
    main()
