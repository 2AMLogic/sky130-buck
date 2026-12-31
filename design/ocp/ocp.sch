v {xschem version=3.4.7 file_version=1.2
* sky130-buck high-side current-limit sense and comparator (issue #44). See design/ocp/README.md.
}
G {}
K {type=subcircuit
format="@name @pinlist @symname"
template="name=x1"
}
V {}
S {}
E {}
C {devices/iopin.sym} -600 0 0 0 {name=p_vin lab=VIN}
C {devices/ipin.sym} -600 60 0 0 {name=p_sw lab=SW}
C {devices/ipin.sym} -600 120 0 0 {name=p_hg lab=HG}
C {devices/ipin.sym} -600 180 0 0 {name=p_sgon lab=SGON}
C {devices/ipin.sym} -600 240 0 0 {name=p_iref lab=IREF}
C {devices/ipin.sym} -600 300 0 0 {name=p_ibias lab=IBIAS}
C {devices/opin.sym} -600 360 0 0 {name=p_oc lab=OC}
C {devices/iopin.sym} -600 420 0 0 {name=p_vgnd lab=VGND}
C {sky130_fd_pr/pfet_g5v0d10v5.sym} 0 -300 0 0 {name=XSENSE
L=0.5
W=10
nf=1
mult=1
model=pfet_g5v0d10v5
spiceprefix=X
format="@name @pinlist sky130_fd_pr__@model L=@L W=@W nf=@nf m=@mult"}
C {devices/lab_pin.sym} 20 -330 0 0 {name=l_XSENSE_t lab=VIN}
C {devices/lab_pin.sym} 20 -270 0 0 {name=l_XSENSE_bt lab=SD}
C {devices/lab_pin.sym} -20 -300 0 0 {name=l_XSENSE_g lab=SGON}
C {devices/lab_pin.sym} 20 -300 0 0 {name=l_XSENSE_b lab=VIN}
T {XSENSE: one unit finger of the main PMOS (W/nf = 10 um, L = 0.5 um) against XHS 30,000 um: nominal ratio 3000. Gate on the HS on-level SGON, always on. Same per-instance format as XHS (L, W, nf, m only).} 80 -300 0 0 0.2 0.2 {}
C {sky130_fd_pr/pfet_g5v0d10v5.sym} 0 -600 0 0 {name=M_SMP
L=0.5
W=20
nf=2
mult=1
model=pfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 20 -630 0 0 {name=l_M_SMP_t lab=SWS}
C {devices/lab_pin.sym} 20 -570 0 0 {name=l_M_SMP_bt lab=SW}
C {devices/lab_pin.sym} -20 -600 0 0 {name=l_M_SMP_g lab=HG}
C {devices/lab_pin.sym} 20 -600 0 0 {name=l_M_SMP_b lab=VIN}
T {M_SMP: samples SW only while HG is low (HS on).} 80 -600 0 0 0.2 0.2 {}
C {sky130_fd_pr/pfet_g5v0d10v5.sym} 0 -900 0 0 {name=M_BAL
L=0.5
W=20
nf=2
mult=1
model=pfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 20 -930 0 0 {name=l_M_BAL_t lab=SNS}
C {devices/lab_pin.sym} 20 -870 0 0 {name=l_M_BAL_bt lab=SD}
C {devices/lab_pin.sym} -20 -900 0 0 {name=l_M_BAL_g lab=SGON}
C {devices/lab_pin.sym} 20 -900 0 0 {name=l_M_BAL_b lab=VIN}
T {M_BAL: same switch in the sense leg, cancels the I_bias drop of M_SMP.} 80 -900 0 0 0.2 0.2 {}
C {sky130_fd_pr/pfet_g5v0d10v5.sym} 0 -1200 0 0 {name=M_PU
L=0.5
W=10
nf=1
mult=1
model=pfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 20 -1230 0 0 {name=l_M_PU_t lab=VIN}
C {devices/lab_pin.sym} 20 -1170 0 0 {name=l_M_PU_bt lab=SWS}
C {devices/lab_pin.sym} -20 -1200 0 0 {name=l_M_PU_g lab=HSON}
C {devices/lab_pin.sym} 20 -1200 0 0 {name=l_M_PU_b lab=VIN}
T {M_PU: holds SWS at VIN while the HS is off.} 80 -1200 0 0 0.2 0.2 {}
C {sky130_fd_pr/pfet_g5v0d10v5.sym} 0 -1500 0 0 {name=M_CGREF
L=1
W=20
nf=2
mult=1
model=pfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 20 -1530 0 0 {name=l_M_CGREF_t lab=SNS}
C {devices/lab_pin.sym} 20 -1470 0 0 {name=l_M_CGREF_bt lab=NREF}
C {devices/lab_pin.sym} -20 -1500 0 0 {name=l_M_CGREF_g lab=NREF}
C {devices/lab_pin.sym} 20 -1500 0 0 {name=l_M_CGREF_b lab=VIN}
T {M_CGREF: diode side of the common-gate pair, source on the sense node.} 80 -1500 0 0 0.2 0.2 {}
C {sky130_fd_pr/pfet_g5v0d10v5.sym} 0 -1800 0 0 {name=M_CGIN
L=1
W=20
nf=2
mult=1
model=pfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 20 -1830 0 0 {name=l_M_CGIN_t lab=SWS}
C {devices/lab_pin.sym} 20 -1770 0 0 {name=l_M_CGIN_bt lab=CMP}
C {devices/lab_pin.sym} -20 -1800 0 0 {name=l_M_CGIN_g lab=NREF}
C {devices/lab_pin.sym} 20 -1800 0 0 {name=l_M_CGIN_b lab=VIN}
T {M_CGIN: CMP falls when SWS drops below SNS (over-current).} 80 -1800 0 0 0.2 0.2 {}
C {sky130_fd_pr/nfet_g5v0d10v5.sym} 0 -2100 0 0 {name=M_BD
L=2
W=4
nf=1
mult=1
model=nfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 20 -2130 0 0 {name=l_M_BD_t lab=IBIAS}
C {devices/lab_pin.sym} 20 -2070 0 0 {name=l_M_BD_bt lab=VGND}
C {devices/lab_pin.sym} -20 -2100 0 0 {name=l_M_BD_g lab=IBIAS}
C {devices/lab_pin.sym} 20 -2100 0 0 {name=l_M_BD_b lab=VGND}
T {M_BD: diode for the external comparator bias current.} 80 -2100 0 0 0.2 0.2 {}
C {sky130_fd_pr/nfet_g5v0d10v5.sym} 0 -2400 0 0 {name=M_BREF
L=2
W=4
nf=1
mult=4
model=nfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 20 -2430 0 0 {name=l_M_BREF_t lab=NREF}
C {devices/lab_pin.sym} 20 -2370 0 0 {name=l_M_BREF_bt lab=VGND}
C {devices/lab_pin.sym} -20 -2400 0 0 {name=l_M_BREF_g lab=IBIAS}
C {devices/lab_pin.sym} 20 -2400 0 0 {name=l_M_BREF_b lab=VGND}
C {sky130_fd_pr/nfet_g5v0d10v5.sym} 0 -2700 0 0 {name=M_BIN
L=2
W=4
nf=1
mult=4
model=nfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 20 -2730 0 0 {name=l_M_BIN_t lab=CMP}
C {devices/lab_pin.sym} 20 -2670 0 0 {name=l_M_BIN_bt lab=VGND}
C {devices/lab_pin.sym} -20 -2700 0 0 {name=l_M_BIN_g lab=IBIAS}
C {devices/lab_pin.sym} 20 -2700 0 0 {name=l_M_BIN_b lab=VGND}
C {sky130_fd_pr/nfet_g5v0d10v5.sym} 0 -3000 0 0 {name=M_RD1
L=2
W=10
nf=1
mult=1
model=nfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 20 -3030 0 0 {name=l_M_RD1_t lab=NR1}
C {devices/lab_pin.sym} 20 -2970 0 0 {name=l_M_RD1_bt lab=VGND}
C {devices/lab_pin.sym} -20 -3000 0 0 {name=l_M_RD1_g lab=NR1}
C {devices/lab_pin.sym} 20 -3000 0 0 {name=l_M_RD1_b lab=VGND}
T {M_RD1/M_RD2: stacked diode input of the trip reference.} 80 -3000 0 0 0.2 0.2 {}
C {sky130_fd_pr/nfet_g5v0d10v5.sym} 0 -3300 0 0 {name=M_RD2
L=2
W=10
nf=1
mult=1
model=nfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 20 -3330 0 0 {name=l_M_RD2_t lab=IREF}
C {devices/lab_pin.sym} 20 -3270 0 0 {name=l_M_RD2_bt lab=NR1}
C {devices/lab_pin.sym} -20 -3300 0 0 {name=l_M_RD2_g lab=IREF}
C {devices/lab_pin.sym} 20 -3300 0 0 {name=l_M_RD2_b lab=VGND}
C {sky130_fd_pr/nfet_g5v0d10v5.sym} 0 -3600 0 0 {name=M_RO1
L=2
W=10
nf=1
mult=10
model=nfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 20 -3630 0 0 {name=l_M_RO1_t lab=NRC}
C {devices/lab_pin.sym} 20 -3570 0 0 {name=l_M_RO1_bt lab=VGND}
C {devices/lab_pin.sym} -20 -3600 0 0 {name=l_M_RO1_g lab=NR1}
C {devices/lab_pin.sym} 20 -3600 0 0 {name=l_M_RO1_b lab=VGND}
T {M_RO1/M_RO2: 1:10 cascode output sinking the trip current from the sense drain.} 80 -3600 0 0 0.2 0.2 {}
C {sky130_fd_pr/nfet_g5v0d10v5.sym} 0 -3900 0 0 {name=M_RO2
L=2
W=10
nf=1
mult=10
model=nfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 20 -3930 0 0 {name=l_M_RO2_t lab=SD}
C {devices/lab_pin.sym} 20 -3870 0 0 {name=l_M_RO2_bt lab=NRC}
C {devices/lab_pin.sym} -20 -3900 0 0 {name=l_M_RO2_g lab=IREF}
C {devices/lab_pin.sym} 20 -3900 0 0 {name=l_M_RO2_b lab=VGND}
C {sky130_fd_pr/pfet_g5v0d10v5.sym} 0 -4200 0 0 {name=M_IHGP
L=0.5
W=4
nf=1
mult=1
model=pfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 20 -4230 0 0 {name=l_M_IHGP_t lab=VIN}
C {devices/lab_pin.sym} 20 -4170 0 0 {name=l_M_IHGP_bt lab=HSON}
C {devices/lab_pin.sym} -20 -4200 0 0 {name=l_M_IHGP_g lab=HG}
C {devices/lab_pin.sym} 20 -4200 0 0 {name=l_M_IHGP_b lab=VIN}
C {sky130_fd_pr/nfet_g5v0d10v5.sym} 0 -4500 0 0 {name=M_IHGN
L=0.5
W=2
nf=1
mult=1
model=nfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 20 -4530 0 0 {name=l_M_IHGN_t lab=HSON}
C {devices/lab_pin.sym} 20 -4470 0 0 {name=l_M_IHGN_bt lab=VGND}
C {devices/lab_pin.sym} -20 -4500 0 0 {name=l_M_IHGN_g lab=HG}
C {devices/lab_pin.sym} 20 -4500 0 0 {name=l_M_IHGN_b lab=VGND}
C {sky130_fd_pr/pfet_g5v0d10v5.sym} 0 -4800 0 0 {name=M_IRAWP
L=0.5
W=4
nf=1
mult=1
model=pfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 20 -4830 0 0 {name=l_M_IRAWP_t lab=VIN}
C {devices/lab_pin.sym} 20 -4770 0 0 {name=l_M_IRAWP_bt lab=RAW}
C {devices/lab_pin.sym} -20 -4800 0 0 {name=l_M_IRAWP_g lab=CMP}
C {devices/lab_pin.sym} 20 -4800 0 0 {name=l_M_IRAWP_b lab=VIN}
C {sky130_fd_pr/nfet_g5v0d10v5.sym} 0 -5100 0 0 {name=M_IRAWN
L=0.5
W=2
nf=1
mult=1
model=nfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 20 -5130 0 0 {name=l_M_IRAWN_t lab=RAW}
C {devices/lab_pin.sym} 20 -5070 0 0 {name=l_M_IRAWN_bt lab=VGND}
C {devices/lab_pin.sym} -20 -5100 0 0 {name=l_M_IRAWN_g lab=CMP}
C {devices/lab_pin.sym} 20 -5100 0 0 {name=l_M_IRAWN_b lab=VGND}
C {sky130_fd_pr/pfet_g5v0d10v5.sym} 0 -5400 0 0 {name=M_BKP
L=0.5
W=4
nf=1
mult=1
model=pfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 20 -5430 0 0 {name=l_M_BKP_t lab=VIN}
C {devices/lab_pin.sym} 20 -5370 0 0 {name=l_M_BKP_bt lab=BKB}
C {devices/lab_pin.sym} -20 -5400 0 0 {name=l_M_BKP_g lab=HSON}
C {devices/lab_pin.sym} 20 -5400 0 0 {name=l_M_BKP_b lab=VIN}
T {M_BKP/M_BKN/C_BLANK: HSON rising discharges BKB slowly through the long M_BKN; HSON falling resets it quickly.} 80 -5400 0 0 0.2 0.2 {}
C {sky130_fd_pr/nfet_g5v0d10v5.sym} 0 -5700 0 0 {name=M_BKN
L=8
W=0.42
nf=1
mult=1
model=nfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 20 -5730 0 0 {name=l_M_BKN_t lab=BKB}
C {devices/lab_pin.sym} 20 -5670 0 0 {name=l_M_BKN_bt lab=VGND}
C {devices/lab_pin.sym} -20 -5700 0 0 {name=l_M_BKN_g lab=HSON}
C {devices/lab_pin.sym} 20 -5700 0 0 {name=l_M_BKN_b lab=VGND}
C {sky130_fd_pr/cap_mim_m3_1.sym} 0 -6000 0 0 {name=C_BLANK W=10 L=10 MF=1 model=cap_mim_m3_1 spiceprefix=X}
C {devices/lab_pin.sym} 0 -6030 0 0 {name=l_C_BLANK_1 lab=BKB}
C {devices/lab_pin.sym} 0 -5970 0 0 {name=l_C_BLANK_0 lab=VGND}
C {sky130_fd_pr/pfet_g5v0d10v5.sym} 0 -6300 0 0 {name=M_IBKP
L=0.5
W=4
nf=1
mult=1
model=pfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 20 -6330 0 0 {name=l_M_IBKP_t lab=VIN}
C {devices/lab_pin.sym} 20 -6270 0 0 {name=l_M_IBKP_bt lab=BLANKOK}
C {devices/lab_pin.sym} -20 -6300 0 0 {name=l_M_IBKP_g lab=BKB}
C {devices/lab_pin.sym} 20 -6300 0 0 {name=l_M_IBKP_b lab=VIN}
C {sky130_fd_pr/nfet_g5v0d10v5.sym} 0 -6600 0 0 {name=M_IBKN
L=0.5
W=2
nf=1
mult=1
model=nfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 20 -6630 0 0 {name=l_M_IBKN_t lab=BLANKOK}
C {devices/lab_pin.sym} 20 -6570 0 0 {name=l_M_IBKN_bt lab=VGND}
C {devices/lab_pin.sym} -20 -6600 0 0 {name=l_M_IBKN_g lab=BKB}
C {devices/lab_pin.sym} 20 -6600 0 0 {name=l_M_IBKN_b lab=VGND}
C {sky130_fd_pr/pfet_g5v0d10v5.sym} 0 -6900 0 0 {name=M_NAPA
L=0.5
W=4
nf=1
mult=1
model=pfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 20 -6930 0 0 {name=l_M_NAPA_t lab=VIN}
C {devices/lab_pin.sym} 20 -6870 0 0 {name=l_M_NAPA_bt lab=OCB}
C {devices/lab_pin.sym} -20 -6900 0 0 {name=l_M_NAPA_g lab=RAW}
C {devices/lab_pin.sym} 20 -6900 0 0 {name=l_M_NAPA_b lab=VIN}
C {sky130_fd_pr/pfet_g5v0d10v5.sym} 0 -7200 0 0 {name=M_NAPB
L=0.5
W=4
nf=1
mult=1
model=pfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 20 -7230 0 0 {name=l_M_NAPB_t lab=VIN}
C {devices/lab_pin.sym} 20 -7170 0 0 {name=l_M_NAPB_bt lab=OCB}
C {devices/lab_pin.sym} -20 -7200 0 0 {name=l_M_NAPB_g lab=BLANKOK}
C {devices/lab_pin.sym} 20 -7200 0 0 {name=l_M_NAPB_b lab=VIN}
C {sky130_fd_pr/nfet_g5v0d10v5.sym} 0 -7500 0 0 {name=M_NANA
L=0.5
W=4
nf=1
mult=1
model=nfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 20 -7530 0 0 {name=l_M_NANA_t lab=OCB}
C {devices/lab_pin.sym} 20 -7470 0 0 {name=l_M_NANA_bt lab=NAM}
C {devices/lab_pin.sym} -20 -7500 0 0 {name=l_M_NANA_g lab=RAW}
C {devices/lab_pin.sym} 20 -7500 0 0 {name=l_M_NANA_b lab=VGND}
C {sky130_fd_pr/nfet_g5v0d10v5.sym} 0 -7800 0 0 {name=M_NANB
L=0.5
W=4
nf=1
mult=1
model=nfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 20 -7830 0 0 {name=l_M_NANB_t lab=NAM}
C {devices/lab_pin.sym} 20 -7770 0 0 {name=l_M_NANB_bt lab=VGND}
C {devices/lab_pin.sym} -20 -7800 0 0 {name=l_M_NANB_g lab=BLANKOK}
C {devices/lab_pin.sym} 20 -7800 0 0 {name=l_M_NANB_b lab=VGND}
C {sky130_fd_pr/pfet_g5v0d10v5.sym} 0 -8100 0 0 {name=M_IOCP
L=0.5
W=8
nf=1
mult=1
model=pfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 20 -8130 0 0 {name=l_M_IOCP_t lab=VIN}
C {devices/lab_pin.sym} 20 -8070 0 0 {name=l_M_IOCP_bt lab=OC}
C {devices/lab_pin.sym} -20 -8100 0 0 {name=l_M_IOCP_g lab=OCB}
C {devices/lab_pin.sym} 20 -8100 0 0 {name=l_M_IOCP_b lab=VIN}
C {sky130_fd_pr/nfet_g5v0d10v5.sym} 0 -8400 0 0 {name=M_IOCN
L=0.5
W=4
nf=1
mult=1
model=nfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 20 -8430 0 0 {name=l_M_IOCN_t lab=OC}
C {devices/lab_pin.sym} 20 -8370 0 0 {name=l_M_IOCN_bt lab=VGND}
C {devices/lab_pin.sym} -20 -8400 0 0 {name=l_M_IOCN_g lab=OCB}
C {devices/lab_pin.sym} 20 -8400 0 0 {name=l_M_IOCN_b lab=VGND}
