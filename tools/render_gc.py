#!/usr/bin/env python3
"""Validate a complete, timing-qualified GC replay and render a separate pilot board."""
import argparse,html,json,re
from decimal import Decimal
from pathlib import Path
from gc_judge import (ROOT,LIB_SHA,NAND_AREA,YOSYS_SHA,MAP_ABC_SHA,CEC_ABC_SHA,ABC_SCRIPT,SYNTH,
                      REF_HASH,sha,require)
from gc_timing import TOOL_BINARY_SHA,TECH_LEF_SHA,CELL_LEF_SHA

REPO="https://github.com/rtl-ai/silicon-arena"
BOARD=ROOT/"docs/leaderboard.json"
VECTOR_SHA="10fdd1936a39fbfc1006889a8162b5be347cee37caa02ef5c6c587706f7d3b6a"
def decimal(v):
    require(isinstance(v,str) and re.fullmatch(r"-?\d+(\.\d+)?",v),"invalid decimal")
    return Decimal(v)
def eligible(r):
    t=r["timing"]
    return r["mapped_proof"] is True and t["timing_pass"] is True and t["electrical_pass"] is True
def validate(data,board_raw):
    require(data["schema_version"]==1 and data["challenge"]=="inference-001-gc-pilot" and data["mapping_version"]=="sky130hd-gc-v0.1","wrong GC schema")
    require(re.fullmatch(r"[0-9a-f]{40}",data["source_commit"]),"source commit missing")
    require(data["generic_board_sha256"]==sha(board_raw),"generic board changed; re-evaluate")
    require(data["library_sha256"]==LIB_SHA and decimal(data["nand2_area_um2"])==NAND_AREA and data["filtered_library_sha256"]=="6ef9195cff8fa22bcf6bc69875ba7b7be53f927c2d7c423cce710d815a771377","library drift")
    require(data["yosys_sha256"]==YOSYS_SHA and data["mapping_abc_sha256"]==MAP_ABC_SHA and data["abc_sha256"]==CEC_ABC_SHA and data["mapping_script"]==SYNTH and data["abc_script"]==ABC_SCRIPT,"mapping tool drift")
    t=data["timing_contract"]
    require(t["period_ns"]=="10" and t["input_transition_ns"]=="0.100" and t["output_load_pf"]=="0.005" and t["tool_binary_sha256"]==TOOL_BINARY_SHA and t["tech_lef_sha256"]==TECH_LEF_SHA and t["cell_lef_sha256"]==CELL_LEF_SHA,"timing contract drift")
    board=json.loads(board_raw);gold={r["pr"]:r for r in board["records"]}
    seen=set();baseline=None;records=[]
    for r in data["records"]:
        pr=r["pr"];require(pr not in seen,"duplicate GC record");seen.add(pr)
        require(r.get("mapped_proof") is True and r.get("mapped_simulation_pass") is True and r.get("negative_control_rejected") is True and r.get("mapped_simulation_vectors")==75540 and r.get("vectors_sha256")==VECTOR_SHA,"missing verified map")
        require(r.get("mapped_cec") is True and re.fullmatch(r"[0-9a-f]{64}",r["formal_negative_log_sha256"]),"missing formal mapping/negative control")
        require(re.fullmatch(r"[0-9a-f]{64}",r["mapped_sha256"]) and re.fullmatch(r"[0-9a-f]{64}",r["rtl_sha256"]),"invalid digest")
        area=decimal(r["area_um2"]);gc=decimal(r["nand2_equivalent"])
        require(area>0 and gc>0 and abs(area/NAND_AREA-gc)<Decimal("0.000000000000000001"),"GC/area mismatch")
        tm=r["timing"];require(tm.get("endpoint_count")==32 and tm["period_ns"]=="10" and tm["input_transition_ns"]=="0.100" and tm["output_load_pf_per_port"]=="0.005" and tm["post_route"] is False,"incomplete or changed timing")
        ws,wns,tns,delay=[decimal(tm[k]) for k in ("worst_slack_ns","wns_ns","tns_ns","critical_path_ns")]
        require(wns==min(ws,Decimal(0)) and tns<=0 and delay==Decimal(10)-ws and delay>0,"timing inconsistency")
        require(tm["timing_pass"] is (ws>=0 and tns==0),"invalid timing status")
        require(all(type(tm[k]) is int and tm[k]>=0 for k in ("max_slew_violations","max_capacitance_violations")) and tm["electrical_pass"] is (tm["max_slew_violations"]==tm["max_capacitance_violations"]==0),"invalid electrical status")
        if pr is None:
            require(r["rtl_sha256"]==REF_HASH and r["path"]=="inference/dot8.sv" and r["generic_cells"]==4069 and gc==6180 and eligible(r),"reference mismatch")
            baseline=r
        else:
            require(type(pr) is int and pr in gold,"unexpected PR");g=gold[pr]
            require(r["author"]==g["author"] and r["path"]==g["path"] and r["merge_sha"]==g["merge_sha"] and r["rtl_sha256"]==g["rtl_sha256"] and r["generic_cells"]==g["cells"],"source mismatch")
            require(r["preabc_polynomial_exact"] is True,"pre-ABC exact proof not established")
            require(g["exact_proof"] is True and g["negative_control"] is True and g["vectors"]==75540,"generic verification missing")
            records.append(r)
    require(baseline is not None and seen==set(gold)|{None},"incomplete GC replay")
    # Qualified rows first, then observed but ineligible rows ordered by exact area.
    records.sort(key=lambda r:(not eligible(r),decimal(r["area_um2"]),r["pr"]))
    rank=0;last=None;n=0
    for r in records:
        r["eligible"]=eligible(r)
        r["delta_gc_percent"]=str((decimal(r["nand2_equivalent"])/decimal(baseline["nand2_equivalent"])-1)*100)
        if r["eligible"]:
            n+=1
            a=decimal(r["area_um2"])
            if a!=last:rank=n;last=a
            r["qualified_rank"]=rank
        else:r["qualified_rank"]=None
    return baseline,records

