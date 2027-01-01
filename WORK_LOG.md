# Work Log

Chronological record of completed work in this repository, maintained by the Guide role.

Entries are grouped by date, newest first. Each entry references the merged PR or closed issue.

<!-- Maintained automatically by the Guide triage agent. -->

## Archives

## Entries

### 2026-12-31

- **PR #68**: sim(ocp): publish the complete current-limit characterization (#44)
- **PR #67**: Reject out-of-order oscillator samples before measurement
- **PR #66**: Share SPICE device parameter parsing between buck benches
- **PR #65**: Share graded point conversion for characterization records
- **PR #64**: Share PVT subset validation across VIN and VDDC grids
- **PR #63**: refactor: share klt sim fleet submission across three benches
- **PR #60**: fix: bound and resume current-limit characterization jobs
- **PR #50**: Add high-side current-limit sense and comparator (partial characterization, #44)
- **PR #55**: Revise the VDRV clamp: remove DC overshoot, cut ripple and IQ (#45)
- **Issue #44** (closed): Complete high-side current-limit characterization
- **Issue #52** (closed): Reuse the shared wrdata reader for oscillator waveforms
- **Issue #61** (closed): Share device parameter parsing and MOS override checks across the half bridge and error amplifier
- **Issue #38** (closed): Share the graded point conversion for power-stage and error-amplifier records
- **Issue #58** (closed): Use one PVT subset validator for the VIN and VDDC grids
- **Issue #57** (closed): Share klt fleet submission across the half bridge and amplifier benches
- **Issue #45** (closed): Revise the gate-drive rail clamp to remove the DC overshoot and cut its ripple

### 2026-12-30

- **PR #51**: Record the #42 oscillator and PWM ramp characterization across C-full
- **Issue #42** (closed): Characterize the 2 MHz oscillator and PWM ramp across C-full

### 2026-12-29

- **PR #48**: Add gate drivers with level shift, dead-time interlock, VSSH rail and bench (#43)
- **PR #49**: Add 2 MHz oscillator and PWM ramp with 5-bit trim, and its bench (#42)
- **PR #47**: Power-switch tile and full-width arrays: R_on with metal included (#46)
- **PR #41**: Feedforward type-III loop study and averaged vs ideal-switch load ramps (#40)
- **Issue #43** (closed): Design the high-side and low-side gate drivers with level shift and dead time
- **Issue #46** (closed): Draw a repeatable power-switch tile and measure on-resistance with metal included
- **Issue #40** (closed): Complete type-III loop study with VIN-feedforward PWM ramp and matched averaged vs. ideal-switch 1 A/us load-ramp comparison

### 2026-12-28

- **PR #37**: Share the non-finite JSON constant hook between limits and testbench manifests
- **PR #36**: Use ordered worker returns in the simulation grid runner
- **PR #35**: design(error_amp): PMOS-input error amplifier and its characterization at the 0.6 V tap
- **PR #34**: design: draw the half bridge and characterize it over C-full
- **PR #33**: design: VDRV gate-drive rail clamp, benches and records (closes #25)
- **PR #32**: layout(smoke): run the PDK's sky130A.lydrc with FEOL on and record the thick-oxide DRC
- **PR #31**: wip(sim): averaged type-III loop-gain model and spec 0.4 contact analysis (#26)
- **PR #17**: Close T1 item 10: wire package.json scripts, attest repo hygiene, commit signoff report
- **Issue #15** (closed): Close T1 item 10: wire the package.json scripts, attest repo hygiene and commit a graded signoff report
- **Issue #24** (closed): Draw the power stage from the sizing in DR-0001 and measure on-resistance and gate charge over the 60 corners
- **Issue #25** (closed): Design the gate-drive rail clamp that keeps the power gates at or below 5.0 V for VIN from 3.0 to 5.5 V
- **Issue #26** (closed): Choose the type-III compensation with an averaged converter model and show the margins over the external-part range
- **Issue #27** (closed): Run the PDK's own KLayout deck on the 5 V device smoke, so the thick-oxide rules are checked
- **Issue #28** (closed): Design the error amplifier for the 0.6 V feedback point and measure its offset, gain and supply current
- **Issue #29** (closed): Share the non-finite JSON constant hook between simulation limits and testbench manifests
- **Issue #30** (closed): Use ordered worker returns in the simulation grid runner

### 2026-12-27

- **PR #22**: refactor(sim): resolve the smoke's corner selection once
- **Issue #21** (closed): Resolve smoke corners once for grid selection and library checks

### 2026-12-26

- **PR #18**: spec: state the VACC continuous-range rule once and fix the load-step clause (DR-0002)
- **Issue #8** (closed): spec: align gain-margin proof threshold and VACC coverage wording in the ratified grading conventions

### 2026-12-25

- **PR #19**: layout: pin klt 0.10.10, check the pin, and prove 5 V device recognition with a DRC/LVS smoke
- **Issue #14** (closed): Choose a real klt layout pin, check it, and prove 5 V device recognition with a DRC/LVS smoke
- **PR #6**: docs: add target spec and ratifying decision record DR-0001
- **Issue #1** (closed): Draft and ratify the target spec

### 2026-12-21

- **PR #12**: docs: write the roadmap

### 2026-12-17

- **PR #10**: Bump Repo Skills 0.29.15 -> 0.29.20

### 2026-12-16

- **PR #7**: feat: add sky130 buck measurement helpers, LC fixture and smoke bench
- **Issue #3** (closed): Bootstrap block-specific simulation and verification harness extensions

### 2026-12-15

- **PR #5**: chore: add signoff manifest, CI workflow and repo-hygiene checks
- **Issue #2** (closed): Bootstrap T1 item 10 signoff manifest and CI workflow
