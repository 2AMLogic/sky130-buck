v {xschem version=3.4.7 file_version=1.2
* sky130-buck VDRV clamp (issue #25): the VIN-derived gate-drive rail
* VDRV <= 5.0 V for VIN 3.0 .. 5.5 V, for spec row DEV / VABS and
* DR-0001 residual 2. A series-pass regulator: pfet_g5v0d10v5 pass device
* XM_PASS from VIN, a current-mirror OTA comparing the VDRV feedback
* divider against the external 1.20 V reference, and an on-die MIM
* capacitor. The pass-gate pull-up and series sink resistor provide
* dropout headroom against gate-drain capacitive feedthrough. A series
* RC from VDRV to EA_OUT compensates the pass stage. The divider sets
* a nominal 4.90 V regulation point. Every MOSFET is 5 V rated.
*
* The OTA and bias cell derive from 2AMLogic/sky130-ldo at e63c86f.
* Connectivity is by net label. All returns connect to the die VGND pin.
}

G {}
K {type=subcircuit
format="@name @pinlist @symname"
template="name=x1"
}
V {}
S {}
E {}
B 5 -2620 -650 960 2400 istyle=3 color=10 fill=0 {}
C {devices/opin.sym} -600 -400 0 0 {name=p_vdrv lab=VDRV}
C {devices/ipin.sym} -600 -300 0 0 {name=p_vref lab=VREF}
C {devices/ipin.sym} -600 -200 0 0 {name=p_vin lab=VIN}
C {devices/iopin.sym} -600 -100 0 0 {name=p_vgnd lab=VGND}
C {sky130_fd_pr/res_xhigh_po.sym} -300 -200 0 0 {name=R_BIAS W=0.35 L=4000 model=res_xhigh_po spiceprefix=X mult=1}
C {devices/lab_pin.sym} -300 -230 0 0 {name=p_r_bias_m lab=VIN}
C {devices/lab_pin.sym} -300 -170 0 0 {name=p_r_bias_p lab=NB}
C {devices/lab_pin.sym} -320 -200 0 0 {name=p_r_bias_b lab=VGND}
T {R_BIAS: Long xhigh poly resistor from VIN to NB sets the reference current.} -260 -200 0 0 0.2 0.2 {}
C {sky130_fd_pr/nfet_g5v0d10v5.sym} -300 -400 0 0 {name=M_BIASN1
L=1
W=4
nf=1
mult=1
model=nfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} -280 -430 0 0 {name=p_m_biasn1_d lab=NB}
C {devices/lab_pin.sym} -320 -400 0 0 {name=p_m_biasn1_g lab=NB}
C {devices/lab_pin.sym} -280 -370 0 0 {name=p_m_biasn1_s lab=VGND}
C {devices/lab_pin.sym} -280 -400 0 0 {name=p_m_biasn1_b lab=VGND}
T {M_BIASN1: diode-connected NMOS reference (sky130-ldo size L=1 W=4).} -260 -400 0 0 0.2 0.2 {}
C {sky130_fd_pr/nfet_g5v0d10v5.sym} -300 -700 0 0 {name=M_BIASN2
L=1
W=4
nf=1
mult=1
model=nfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} -280 -730 0 0 {name=p_m_biasn2_d lab=BIASP}
C {devices/lab_pin.sym} -320 -700 0 0 {name=p_m_biasn2_g lab=NB}
C {devices/lab_pin.sym} -280 -670 0 0 {name=p_m_biasn2_s lab=VGND}
C {devices/lab_pin.sym} -280 -700 0 0 {name=p_m_biasn2_b lab=VGND}
T {M_BIASN2: Unity mirror of the bias reference into BIASP.} -260 -700 0 0 0.2 0.2 {}
C {sky130_fd_pr/pfet_g5v0d10v5.sym} -300 -1000 0 0 {name=M_BIASP1
L=1
W=10
nf=2
mult=1
model=pfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} -280 -970 0 0 {name=p_m_biasp1_d lab=BIASP}
C {devices/lab_pin.sym} -320 -1000 0 0 {name=p_m_biasp1_g lab=BIASP}
C {devices/lab_pin.sym} -280 -1030 0 0 {name=p_m_biasp1_s lab=VIN}
C {devices/lab_pin.sym} -280 -1000 0 0 {name=p_m_biasp1_b lab=VIN}
T {M_BIASP1: Diode-connected PMOS biases the OTA tail.} -260 -1000 0 0 0.2 0.2 {}
C {sky130_fd_pr/pfet_g5v0d10v5.sym} 0 -1300 0 0 {name=M_TAIL
L=2
W=40
nf=8
mult=1
model=pfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 20 -1270 0 0 {name=p_m_tail_d lab=EA_TAIL}
C {devices/lab_pin.sym} -20 -1300 0 0 {name=p_m_tail_g lab=BIASP}
C {devices/lab_pin.sym} 20 -1330 0 0 {name=p_m_tail_s lab=VIN}
C {devices/lab_pin.sym} 20 -1300 0 0 {name=p_m_tail_b lab=VIN}
T {M_TAIL: OTA tail with twice the W/L of M_BIASP1.} 40 -1300 0 0 0.2 0.2 {}
C {sky130_fd_pr/pfet_g5v0d10v5.sym} -200 -1600 0 0 {name=M_IN1
L=2
W=10
nf=2
mult=1
model=pfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} -180 -1570 0 0 {name=p_m_in1_d lab=EA_D1}
C {devices/lab_pin.sym} -220 -1600 0 0 {name=p_m_in1_g lab=FB}
C {devices/lab_pin.sym} -180 -1630 0 0 {name=p_m_in1_s lab=EA_TAIL}
C {devices/lab_pin.sym} -180 -1600 0 0 {name=p_m_in1_b lab=VIN}
T {M_IN1: OTA '+' input = FB (the VDRV divider tap).} -160 -1600 0 0 0.2 0.2 {}
C {sky130_fd_pr/pfet_g5v0d10v5.sym} 200 -1600 0 0 {name=M_IN2
L=2
W=10
nf=2
mult=1
model=pfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 220 -1570 0 0 {name=p_m_in2_d lab=EA_D2}
C {devices/lab_pin.sym} 180 -1600 0 0 {name=p_m_in2_g lab=VREF}
C {devices/lab_pin.sym} 220 -1630 0 0 {name=p_m_in2_s lab=EA_TAIL}
C {devices/lab_pin.sym} 220 -1600 0 0 {name=p_m_in2_b lab=VIN}
T {M_IN2: OTA '-' input = VREF (1.20 V, the block reference; assumed, see design/README.md).} 240 -1600 0 0 0.2 0.2 {}
C {sky130_fd_pr/nfet_g5v0d10v5.sym} -200 -1900 0 0 {name=M_MIR1
L=4
W=10
nf=2
mult=1
model=nfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} -180 -1930 0 0 {name=p_m_mir1_d lab=EA_D1}
C {devices/lab_pin.sym} -220 -1900 0 0 {name=p_m_mir1_g lab=EA_D1}
C {devices/lab_pin.sym} -180 -1870 0 0 {name=p_m_mir1_s lab=VGND}
C {devices/lab_pin.sym} -180 -1900 0 0 {name=p_m_mir1_b lab=VGND}
T {M_MIR1: diode side of the OTA NMOS mirror load.} -160 -1900 0 0 0.2 0.2 {}
C {sky130_fd_pr/nfet_g5v0d10v5.sym} 200 -1900 0 0 {name=M_MIR3
L=4
W=10
nf=2
mult=1
model=nfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 220 -1930 0 0 {name=p_m_mir3_d lab=EA_D2}
C {devices/lab_pin.sym} 180 -1900 0 0 {name=p_m_mir3_g lab=EA_D2}
C {devices/lab_pin.sym} 220 -1870 0 0 {name=p_m_mir3_s lab=VGND}
C {devices/lab_pin.sym} 220 -1900 0 0 {name=p_m_mir3_b lab=VGND}
T {M_MIR3: diode side of the VREF-branch turnaround mirror.} 240 -1900 0 0 0.2 0.2 {}
C {sky130_fd_pr/nfet_g5v0d10v5.sym} -200 -2200 0 0 {name=M_MIR2
L=4
W=10
nf=2
mult=1
model=nfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} -180 -2230 0 0 {name=p_m_mir2_d lab=EA_SINK}
C {devices/lab_pin.sym} -220 -2200 0 0 {name=p_m_mir2_g lab=EA_D1}
C {devices/lab_pin.sym} -180 -2170 0 0 {name=p_m_mir2_s lab=VGND}
C {devices/lab_pin.sym} -180 -2200 0 0 {name=p_m_mir2_b lab=VGND}
T {M_MIR2: FB-side current sink drives the pass gate through R_SINK.} -160 -2200 0 0 0.2 0.2 {}
C {sky130_fd_pr/nfet_g5v0d10v5.sym} 200 -2200 0 0 {name=M_MIR4
L=4
W=10
nf=2
mult=1
model=nfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 220 -2230 0 0 {name=p_m_mir4_d lab=PB}
C {devices/lab_pin.sym} 180 -2200 0 0 {name=p_m_mir4_g lab=EA_D2}
C {devices/lab_pin.sym} 220 -2170 0 0 {name=p_m_mir4_s lab=VGND}
C {devices/lab_pin.sym} 220 -2200 0 0 {name=p_m_mir4_b lab=VGND}
T {M_MIR4: turns the VREF-side current around into PB.} 240 -2200 0 0 0.2 0.2 {}
C {sky130_fd_pr/pfet_g5v0d10v5.sym} 200 -2500 0 0 {name=M_MIRP1
L=4
W=20
nf=4
mult=1
model=pfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 220 -2470 0 0 {name=p_m_mirp1_d lab=PB}
C {devices/lab_pin.sym} 180 -2500 0 0 {name=p_m_mirp1_g lab=PB}
C {devices/lab_pin.sym} 220 -2530 0 0 {name=p_m_mirp1_s lab=VIN}
C {devices/lab_pin.sym} 220 -2500 0 0 {name=p_m_mirp1_b lab=VIN}
T {M_MIRP1: PMOS diode of the second turnaround.} 240 -2500 0 0 0.2 0.2 {}
C {sky130_fd_pr/pfet_g5v0d10v5.sym} 400 -2500 0 0 {name=M_MIRP2
L=4
W=20
nf=4
mult=1
model=pfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 420 -2470 0 0 {name=p_m_mirp2_d lab=EA_OUT}
C {devices/lab_pin.sym} 380 -2500 0 0 {name=p_m_mirp2_g lab=PB}
C {devices/lab_pin.sym} 420 -2530 0 0 {name=p_m_mirp2_s lab=VIN}
C {devices/lab_pin.sym} 420 -2500 0 0 {name=p_m_mirp2_b lab=VIN}
T {M_MIRP2: pull-up of the push-pull node EA_OUT (source at VIN), so the pass gate can be driven to VIN - Vsg and the pass turned off. EA_OUT rises when FB > VREF: negative feedback.} 440 -2500 0 0 0.2 0.2 {}
C {sky130_fd_pr/nfet_g5v0d10v5.sym} 0 -2500 0 0 {name=M_EAPD
L=8
W=0.42
nf=1
mult=1
model=nfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 20 -2530 0 0 {name=p_m_eapd_d lab=EA_SINK}
C {devices/lab_pin.sym} -20 -2500 0 0 {name=p_m_eapd_g lab=NB}
C {devices/lab_pin.sym} 20 -2470 0 0 {name=p_m_eapd_s lab=VGND}
C {devices/lab_pin.sym} 20 -2500 0 0 {name=p_m_eapd_b lab=VGND}
T {M_EAPD: Weak pull-down at EA_SINK while the OTA starts.} 40 -2500 0 0 0.2 0.2 {}
C {sky130_fd_pr/pfet_g5v0d10v5.sym} 700 -1300 0 0 {name=M_PASS
L=0.5
W=100
nf=25
mult=10
model=pfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 720 -1270 0 0 {name=p_m_pass_d lab=VDRV}
C {devices/lab_pin.sym} 680 -1300 0 0 {name=p_m_pass_g lab=EA_OUT}
C {devices/lab_pin.sym} 720 -1330 0 0 {name=p_m_pass_s lab=VIN}
C {devices/lab_pin.sym} 720 -1300 0 0 {name=p_m_pass_b lab=VIN}
T {M_PASS: series pass, pfet_g5v0d10v5, W_total = 100 um x mult 10 = 1.0 mm at L = 0.5 um (25 fingers of 4 um per group). In dropout the pass-gate floor reduces VSG. See design/README.md for the clamp sizing and measured baseline.} 740 -1300 0 0 0.2 0.2 {}
C {sky130_fd_pr/res_high_po.sym} 700 -1700 0 0 {name=R_FA W=0.35 L=14680 model=res_high_po spiceprefix=X mult=1}
C {devices/lab_pin.sym} 700 -1730 0 0 {name=p_r_fa_m lab=VDRV}
C {devices/lab_pin.sym} 700 -1670 0 0 {name=p_r_fa_p lab=FB}
C {devices/lab_pin.sym} 680 -1700 0 0 {name=p_r_fa_b lab=VGND}
T {R_FA: Upper feedback leg. The nominal 14680/4760 ratio gives 4.90 V at VREF = 1.20 V.} 740 -1700 0 0 0.2 0.2 {}
C {sky130_fd_pr/res_high_po.sym} 700 -1950 0 0 {name=R_FB W=0.35 L=4760 model=res_high_po spiceprefix=X mult=1}
C {devices/lab_pin.sym} 700 -1980 0 0 {name=p_r_fb_m lab=FB}
C {devices/lab_pin.sym} 700 -1920 0 0 {name=p_r_fb_p lab=VGND}
C {devices/lab_pin.sym} 680 -1950 0 0 {name=p_r_fb_b lab=VGND}
T {R_FB: Lower feedback leg. The long matched-width resistors limit divider current.} 740 -1950 0 0 0.2 0.2 {}
C {sky130_fd_pr/cap_mim_m3_1.sym} 700 -2250 0 0 {name=C_VDRV W=50 L=50 MF=80 model=cap_mim_m3_1 spiceprefix=X}
C {devices/lab_pin.sym} 700 -2220 0 0 {name=p_c_vdrv_c0 lab=VGND}
C {devices/lab_pin.sym} 700 -2280 0 0 {name=p_c_vdrv_c1 lab=VDRV}
T {C_VDRV: 80 on-die MIM units of 50 x 50 um. Nominal 400 pF, 0.20 mm2 plate area.} 740 -2250 0 0 0.2 0.2 {}
C {sky130_fd_pr/res_xhigh_po.sym} -850 -650 0 0 {name=R_PULL W=0.35 L=5600 model=res_xhigh_po spiceprefix=X mult=1}
C {devices/lab_pin.sym} -850 -680 0 0 {name=p_r_pull_m lab=VIN}
C {devices/lab_pin.sym} -850 -620 0 0 {name=p_r_pull_p lab=EA_OUT}
C {devices/lab_pin.sym} -870 -650 0 0 {name=p_r_pull_b lab=VGND}
T {R_PULL: Keeps current in the drop across R_SINK in dropout.} -810 -650 0 0 0.2 0.2 {}
C {sky130_fd_pr/res_xhigh_po.sym} -850 -950 0 0 {name=R_SINK W=0.35 L=560 model=res_xhigh_po spiceprefix=X mult=1}
C {devices/lab_pin.sym} -850 -980 0 0 {name=p_r_sink_m lab=EA_OUT}
C {devices/lab_pin.sym} -850 -920 0 0 {name=p_r_sink_p lab=EA_SINK}
C {devices/lab_pin.sym} -870 -950 0 0 {name=p_r_sink_b lab=VGND}
T {R_SINK: Isolates the mirror drains from pass-gate feedthrough.} -810 -950 0 0 0.2 0.2 {}
C {sky130_fd_pr/res_high_po.sym} -850 -1250 0 0 {name=R_ZERO W=0.35 L=275 model=res_high_po spiceprefix=X mult=1}
C {devices/lab_pin.sym} -850 -1280 0 0 {name=p_r_zero_m lab=EA_OUT}
C {devices/lab_pin.sym} -850 -1220 0 0 {name=p_r_zero_p lab=COMP}
C {devices/lab_pin.sym} -870 -1250 0 0 {name=p_r_zero_b lab=VGND}
T {R_ZERO: Series resistance for the pass-stage compensation capacitor.} -810 -1250 0 0 0.2 0.2 {}
C {sky130_fd_pr/cap_mim_m3_1.sym} -850 -1550 0 0 {name=C_COMP W=40 L=50 MF=2 model=cap_mim_m3_1 spiceprefix=X}
C {devices/lab_pin.sym} -850 -1520 0 0 {name=p_c_comp_c0 lab=COMP}
C {devices/lab_pin.sym} -850 -1580 0 0 {name=p_c_comp_c1 lab=VDRV}
T {C_COMP: 8 pF nominal from the rail through R_ZERO to the pass gate.} -810 -1550 0 0 0.2 0.2 {}
C {sky130_fd_pr/cap_mim_m3_1.sym} -850 -1850 0 0 {name=C_FF W=35 L=40 MF=1 model=cap_mim_m3_1 spiceprefix=X}
C {devices/lab_pin.sym} -850 -1820 0 0 {name=p_c_ff_c0 lab=FB}
C {devices/lab_pin.sym} -850 -1880 0 0 {name=p_c_ff_c1 lab=VDRV}
T {C_FF: 2.8 pF across R_FA adds phase lead around the no-load crossover.} -810 -1850 0 0 0.2 0.2 {}
