#!/usr/bin/env python3
"""Generate manuscript tables from the frozen evidence snapshot; no model calls."""
from pathlib import Path
import json, argparse

ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument("--check", action="store_true")
args = parser.parse_args()
d = json.loads((ROOT / "replication/results_snapshot.json").read_text())
h, m = d["html"], d["mobile"]
arms = ["image_only", "raw_perception", "raw_perception_budget", "no_visual_feedback", "full"]
names = ["Image-only", "Raw perception", "Raw perception + feedback", "Structured, no visual feedback", "UniUI full"]
metrics = h["metrics"]
def num(arm, metric):
    return f'{metrics[metric]["means"][arm]:.6f}'
def table(caption, label, columns, header, rows, wide=False):
    env = "table*" if wide else "table"
    return "\n".join([
        rf"\begin{{{env}}}[t]", r"\centering\small", rf"\caption{{{caption}}}",
        rf"\label{{{label}}}", rf"\begin{{tabular}}{{{columns}}}", r"\toprule",
        header + r" \\", r"\midrule", *[r + r" \\" for r in rows],
        r"\bottomrule", r"\end{tabular}", rf"\end{{{env}}}", ""
    ])
outputs = {}
outputs["html_quality_table.tex"] = table(
    "HTML generation quality and render success. Success uses all 484 planned pages; image means use the same 441 jointly successful pages. Arrows indicate preferred direction.",
    "tab:html_quality", "lrrrrr",
    r"Condition & Rendered & Success (\%) & Gray SSIM $\uparrow$ & RGB SSIM $\uparrow$ & LPIPS $\downarrow$",
    [f'{name} & {h["arms"][a]["success"]}/484 & {h["arms"][a]["success_rate"]*100:.2f} & '
     + " & ".join(num(a,k) for k in ["ssim_gray_fullframe_v1","ssim_rgb_fullframe_v1","lpips_alex_v01"])
     for a,name in zip(arms,names)], True)
outputs["html_text_table.tex"] = table(
    "Text placement and line content on HTML pages rendered by all five conditions. Text-box IoU and line F1 use 439 pages. Center distance uses 438 pages and is normalized by the image diagonal.",
    "tab:html_text", "lrrrr",
    r"Condition & Text-box IoU $\uparrow$ & Center distance $\downarrow$ & Exact-line F1 $\uparrow$ & Soft-line F1 $\uparrow$",
    [name + " & " + " & ".join(num(a,k) for k in [
        "text_box_iou_coverage","matched_center_distance_diagonal",
        "exact_line_occurrence_f1","soft_line_text_f1"]) for a,name in zip(arms,names)], True)
mobile_arms = ["no_visual_feedback","full"]
outputs["mobile_success_table.tex"] = table(
    "Mobile renderability on all 228 planned sources. Initial DSL success means no logical structural correction plus renderability, not physical first-request success. Strict geometry is a separate DSL diagnostic.",
    "tab:mobile_success", "lrrrr",
    r"Condition & Rendered & Success (\%) & Initial DSL & Strict geometry",
    [name+f' & {m["summaries"][a]["render_success"]}/228 & {100*m["summaries"][a]["render_success"]/228:.2f} & '+
     (f'{m["summaries"][a]["first_generation_success"]}/228 & {m["summaries"][a]["strict_geometry_pass"]}/228' if a in mobile_arms else r'-- & --')
     for a,name in zip(arms,names)], True)
outputs["mobile_paired_table.tex"] = table(
    "Mobile quality on baseline-specific paired finite sets. Each entry is comparator / Full on exactly the same pages. Image n applies to SSIM/LPIPS; text n applies to IoU/center distance. Values across different comparator rows are not a common-five-arm comparison.",
    "tab:mobile_paired", "lrrllll",
    r"Comparator & Image n & Text n & RGB SSIM $\uparrow$ & LPIPS $\downarrow$ & Text-box IoU $\uparrow$ & Center dist. $\downarrow$",
    [name+f' & {m["comparisons"][a]["ssim_rgb_fullframe_v1"]["n"]} & {m["comparisons"][a]["text_box_iou_coverage"]["n"]} & '+
     ' & '.join(f'{m["comparisons"][a][k]["baseline"]:.4f} / {m["comparisons"][a][k]["full"]:.4f}' for k in
         ['ssim_rgb_fullframe_v1','lpips_alex_v01','text_box_iou_coverage','matched_center_distance_diagonal'])
     for a,name in zip(arms[:3],['Image-only','Raw perception','Raw + feedback'])], True)
