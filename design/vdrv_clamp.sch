v {xschem version=3.4.7 file_version=1.2
* sky130-buck VDRV clamp (issue #25): the VIN-derived gate-drive rail
* VDRV <= 5.0 V for VIN 3.0 .. 5.5 V, for spec row DEV / VABS and
* DR-0001 residual 2. A series-pass regulator: pfet_g5v0d10v5 pass device
* XM_PASS from VIN, a current-mirror OTA comparing the VDRV feedback
* divider against the external 1.20 V reference, and an on-die MIM
* capacitor. Below about 5 V of VIN the OTA rails low and the pass is a
* 2 ohm-class switch (VDRV follows VIN); above it the loop regulates
* VDRV = VREF * (1 + R_FA / R_FB). Every device is *_g5v0d10v5: every
* terminal that can see VIN, VDRV or the pass gate is on the 5 V family.
*
* Reused from 2AMLogic/sky130-ldo at e63c86f (design/ldo_3v3in_1v8out.sch):
* the R_BIAS / M_BIASN1 / M_BIASN2 / M_BIASP1 bias cell and the
* M_TAIL / M_IN1 / M_IN2 / M_MIR1..4 / M_MIRP1..2 OTA, topology and
* device sizes unchanged; R_BIAS lengthened (370 -> 740) for a lower
* quiescent current. New here: XM_PASS (re-sized), XR_FA / XR_FB
* (re-sized for 5.0 V), XC_VDRV, XM_EAPD. Not carried over: the LDO's
* enable, soft-start, current-limit and thermal cells and its Miller
* compensation (see design/README.md for why). Connectivity is entirely
* by net label (lab_pin / ipin / opin on every pin), no drawn wires.
* VGND is the die ground: every return (sources, bodies, resistor
* substrate terminals, divider foot, capacitor) goes to this pin, never
* to SPICE node 0, so the rail is referred to the caller's die ground.

G {}
K {type=subcircuit
format="@name @pinlist @symname"
template="name=x1"
}
V {}
S {}
E {}
B 5 -2620 -650 960 2400 istyle=3 color=10 fill=0 {}
C {devices/ipin.sym} -600 -200 0 0 {name=p_vin lab=VIN}
C {devices/ipin.sym} -600 -300 0 0 {name=p_vref lab=VREF}
C {devices/opin.sym} -600 -400 0 0 {name=p_vdrv lab=VDRV}
C {devices/iopin.sym} -600 -100 0 0 {name=p_vgnd lab=VGND}
C {sky130_fd_pr/res_xhigh_po.sym} -300 -200 0 0 {name=R_BIAS W=0.35 L=740 model=res_xhigh_po spiceprefix=X mult=1}
C {devices/lab_pin.sym} -300 -230 0 0 {name=p_r_bias_m lab=VIN}
C {devices/lab_pin.sym} -300 -170 0 0 {name=p_r_bias_p lab=NB}
C {devices/lab_pin.sym} -320 -200 0 0 {name=p_r_bias_b lab=VGND}
T {R_BIAS: res_xhigh_po W=0.35 L=740, ~1.9 Mohm (2.56 kohm/sq x 740 sq), sets I_BIAS = (VIN - V_NB)/R_BIAS: 1.2 uA at VIN 3.0 V, 2.5 uA at 5.5 V. sky130-ldo's 370-long body doubled for a lower clamp quiescent current (unallocated in DR-0001 sec. 5.2).} -260 -200 0 0 0.2 0.2 {}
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
mult=2
model=nfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} -280 -730 0 0 {name=p_m_biasn2_d lab=BIASP}
C {devices/lab_pin.sym} -320 -700 0 0 {name=p_m_biasn2_g lab=NB}
C {devices/lab_pin.sym} -280 -670 0 0 {name=p_m_biasn2_s lab=VGND}
C {devices/lab_pin.sym} -280 -700 0 0 {name=p_m_biasn2_b lab=VGND}
T {M_BIASN2: 1:2 NMOS mirror (two unit devices), sinks 2 I_BIAS from BIASP.} -260 -700 0 0 0.2 0.2 {}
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
T {M_BIASP1: diode-connected PMOS unit (W/L = 10) that BIASP biases; sources 2 I_BIAS from VIN.} -260 -1000 0 0 0.2 0.2 {}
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
T {M_TAIL: OTA tail, 2x the M_BIASP1 unit -> 4 I_BIAS (4.8 uA at VIN 3.0 V, 10 uA at 5.5 V).} 40 -1300 0 0 0.2 0.2 {}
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
C {devices/lab_pin.sym} -180 -2230 0 0 {name=p_m_mir2_d lab=EA_OUT}
C {devices/lab_pin.sym} -220 -2200 0 0 {name=p_m_mir2_g lab=EA_D1}
C {devices/lab_pin.sym} -180 -2170 0 0 {name=p_m_mir2_s lab=VGND}
C {devices/lab_pin.sym} -180 -2200 0 0 {name=p_m_mir2_b lab=VGND}
T {M_MIR2: pulls EA_OUT down with the FB-side current (pass device on).} -160 -2200 0 0 0.2 0.2 {}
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
C {devices/lab_pin.sym} 20 -2530 0 0 {name=p_m_eapd_d lab=EA_OUT}
C {devices/lab_pin.sym} -20 -2500 0 0 {name=p_m_eapd_g lab=NB}
C {devices/lab_pin.sym} 20 -2470 0 0 {name=p_m_eapd_s lab=VGND}
C {devices/lab_pin.sym} 20 -2500 0 0 {name=p_m_eapd_b lab=VGND}
T {M_EAPD: leakage-level pull-down (W=0.42 L=8, gate on the bias node NB) that defines EA_OUT low when the OTA is off during VIN start-up below the bias threshold. Negligible current once the OTA is alive.} 40 -2500 0 0 0.2 0.2 {}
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
T {M_PASS: series pass, pfet_g5v0d10v5, W_total = 100 um x mult 10 = 1.0 mm at L = 0.5 um (25 fingers of 4 um per group). Fully on below ~5 V VIN: R_on about 2.3 ohm (tt/27C) to 9.9 ohm (ss/125C) at VSG = 3.0 V from the DR-0001 appendix screening; about 2 pF of gate capacitance, which sets the OTA slew and the ramp overshoot (design/README.md).} 740 -1300 0 0 0.2 0.2 {}
C {sky130_fd_pr/res_xhigh_po.sym} 700 -1700 0 0 {name=R_FA W=0.35 L=519 model=res_xhigh_po spiceprefix=X mult=1}
C {devices/lab_pin.sym} 700 -1730 0 0 {name=p_r_fa_m lab=VDRV}
C {devices/lab_pin.sym} 700 -1670 0 0 {name=p_r_fa_p lab=FB}
C {devices/lab_pin.sym} 680 -1700 0 0 {name=p_r_fa_b lab=VGND}
T {R_FA: feedback divider upper leg, res_xhigh_po W=0.35 L=519, ~1.33 Mohm. With R_FB sets VDRV = VREF x (1 + R_FA/R_FB) = 1.20 V x (1 + 519/164) = 5.00 V.} 740 -1700 0 0 0.2 0.2 {}
C {sky130_fd_pr/res_xhigh_po.sym} 700 -1950 0 0 {name=R_FB W=0.35 L=164 model=res_xhigh_po spiceprefix=X mult=1}
C {devices/lab_pin.sym} 700 -1980 0 0 {name=p_r_fb_m lab=FB}
C {devices/lab_pin.sym} 700 -1920 0 0 {name=p_r_fb_p lab=VGND}
C {devices/lab_pin.sym} 680 -1950 0 0 {name=p_r_fb_b lab=VGND}
T {R_FB: feedback divider lower leg, res_xhigh_po W=0.35 L=164, ~0.42 Mohm; divider current ~1.2 uA at 5 V.} 740 -1950 0 0 0.2 0.2 {}
C {sky130_fd_pr/cap_mim_m3_1.sym} 700 -2250 0 0 {name=C_VDRV W=50 L=50 MF=20 model=cap_mim_m3_1 spiceprefix=X}
C {devices/lab_pin.sym} 700 -2220 0 0 {name=p_c_vdrv_c0 lab=VGND}
C {devices/lab_pin.sym} 700 -2280 0 0 {name=p_c_vdrv_c1 lab=VDRV}
T {C_VDRV: on-die MIM decoupling, cap_mim_m3_1 W=50 L=50 MF=20 = 50,000 um2, about 100 pF at 2 fF/um2 (DR-0001 sec. 4.1 density), about 0.05 mm2 against AREA. It sets the rail's pulsed-load ripple in regulation (delta V = Q_pulse / C) -- see design/README.md for the capacitor the 2 MHz gate charge actually needs.} 740 -2250 0 0 0.2 0.2 {}
