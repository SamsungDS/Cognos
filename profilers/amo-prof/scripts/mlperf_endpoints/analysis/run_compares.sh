#!/bin/bash
# Build amoprof comparison reports from existing analyze outputs (testhost201).
cd /root/mlperf_l35; A=/opt/amoprof_venv/bin/amoprof; MP=/root/.cache/huggingface/hub/models--google--gemma-4-31b-it/snapshots/3548789868c5356dbf307c98e6f609007b82b3eb/config.json
mw(){ grep -m1 "Measured Start Time" $1 | awk '{print $4}'; }; me(){ grep -m1 "Measured End Time" $1 | awk '{print $4}'; }
pw(){ grep -m1 "$2 Start" $1 | awk '{print $NF}'; }; pe(){ grep -m1 "$2 End" $1 | awk '{print $NF}'; }
lw(){ grep -m1 "Start Time" $1 | awk '{print $NF}'; }; le(){ grep -m1 "End Time" $1 | awk '{print $NF}'; }
raw(){ ls -d $1/prom_run_*/raw | head -1; }
mkdir -p compare
# 1. Why L3.5 was idle, and what fixed it (30-min measured windows, curated Nex agentic, 32 sessions unless noted)
$A compare --model-path $MP --title "L3.5 participation: write_back vs write_through, lpm vs fcfs (Nex agentic, MLPerf-EndPoint)" --output-dir compare --output 1_write_policy_and_scheduling.html \
 --run "0.5.17 write_back lpm 225GB:$(raw amoprof_results_lpm):1795636968:1795638910" \
 --run "0.5.17 write_back fcfs 225GB:$(raw amoprof_results_fcfs):1795641027:1795643062" \
 --run "0.5.17 write_back lpm 778GB:$(raw amoprof_results_lpm778):1795646924:1795648845" \
 --run "0.5.19 write_back lpm 778GB:$(raw amoprof_results_v0519):1795651039:1795652979" \
 --run "0.5.19 write_through lpm 778GB:$(raw amoprof_results_v0519_wt_lpm778_11252118):$(mw run_v0519_wt_lpm778_11252118/run.out):$(me run_v0519_wt_lpm778_11252118/run.out)" \
 --run "0.5.19 write_through fcfs 778GB:$(raw amoprof_results_v0519_wt_fcfs778_11252213):$(mw run_v0519_wt_fcfs778_11252213/run.out):$(me run_v0519_wt_fcfs778_11252213/run.out)" \
 --run "0.5.19 write_through lpm 64sess L3.5:$(raw amoprof_results_v0519_wt_lpm778c64_11252316):$(mw run_v0519_wt_lpm778c64_11252316/run.out):$(me run_v0519_wt_lpm778c64_11252316/run.out)" \
 --run "0.5.19 write_through lpm 64sess no L3.5:$(raw amoprof_results_v0519_wt_lpmc64_noL35_11260219):$(mw run_v0519_wt_lpmc64_noL35_11260219/run.out):$(me run_v0519_wt_lpmc64_noL35_11260219/run.out)" > compare/1.log 2>&1; echo "compare 1 rc=$?"
# 2. Resume after restart (phase B windows)
R=""; for v in resume_l35_11260055:"BF16 + L3.5" resume_noL35_11260137:"BF16 no L3.5" resume_l35_fp8_11261002:"FP8 + L3.5" resume_noL35_fp8_11261045:"FP8 no L3.5"; do d=${v%%:*}; l=${v#*:}; R="$R --run \"$l:$(raw $d/amoprof):$(pw $d/phase_B.out 'Phase B'):$(pe $d/phase_B.out 'Phase B')\""; done
eval $A compare --model-path $MP --title "\"Resume after SGLang restart (L1/L2 wiped): with vs without L3.5\"" --output-dir compare --output 2_resume_after_restart.html $R > compare/2.log 2>&1; echo "compare 2 rc=$?"
# 3. Long-context agentic (LooGLE documents as shared system prompts)
R=""; for v in lc_loogle_agentic_long_override_11261521:"LONG L2x1 + L3.5" lc_loogle_agentic_long_noL35_11261608:"LONG L2x1 no L3.5" lc_loogle_agentic_long_l35_hr6_11261858:"LONG L2x1.85 + L3.5" lc_loogle_agentic_long_noL35_hr6_11261946:"LONG L2x1.85 no L3.5" lc_loogle_agentic_long_l35_hr6_timeout_11262031:"LONG L2x1.85 + L3.5 timeout" lc_loogle_agentic_override_11261655:"LooGLE 22K + L3.5" lc_loogle_agentic_noL35_11261739:"LooGLE 22K no L3.5"; do d=${v%%:*}; l=${v#*:}; R="$R --run \"$l:$(raw $d/amoprof):$(lw $d/run.out):$(le $d/run.out)\""; done
eval $A compare --model-path $MP --title "\"Long-context agentic (LooGLE in MLPerf-EndPoint format): L3.5 vs no L3.5, L2 size\"" --output-dir compare --output 3_long_context_loogle.html $R > compare/3.log 2>&1; echo "compare 3 rc=$?"
ls -la compare/*.html; grep -hiE "error|traceback" compare/*.log | head -5