outputs["mobile_feedback_table.tex"] = table(
    "Mobile feedback on shared initial DSLs. Image metrics use 214 paired renders; text-position metrics use 213. All 228 planned sources remain in the separate success denominator.",
    "tab:mobile_feedback", "lrrr",
    r"Metric & n & No feedback & Full",
    [name + f' & {m["comparisons"]["no_visual_feedback"][key]["n"]} & ' + " & ".join(f'{m["comparisons"]["no_visual_feedback"][key][a]:.6f}' for a in ['baseline','full'])
     for key,name in [
         ("ssim_rgb_fullframe_v1",r"RGB SSIM $\uparrow$"),("lpips_alex_v01",r"LPIPS $\downarrow$"),
         ("text_box_iou_coverage",r"Text-box IoU $\uparrow$"),
         ("matched_center_distance_diagonal",r"Center distance $\downarrow$")]])
all_names = {
"ssim_gray_fullframe_v1":"Gray SSIM",
"ssim_rgb_fullframe_v1":"RGB SSIM",
"character_multiset_f1":"Character F1",
"exact_line_occurrence_f1":"Exact-line F1",
"soft_line_text_f1":"Soft-line F1",
"text_box_iou_coverage":"Text-box IoU",
"matched_center_distance_diagonal":"Center distance",
"lpips_alex_v01":"LPIPS",
"ms_ssim_rgb":"MS-SSIM",
"mae_rgb_01":"MAE",
"rmse_rgb_01":"RMSE",
"psnr_rgb_db":"PSNR (dB)",
"deltaE2000_pixel_mean":"CIEDE2000 mean",
"deltaE2000_pixel_p95":"CIEDE2000 p95"}
rows=[]
for key,label in all_names.items():
    arrow=r"$\uparrow$" if metrics[key]["direction"]=="higher" else r"$\downarrow$"
    rows.append(label+" "+arrow+f' & {metrics[key]["n"]} & '+" & ".join(num(a,key) for a in arms))
outputs["html_all_metrics.tex"] = table(
    "All 14 HTML metrics in the 18 November snapshot. Column abbreviations are defined in the text; success is reported separately.",
    "tab:html_all", "lrrrrrr",
    "Metric & n & Image & Raw & Raw+FB & No-FB & Full", rows, True)
mobile_tables=[]
for comparator, name in zip(arms[:-1], names[:-1]):
    rows=[]
    for key,label in all_names.items():
        v=m['comparisons'][comparator][key]
        arrow=r"$\uparrow$" if metrics[key]["direction"]=="higher" else r"$\downarrow$"
        rows.append(label+' '+arrow+f' & {v["n"]} & {v["baseline"]:.6f} & {v["full"]:.6f} & {v["delta"]:+.6f}')
    mobile_tables.append(table('All 14 mobile metrics: '+name+' versus Full, paired on the stated finite n. Delta is Full minus comparator; lower is preferable for distance/error measures.',
        'tab:mobile_all_'+comparator,'lrrrr','Metric & n & Comparator & Full & Delta',rows,True))
outputs['mobile_all_metrics.tex']='\n'.join(mobile_tables)
outputs['mobile_strata_table.tex']=table(
    'Mobile source strata: all-planned renderability and paired comparison with raw perception + feedback. The 85-page English-language stratum reuses historical direct controls; 143-page historical-source subset denotes source provenance, not reused generated endpoints.',
    'tab:mobile_strata','lrrrrrr',r'Stratum & N & Image & Full & Paired n & RGB SSIM & LPIPS',
    [name+f' & {n} & {m["strata"][s]["summaries"]["image_only"]["render_success"]} & {m["strata"][s]["summaries"]["full"]["render_success"]} & '+
     str(m['strata'][s]['comparisons']['raw_perception_budget']['ssim_rgb_fullframe_v1']['n'])+' & '+
     ' & '.join(f'{m["strata"][s]["comparisons"]["raw_perception_budget"][k]["baseline"]:.4f} / {m["strata"][s]["comparisons"]["raw_perception_budget"][k]["full"]:.4f}' for k in ['ssim_rgb_fullframe_v1','lpips_alex_v01'])
     for s,name,n in [('new85','New English',85),('legacy143','Legacy sources',143)]],True)
outputs["results_macros.tex"] = "% Tables are generated from evidence/results_snapshot.json.\n"
for filename,text in outputs.items():
    path=ROOT/"replication/tables"/filename
    if args.check:
        if not path.exists() or path.read_text()!=text:
            raise SystemExit("OUTDATED GENERATED TABLE: "+filename)
    else:
        path.write_text(text)
print(("Checked" if args.check else "Generated")+f" {len(outputs)} evidence files; no experiments executed.")
