#!/usr/bin/env python3
"""Pre-layout STA qualification of the exact GC-scored SKY130 mapped netlist.

A fixed virtual clock, zero I/O delays, 0.100 ns input transition and 5 fF per
output port; no clock tree, placement, routing, parasitics or signoff claims.
The provisional period is frozen using the reference only (ceil to 5 ns).
"""
from pathlib import Path
import argparse,json,os,re,shutil,subprocess
from decimal import Decimal,ROUND_CEILING
from concurrent.futures import ThreadPoolExecutor,as_completed
from gc_judge import parse_library,load_netlist,require,sha,Rejected,LIB_SHA

TOOL_VERSION="26Q4-4911-gb6acd764df"
TOOL_BINARY_SHA="80ffda0f309cb67fba8c966f85cec5f4dcdbe66fa1480f23300f57960b03585d"
PACKAGE_SHA="95ae17bed5599601e8b5212aca6e972682f8b5ddec5188e4d54e089bbff02ffa"
TOOL_URL="https://github.com/The-OpenROAD-Project/OpenROAD/releases/download/26Q4-4911-gb6acd764df/openroad_26Q4-4911-gb6acd764df_amd64.deb"
SLEW="0.100"
LOAD="0.005" # pF (Liberty units)
STEP=Decimal("5")
TARGET=Decimal("10")
TECH_LEF_SHA="8e99b4e8b016db0713029ebcae6b2cc2aedd9c2c49682e2f23521dd0b1a2085e"
CELL_LEF_SHA="957ab0ab4e7a7ae260efd356ed39e5355f18331140f7797c609cd603b75554fe"

def write_verilog(m,inputs,drivers,lib,path):
    def net(n):
        return "1'b"+n if isinstance(n,str) else "w"+str(n)
    lines=["module dot8(input [63:0] a, input [63:0] b, output [31:0] result);"]
    lines += [f"wire {net(n)};" for n in inputs+list(drivers)]
    lines += [f"assign {net(n)} = {'a' if i<64 else 'b'}[{i%64}];" for i,n in enumerate(inputs)]
    for i,(n,(typ,con)) in enumerate(drivers.items()):
        pinmap=dict(con);pinmap[lib[typ]["output"]]=n
        lines.append(typ+f" g{i}("+", ".join(f".{pin}({net(v)})" for pin,v in pinmap.items())+");")
    lines += [f"assign result[{i}] = {net(n)};" for i,n in enumerate(m["ports"]["result"]["bits"])]
    lines.append("endmodule")
    path.write_text("\n".join(lines)+"\n")

def setup(period):
    return f"""read_lef tech.lef
read_lef cells.lef
read_liberty cells.lib
read_verilog mapped.v
link_design dot8
if {{[llength [all_inputs]] != 128 || [llength [all_outputs]] != 32}} {{ error "wrong port count" }}
create_clock -name VIRTUAL -period {period}
set_input_delay -clock VIRTUAL 0 [all_inputs]
set_output_delay -clock VIRTUAL 0 [all_outputs]
set_input_transition {SLEW} [all_inputs]
set_load {LOAD} [all_outputs]
puts "ARENA_SETUP [check_setup -no_input_delay -no_output_delay -unconstrained_endpoints -loops]"
report_worst_slack -max -digits 6
report_tns -max -digits 6
report_checks -from [all_inputs] -to [all_outputs] -path_delay max -group_path_count 64 -endpoint_path_count 1 -format json > paths.json
report_check_types -max_slew -violators -digits 6 > slew.rpt
report_check_types -max_capacitance -violators -digits 6 > cap.rpt
puts "ARENA_STA_COMPLETE"
exit
"""