def n(v,places=2): return f"{Decimal(v):,.{places}f}"
def row_fields(r):
    t=r["timing"]
    status="Qualified" if eligible(r) else ("Timing + electrical fail" if not t["timing_pass"] and not t["electrical_pass"] else "Timing fail" if not t["timing_pass"] else "Electrical fail")
    return [str(r.get("qualified_rank") or "—"),r["author"],str(r["generic_cells"]),n(r["nand2_equivalent"]),
            n(Decimal(r["nand2_equivalent"])/1000,3),n(r["area_um2"]),n(t["critical_path_ns"],3),
            n(t["worst_slack_ns"],3),n(t["tns_ns"],3),str(t["max_slew_violations"]),str(t["max_capacitance_violations"]),status]
def render(data,baseline,records):
    heads=["Qualified rank","Contributor","Generic cells","GC","kGC","Area (µm²)","Delay (ns)","Worst slack (ns)","TNS (ns)","Slew violations","Cap violations","Status","PR"]
    ref=dict(baseline,qualified_rank=None)
    rows=[ref]+records
    cells=[row_fields(r)+(["Reference"] if r["pr"] is None else [f"[#{r['pr']}]({REPO}/pull/{r['pr']})"]) for r in rows]
    cells[0][-2]="Reference (not ranked)"
    md=["# SiliconArena — SKY130HD GC & timing pilot","","[Live generic arena](https://rtl-ai.github.io/silicon-arena/arena.html) · [Machine-readable GC data](docs/gc-results.json) · [Protocol](research/inference-001-gc.md)","",
        "**Pilot, not an alteration of Inference-002.** GC = standard-cell area / 3.7536 µm² (NAND2_1); kGC = GC / 1,000. Only 10 ns TT pre-layout timing and electrical-rule compliant designs rank. No measured silicon or post-route PPA.","",
        f"Reference: {n(baseline['nand2_equivalent'])} GC; {n(baseline['timing']['critical_path_ns'],3)} ns. Qualified external designs: {sum(eligible(r) for r in records)}/{len(records)}.","",
        "| "+" | ".join(heads)+" |","|"+"|".join(["---"]*len(heads))+"|"]
    md += ["| "+" | ".join(x)+" |" for x in cells]
    md += ["","Original entries and Inference-002 rankings remain intact. Failing GC rows show measurements, not new official ranks. All area scores replayed mapped equivalence and 75,540 deterministic vectors; TT timing results are not physical signoff.",""]
    esc=html.escape
    lines=["<!doctype html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'><title>SiliconArena — GC and timing pilot</title><link rel='stylesheet' href='arena.css'></head><body>",
           "<header><div class='wrap nav'><a class='logo' href='index.html'>SiliconArena</a><nav><a href='arena.html'>Generic rankings</a><a href='#method'>Method</a></nav></div></header><main class='wrap'>",
           "<section class='hero'><div><span class='tag'>Inference–001 · qualification pilot</span><h1>Gate count.<br>Timing matters.</h1><p>Exact same dot8 designs, re-evaluated at SKY130HD TT 1.80 V / 25 °C. 10 ns virtual clock, zero I/O delays, 0.100 ns input transition, 5 fF per output. No clock tree, layout, wire parasitics or silicon claims.</p></div></section>",
           f"<section><h2>Qualified: {sum(eligible(r) for r in records)} of {len(records)} external designs</h2><p>Reference: {n(baseline['nand2_equivalent'])} GC. Ranking requires nonnegative worst slack, zero TNS, zero max slew and capacitance violations. Ineligible rows are retained below for comparison.</p><div class='scroll' tabindex='0'><table><thead><tr>"+
           "".join(f"<th>{esc(h)}</th>" for h in heads)+"</tr></thead><tbody>"]
    for r in rows:
        values=row_fields(r)
        if r["pr"] is None: values[-1]="Reference (not ranked)"
        url=REPO+"/pull/"+str(r["pr"]) if r["pr"] is not None else ""
        lines.append("<tr>"+ "".join(f"<td>{esc(v)}</td>" for v in values)+
                     (f"<td><a href='{esc(url)}'>#{r['pr']}</a></td>" if url else "<td>Reference</td>")+"</tr>")
    lines += ["</tbody></table></div><p class='fine'>Exact area controls ranking; display rounding does not break ties. Worst slack can be positive. GC is NAND2-equivalent area, not physical cell count.</p></section>",
              f"<section id='method'><h2>Evidence</h2><p><a href='gc-results.json'>Mapped JSON metrics</a> · <a href='{REPO}/blob/main/research/inference-001-gc.md'>Protocol</a> · <a href='arena.html'>Unchanged generic leaderboard</a></p><p>Verified source snapshot: <code>{esc(data['source_commit'])}</code>. The current dataset is a pilot, separate from the existing official benchmark. No physical timing signoff.</p></section></main></body></html>"]
    return "\n".join(md),"\n".join(lines)+"\n"

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("results",type=Path);p.add_argument("--out",type=Path,default=ROOT)
    a=p.parse_args();data=json.loads(a.results.read_text())
    baseline,records=validate(data,BOARD.read_bytes())
    md,page=render(data,baseline,records)
    data["records"]=[baseline]+records
    data["qualified_external_count"]=sum(eligible(r) for r in records)
    (a.out/"docs").mkdir(parents=True,exist_ok=True)
    (a.out/"GC_LEADERBOARD.md").write_text(md)
    (a.out/"docs/gc.html").write_text(page)
    (a.out/"docs/gc-results.json").write_text(json.dumps(data,indent=2)+"\n")
    print(f"Rendered {len(records)} external designs; {data['qualified_external_count']} eligible")
if __name__=="__main__": main()