def timing(exe,work,lib,record,period,tag,tech_lef,cell_lef):
    path=work/"mapped.json"
    require(sha(path.read_bytes())==record["mapped_sha256"],"mapped netlist hash mismatch")
    m,inputs,drivers,counts=load_netlist(path,lib)
    require(dict(counts)==record["cell_types"],"mapped cell counts changed")
    require(sha((work/"cells.lib").read_bytes())=="6ef9195cff8fa22bcf6bc69875ba7b7be53f927c2d7c423cce710d815a771377","STA Liberty mismatch")
    (work/"tech.lef").write_bytes(tech_lef)
    (work/"cells.lef").write_bytes(cell_lef)
    write_verilog(m,inputs,drivers,lib,work/"mapped.v")
    (work/"timing.tcl").write_text(setup(period))
    env={"PATH":"/usr/bin:/bin","HOME":str(work),"LANG":"C","TMPDIR":str(work)}
    r=subprocess.run([exe,"-no_init","-exit","timing.tcl"],cwd=work,env=env,capture_output=True,timeout=90)
    log=r.stdout+r.stderr
    (work/f"timing-{tag}.log").write_bytes(log)
    text=log.decode(errors="replace")
    require(r.returncode==0 and "ARENA_STA_COMPLETE" in text and not re.search(r"(?m)^\s*(?:Error:|\[ERROR) ",text),"STA execution failed")
    require("ARENA_SETUP 1" in text,"unconstrained or invalid setup")
    def metric(pattern):
        match=re.search(pattern,text,re.I)
        require(match is not None,"missing STA metric")
        return Decimal(match.group(1))
    slack=metric(r"worst slack(?: max)?\s+(-?[0-9.]+)")
    tns=metric(r"(?m)^tns(?: max)?\s+(-?[0-9.]+)")
    paths=json.loads((work/"paths.json").read_text())
    # Exact JSON path schema is version-pinned. All 32 output endpoints must be covered.
    checks=paths.get("checks",[])
    endpoints={x.get("endpoint") for x in checks}
    require(endpoints=={f"result[{i}]" for i in range(32)},"not all output endpoints constrained")
    slew=(work/"slew.rpt").read_text();cap=(work/"cap.rpt").read_text()
    # OpenSTA prints one '(VIOLATED)' row per violating pin in these reports.
    def violations(s): return len(re.findall(r"\(VIOLATED\)",s))
    sc,cc=violations(slew),violations(cap)
    result={"period_ns":str(period),"input_transition_ns":SLEW,"output_load_pf_per_port":LOAD,
            "worst_slack_ns":str(slack),"wns_ns":str(min(slack,Decimal(0))),"tns_ns":str(tns),
            "critical_path_ns":str(period-slack),"endpoint_count":len(endpoints),
            "max_slew_violations":sc,"max_capacitance_violations":cc,
            "timing_pass":slack>=0 and tns==0,"electrical_pass":sc==0 and cc==0,
            "timing_log_sha256":sha(log),"paths_sha256":sha((work/"paths.json").read_bytes()),
            "slew_sha256":sha(slew.encode()),"cap_sha256":sha(cap.encode()),
            "post_route":False}
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--results",required=True,type=Path)
    p.add_argument("--workdir",required=True,type=Path)
    p.add_argument("--liberty",required=True,type=Path)
    p.add_argument("--openroad",required=True)
    p.add_argument("--tech-lef",required=True,type=Path)
    p.add_argument("--cell-lef",required=True,type=Path)
    p.add_argument("--output",required=True,type=Path)
    p.add_argument("--jobs",type=int,default=2,choices=range(1,5))
    args=p.parse_args();exe=shutil.which(args.openroad);require(exe,"OpenROAD unavailable")
    exe=str(Path(exe).resolve());require(sha(Path(exe).read_bytes())==TOOL_BINARY_SHA,"OpenROAD binary mismatch")
    version=subprocess.check_output([exe,"-version"],text=True,timeout=10).strip();require(version==TOOL_VERSION,"OpenROAD version mismatch")
    lib,_=parse_library(args.liberty.read_bytes())
    tech_lef=args.tech_lef.read_bytes();cell_lef=args.cell_lef.read_bytes()
    require(sha(tech_lef)==TECH_LEF_SHA and sha(cell_lef)==CELL_LEF_SHA,"LEF version mismatch")
    data=json.loads(args.results.read_text())
    require(data["library_sha256"]==LIB_SHA,"library mismatch")
    baseline=next(r for r in data["records"] if r["pr"] is None)
    require(baseline["mapped_proof"] is True,"reference not qualified")
    ref=timing(exe,args.workdir.resolve()/"baseline",lib,baseline,Decimal(1000),"reference-calibration",tech_lef,cell_lef)
    period=(Decimal(ref["critical_path_ns"])/STEP).to_integral_value(rounding=ROUND_CEILING)*STEP
    require(period==TARGET and abs(Decimal(ref["critical_path_ns"])-Decimal("7.613708"))<Decimal("0.001"),"fixed reference timing did not reproduce")
    period=TARGET
    data["timing_contract"]={"openroad":version,"tool_binary_sha256":TOOL_BINARY_SHA,"tool_package_sha256":PACKAGE_SHA,"tool_url":TOOL_URL,
             "period_ns":str(period),"tech_lef_sha256":TECH_LEF_SHA,"cell_lef_sha256":CELL_LEF_SHA,"calibration_reference_delay_ns":ref["critical_path_ns"],
             "policy":"Reference delay rounded up to next 5 ns; before candidate STA; single TT corner, no parasitics",
             "input_transition_ns":SLEW,"output_load_pf":LOAD}
    print("Reference calibration",ref["critical_path_ns"],"ns; frozen target",period,flush=True)
    def one(row):
        if row.get("mapped_proof") is not True: return {"timing_pass":False,"error":"mapped proof unavailable"}
        try: return timing(exe,args.workdir.resolve()/("baseline" if row["pr"] is None else str(row["pr"])),lib,row,period,"fixed",tech_lef,cell_lef)
        except (Rejected,OSError,ValueError,KeyError,subprocess.SubprocessError) as exc:
            return {"timing_pass":False,"error":str(exc)}
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        futures={pool.submit(one,row):row for row in data["records"]}
        for future in as_completed(futures):
            row=futures[future];row["timing"]=future.result()
            print(row["pr"],row["timing"].get("critical_path_ns"),row["timing"].get("wns_ns"),row["timing"].get("timing_pass"),row["timing"].get("error",""),flush=True)
            args.output.write_text(json.dumps(data,indent=2)+"\n")
    b=next(r for r in data["records"] if r["pr"] is None)
    require(b["timing"].get("timing_pass") is True and b["timing"].get("electrical_pass") is True,"reference fails fixed timing/electrical contract")
    if any(r["timing"].get("error") for r in data["records"]): raise SystemExit(2)
if __name__=="__main__": main()
