v {xschem version=3.4.7 file_version=1.2}
G {}
K {type=subcircuit
format="@name @pinlist @symname"
template="name=x1"
}
V {}
S {}
E {}
T {sky130-buck gate driver (issues #43, #72): 1.8 V input, level shifters, break-before-make interlock,
LS driver (0..VDRV), HS driver (VSSH..VIN) and the RC-compensated VSSH shunt regulator.
Connectivity is by net label. See design/README.md, "Gate drivers".} 0 -300 0 0 0.6 0.6 {}
C {devices/ipin.sym} -500 0 0 0 {name=p_PWM lab=PWM}
C {devices/iopin.sym} -500 60 0 0 {name=p_VIN lab=VIN}
C {devices/iopin.sym} -500 120 0 0 {name=p_VDRV lab=VDRV}
C {devices/iopin.sym} -500 180 0 0 {name=p_VDD18 lab=VDD18}
C {devices/iopin.sym} -500 240 0 0 {name=p_VREF lab=VREF}
C {devices/opin.sym} -500 300 0 0 {name=p_HG lab=HG}
C {devices/opin.sym} -500 360 0 0 {name=p_LG lab=LG}
C {devices/iopin.sym} -500 420 0 0 {name=p_VSSH lab=VSSH}
C {devices/iopin.sym} -500 480 0 0 {name=p_VGND lab=VGND}
C {sky130_fd_pr/pfet_01v8.sym} 0 0 0 0 {name=M_IN18_P
L=0.15
W=2
nf=1
mult=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=pfet_01v8
spiceprefix=X}
C {devices/lab_pin.sym} 20 -30 0 0 {name=l_M_IN18_P_t lab=VDD18}
C {devices/lab_pin.sym} 20 30 0 0 {name=l_M_IN18_P_b lab=PWMB}
C {devices/lab_pin.sym} -20 0 0 0 {name=l_M_IN18_P_g lab=PWM}
C {devices/lab_pin.sym} 20 0 0 0 {name=l_M_IN18_P_bk lab=VDD18}
C {sky130_fd_pr/nfet_01v8.sym} 520 0 0 0 {name=M_IN18_N
L=0.15
W=1
nf=1
mult=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=nfet_01v8
spiceprefix=X}
C {devices/lab_pin.sym} 540 -30 0 0 {name=l_M_IN18_N_t lab=PWMB}
C {devices/lab_pin.sym} 540 30 0 0 {name=l_M_IN18_N_b lab=VGND}
C {devices/lab_pin.sym} 500 0 0 0 {name=l_M_IN18_N_g lab=PWM}
C {devices/lab_pin.sym} 540 0 0 0 {name=l_M_IN18_N_bk lab=VGND}
C {sky130_fd_pr/nfet_g5v0d10v5.sym} 1040 0 0 0 {name=M_LS_N1
L=0.5
W=10
nf=1
mult=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=nfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 1060 -30 0 0 {name=l_M_LS_N1_t lab=LS_A}
C {devices/lab_pin.sym} 1060 30 0 0 {name=l_M_LS_N1_b lab=VGND}
C {devices/lab_pin.sym} 1020 0 0 0 {name=l_M_LS_N1_g lab=PWM}
C {devices/lab_pin.sym} 1060 0 0 0 {name=l_M_LS_N1_bk lab=VGND}
C {sky130_fd_pr/nfet_g5v0d10v5.sym} 1560 0 0 0 {name=M_LS_N2
L=0.5
W=10
nf=1
mult=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=nfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 1580 -30 0 0 {name=l_M_LS_N2_t lab=LS_B}
C {devices/lab_pin.sym} 1580 30 0 0 {name=l_M_LS_N2_b lab=VGND}
C {devices/lab_pin.sym} 1540 0 0 0 {name=l_M_LS_N2_g lab=PWMB}
C {devices/lab_pin.sym} 1580 0 0 0 {name=l_M_LS_N2_bk lab=VGND}
C {sky130_fd_pr/pfet_g5v0d10v5.sym} 2080 0 0 0 {name=M_LS_P1
L=1
W=1
nf=1
mult=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=pfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 2100 -30 0 0 {name=l_M_LS_P1_t lab=VDRV}
C {devices/lab_pin.sym} 2100 30 0 0 {name=l_M_LS_P1_b lab=LS_A}
C {devices/lab_pin.sym} 2060 0 0 0 {name=l_M_LS_P1_g lab=LS_B}
C {devices/lab_pin.sym} 2100 0 0 0 {name=l_M_LS_P1_bk lab=VDRV}
C {sky130_fd_pr/pfet_g5v0d10v5.sym} 2600 0 0 0 {name=M_LS_P2
L=1
W=1
nf=1
mult=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=pfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 2620 -30 0 0 {name=l_M_LS_P2_t lab=VDRV}
C {devices/lab_pin.sym} 2620 30 0 0 {name=l_M_LS_P2_b lab=LS_B}
C {devices/lab_pin.sym} 2580 0 0 0 {name=l_M_LS_P2_g lab=LS_A}
C {devices/lab_pin.sym} 2620 0 0 0 {name=l_M_LS_P2_bk lab=VDRV}
C {sky130_fd_pr/pfet_g5v0d10v5.sym} 3120 0 0 0 {name=M_INA_P
L=0.5
W=10
nf=1
mult=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=pfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 3140 -30 0 0 {name=l_M_INA_P_t lab=VDRV}
C {devices/lab_pin.sym} 3140 30 0 0 {name=l_M_INA_P_b lab=INB}
C {devices/lab_pin.sym} 3100 0 0 0 {name=l_M_INA_P_g lab=LS_B}
C {devices/lab_pin.sym} 3140 0 0 0 {name=l_M_INA_P_bk lab=VDRV}
C {sky130_fd_pr/nfet_g5v0d10v5.sym} 3640 0 0 0 {name=M_INA_N
L=0.5
W=4
nf=1
mult=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=nfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 3660 -30 0 0 {name=l_M_INA_N_t lab=INB}
C {devices/lab_pin.sym} 3660 30 0 0 {name=l_M_INA_N_b lab=VGND}
C {devices/lab_pin.sym} 3620 0 0 0 {name=l_M_INA_N_g lab=LS_B}
C {devices/lab_pin.sym} 3660 0 0 0 {name=l_M_INA_N_bk lab=VGND}
C {sky130_fd_pr/pfet_g5v0d10v5.sym} 0 220 0 0 {name=M_INC_P
L=0.5
W=10
nf=1
mult=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=pfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 20 190 0 0 {name=l_M_INC_P_t lab=VDRV}
C {devices/lab_pin.sym} 20 250 0 0 {name=l_M_INC_P_b lab=IN_H}
C {devices/lab_pin.sym} -20 220 0 0 {name=l_M_INC_P_g lab=INB}
C {devices/lab_pin.sym} 20 220 0 0 {name=l_M_INC_P_bk lab=VDRV}
C {sky130_fd_pr/nfet_g5v0d10v5.sym} 520 220 0 0 {name=M_INC_N
L=0.5
W=4
nf=1
mult=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=nfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 540 190 0 0 {name=l_M_INC_N_t lab=IN_H}
C {devices/lab_pin.sym} 540 250 0 0 {name=l_M_INC_N_b lab=VGND}
C {devices/lab_pin.sym} 500 220 0 0 {name=l_M_INC_N_g lab=INB}
C {devices/lab_pin.sym} 540 220 0 0 {name=l_M_INC_N_bk lab=VGND}
C {sky130_fd_pr/pfet_g5v0d10v5.sym} 1040 220 0 0 {name=M_LGDET_P
L=0.5
W=1.5
nf=1
mult=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=pfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 1060 190 0 0 {name=l_M_LGDET_P_t lab=VDRV}
C {devices/lab_pin.sym} 1060 250 0 0 {name=l_M_LGDET_P_b lab=LG_OFF}
C {devices/lab_pin.sym} 1020 220 0 0 {name=l_M_LGDET_P_g lab=LG}
C {devices/lab_pin.sym} 1060 220 0 0 {name=l_M_LGDET_P_bk lab=VDRV}
C {sky130_fd_pr/nfet_g5v0d10v5.sym} 1560 220 0 0 {name=M_LGDET_N
L=0.5
W=6
nf=1
mult=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=nfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 1580 190 0 0 {name=l_M_LGDET_N_t lab=LG_OFF}
C {devices/lab_pin.sym} 1580 250 0 0 {name=l_M_LGDET_N_b lab=VGND}
C {devices/lab_pin.sym} 1540 220 0 0 {name=l_M_LGDET_N_g lab=LG}
C {devices/lab_pin.sym} 1580 220 0 0 {name=l_M_LGDET_N_bk lab=VGND}
C {sky130_fd_pr/pfet_g5v0d10v5.sym} 2080 220 0 0 {name=M_DLYL1_P
L=4.0
W=1
nf=1
mult=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=pfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 2100 190 0 0 {name=l_M_DLYL1_P_t lab=VDRV}
C {devices/lab_pin.sym} 2100 250 0 0 {name=l_M_DLYL1_P_b lab=DL_L}
C {devices/lab_pin.sym} 2060 220 0 0 {name=l_M_DLYL1_P_g lab=LG_OFF}
C {devices/lab_pin.sym} 2100 220 0 0 {name=l_M_DLYL1_P_bk lab=VDRV}
C {sky130_fd_pr/nfet_g5v0d10v5.sym} 2600 220 0 0 {name=M_DLYL1_N
L=4.0
W=0.5
nf=1
mult=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=nfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 2620 190 0 0 {name=l_M_DLYL1_N_t lab=DL_L}
C {devices/lab_pin.sym} 2620 250 0 0 {name=l_M_DLYL1_N_b lab=VGND}
C {devices/lab_pin.sym} 2580 220 0 0 {name=l_M_DLYL1_N_g lab=LG_OFF}
C {devices/lab_pin.sym} 2620 220 0 0 {name=l_M_DLYL1_N_bk lab=VGND}
C {sky130_fd_pr/cap_mim_m3_1.sym} 3120 220 0 0 {name=C_DLL model=cap_mim_m3_1 W=7 L=6 MF=1 spiceprefix=X}
C {devices/lab_pin.sym} 3120 190 0 0 {name=l_C_DLL_c0 lab=DL_L}
C {devices/lab_pin.sym} 3120 250 0 0 {name=l_C_DLL_c1 lab=VGND}
C {sky130_fd_pr/pfet_g5v0d10v5.sym} 3640 220 0 0 {name=M_DLYL2_P
L=0.5
W=5
nf=1
mult=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=pfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 3660 190 0 0 {name=l_M_DLYL2_P_t lab=VDRV}
C {devices/lab_pin.sym} 3660 250 0 0 {name=l_M_DLYL2_P_b lab=LG_OK}
C {devices/lab_pin.sym} 3620 220 0 0 {name=l_M_DLYL2_P_g lab=DL_L}
C {devices/lab_pin.sym} 3660 220 0 0 {name=l_M_DLYL2_P_bk lab=VDRV}
C {sky130_fd_pr/nfet_g5v0d10v5.sym} 0 440 0 0 {name=M_DLYL2_N
L=0.5
W=2
nf=1
mult=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=nfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 20 410 0 0 {name=l_M_DLYL2_N_t lab=LG_OK}
C {devices/lab_pin.sym} 20 470 0 0 {name=l_M_DLYL2_N_b lab=VGND}
C {devices/lab_pin.sym} -20 440 0 0 {name=l_M_DLYL2_N_g lab=DL_L}
C {devices/lab_pin.sym} 20 440 0 0 {name=l_M_DLYL2_N_bk lab=VGND}
C {sky130_fd_pr/pfet_g5v0d10v5.sym} 520 440 0 0 {name=M_NDH_PA
L=0.5
W=4
nf=1
mult=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=pfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 540 410 0 0 {name=l_M_NDH_PA_t lab=VDRV}
C {devices/lab_pin.sym} 540 470 0 0 {name=l_M_NDH_PA_b lab=HS_ON_N}
C {devices/lab_pin.sym} 500 440 0 0 {name=l_M_NDH_PA_g lab=IN_H}
C {devices/lab_pin.sym} 540 440 0 0 {name=l_M_NDH_PA_bk lab=VDRV}
C {sky130_fd_pr/pfet_g5v0d10v5.sym} 1040 440 0 0 {name=M_NDH_PB
L=0.5
W=4
nf=1
mult=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=pfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 1060 410 0 0 {name=l_M_NDH_PB_t lab=VDRV}
C {devices/lab_pin.sym} 1060 470 0 0 {name=l_M_NDH_PB_b lab=HS_ON_N}
C {devices/lab_pin.sym} 1020 440 0 0 {name=l_M_NDH_PB_g lab=LG_OK}
C {devices/lab_pin.sym} 1060 440 0 0 {name=l_M_NDH_PB_bk lab=VDRV}
C {sky130_fd_pr/nfet_g5v0d10v5.sym} 1560 440 0 0 {name=M_NDH_NA
L=0.5
W=4
nf=1
mult=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=nfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 1580 410 0 0 {name=l_M_NDH_NA_t lab=HS_ON_N}
C {devices/lab_pin.sym} 1580 470 0 0 {name=l_M_NDH_NA_b lab=NDH_x}
C {devices/lab_pin.sym} 1540 440 0 0 {name=l_M_NDH_NA_g lab=IN_H}
C {devices/lab_pin.sym} 1580 440 0 0 {name=l_M_NDH_NA_bk lab=VGND}
C {sky130_fd_pr/nfet_g5v0d10v5.sym} 2080 440 0 0 {name=M_NDH_NB
L=0.5
W=4
nf=1
mult=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=nfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 2100 410 0 0 {name=l_M_NDH_NB_t lab=NDH_x}
C {devices/lab_pin.sym} 2100 470 0 0 {name=l_M_NDH_NB_b lab=VGND}
C {devices/lab_pin.sym} 2060 440 0 0 {name=l_M_NDH_NB_g lab=LG_OK}
C {devices/lab_pin.sym} 2100 440 0 0 {name=l_M_NDH_NB_bk lab=VGND}
C {sky130_fd_pr/pfet_g5v0d10v5.sym} 2600 440 0 0 {name=M_HGDET_P
L=0.5
W=3
nf=1
mult=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=pfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 2620 410 0 0 {name=l_M_HGDET_P_t lab=VDRV}
C {devices/lab_pin.sym} 2620 470 0 0 {name=l_M_HGDET_P_b lab=HSOFF_N}
C {devices/lab_pin.sym} 2580 440 0 0 {name=l_M_HGDET_P_g lab=HG_S}
C {devices/lab_pin.sym} 2620 440 0 0 {name=l_M_HGDET_P_bk lab=VDRV}
C {sky130_fd_pr/nfet_g5v0d10v5.sym} 3120 440 0 0 {name=M_HGDET_N
L=0.5
W=3
nf=1
mult=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=nfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 3140 410 0 0 {name=l_M_HGDET_N_t lab=HSOFF_N}
C {devices/lab_pin.sym} 3140 470 0 0 {name=l_M_HGDET_N_b lab=VGND}
C {devices/lab_pin.sym} 3100 440 0 0 {name=l_M_HGDET_N_g lab=HG_S}
C {devices/lab_pin.sym} 3140 440 0 0 {name=l_M_HGDET_N_bk lab=VGND}
C {sky130_fd_pr/pfet_g5v0d10v5.sym} 3640 440 0 0 {name=M_HGDET2_P
L=0.5
W=10
nf=1
mult=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=pfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 3660 410 0 0 {name=l_M_HGDET2_P_t lab=VDRV}
C {devices/lab_pin.sym} 3660 470 0 0 {name=l_M_HGDET2_P_b lab=R_A}
C {devices/lab_pin.sym} 3620 440 0 0 {name=l_M_HGDET2_P_g lab=HSOFF_N}
C {devices/lab_pin.sym} 3660 440 0 0 {name=l_M_HGDET2_P_bk lab=VDRV}
C {sky130_fd_pr/nfet_g5v0d10v5.sym} 0 660 0 0 {name=M_HGDET2_N
L=0.5
W=4
nf=1
mult=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=nfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 20 630 0 0 {name=l_M_HGDET2_N_t lab=R_A}
C {devices/lab_pin.sym} 20 690 0 0 {name=l_M_HGDET2_N_b lab=VGND}
C {devices/lab_pin.sym} -20 660 0 0 {name=l_M_HGDET2_N_g lab=HSOFF_N}
C {devices/lab_pin.sym} 20 660 0 0 {name=l_M_HGDET2_N_bk lab=VGND}
C {sky130_fd_pr/res_high_po.sym} 520 660 0 0 {name=R_SHT W=0.35 L=18 model=res_high_po spiceprefix=X mult=1}
C {devices/lab_pin.sym} 520 630 0 0 {name=l_R_SHT_p lab=HG}
C {devices/lab_pin.sym} 520 690 0 0 {name=l_R_SHT_m lab=HG_S}
C {devices/lab_pin.sym} 500 660 0 0 {name=l_R_SHT_bk lab=VGND}
C {sky130_fd_pr/res_high_po.sym} 1040 660 0 0 {name=R_SHB W=0.35 L=75 model=res_high_po spiceprefix=X mult=1}
C {devices/lab_pin.sym} 1040 630 0 0 {name=l_R_SHB_p lab=HG_S}
C {devices/lab_pin.sym} 1040 690 0 0 {name=l_R_SHB_m lab=VGND}
C {devices/lab_pin.sym} 1020 660 0 0 {name=l_R_SHB_bk lab=VGND}
C {sky130_fd_pr/res_high_po.sym} 1560 660 0 0 {name=R_DH W=0.35 L=480 model=res_high_po spiceprefix=X mult=1}
C {devices/lab_pin.sym} 1560 630 0 0 {name=l_R_DH_p lab=DL_H}
C {devices/lab_pin.sym} 1560 690 0 0 {name=l_R_DH_m lab=R_A}
C {devices/lab_pin.sym} 1540 660 0 0 {name=l_R_DH_bk lab=VGND}
C {sky130_fd_pr/res_high_po.sym} 2080 660 0 0 {name=R_DL W=0.35 L=480 model=res_high_po spiceprefix=X mult=1}
C {devices/lab_pin.sym} 2080 630 0 0 {name=l_R_DL_p lab=DL_L}
C {devices/lab_pin.sym} 2080 690 0 0 {name=l_R_DL_m lab=LG_OFF}
C {devices/lab_pin.sym} 2060 660 0 0 {name=l_R_DL_bk lab=VGND}
C {sky130_fd_pr/pfet_g5v0d10v5.sym} 2600 660 0 0 {name=M_DLYH1_P
L=4.0
W=1
nf=1
mult=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=pfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 2620 630 0 0 {name=l_M_DLYH1_P_t lab=VDRV}
C {devices/lab_pin.sym} 2620 690 0 0 {name=l_M_DLYH1_P_b lab=DL_H}
C {devices/lab_pin.sym} 2580 660 0 0 {name=l_M_DLYH1_P_g lab=R_A}
C {devices/lab_pin.sym} 2620 660 0 0 {name=l_M_DLYH1_P_bk lab=VDRV}
C {sky130_fd_pr/nfet_g5v0d10v5.sym} 3120 660 0 0 {name=M_DLYH1_N
L=4.0
W=0.5
nf=1
mult=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=nfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 3140 630 0 0 {name=l_M_DLYH1_N_t lab=DL_H}
C {devices/lab_pin.sym} 3140 690 0 0 {name=l_M_DLYH1_N_b lab=VGND}
C {devices/lab_pin.sym} 3100 660 0 0 {name=l_M_DLYH1_N_g lab=R_A}
C {devices/lab_pin.sym} 3140 660 0 0 {name=l_M_DLYH1_N_bk lab=VGND}
C {sky130_fd_pr/cap_mim_m3_1.sym} 3640 660 0 0 {name=C_DLH model=cap_mim_m3_1 W=7 L=7 MF=1 spiceprefix=X}
C {devices/lab_pin.sym} 3640 630 0 0 {name=l_C_DLH_c0 lab=DL_H}
C {devices/lab_pin.sym} 3640 690 0 0 {name=l_C_DLH_c1 lab=VGND}
C {sky130_fd_pr/pfet_g5v0d10v5.sym} 0 880 0 0 {name=M_DLYH2_P
L=0.5
W=5
nf=1
mult=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=pfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 20 850 0 0 {name=l_M_DLYH2_P_t lab=VDRV}
C {devices/lab_pin.sym} 20 910 0 0 {name=l_M_DLYH2_P_b lab=HG_OK}
C {devices/lab_pin.sym} -20 880 0 0 {name=l_M_DLYH2_P_g lab=DL_H}
C {devices/lab_pin.sym} 20 880 0 0 {name=l_M_DLYH2_P_bk lab=VDRV}
C {sky130_fd_pr/nfet_g5v0d10v5.sym} 520 880 0 0 {name=M_DLYH2_N
L=0.5
W=2
nf=1
mult=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=nfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 540 850 0 0 {name=l_M_DLYH2_N_t lab=HG_OK}
C {devices/lab_pin.sym} 540 910 0 0 {name=l_M_DLYH2_N_b lab=VGND}
C {devices/lab_pin.sym} 500 880 0 0 {name=l_M_DLYH2_N_g lab=DL_H}
C {devices/lab_pin.sym} 540 880 0 0 {name=l_M_DLYH2_N_bk lab=VGND}
C {sky130_fd_pr/pfet_g5v0d10v5.sym} 1040 880 0 0 {name=M_NDL_PA
L=0.5
W=4
nf=1
mult=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=pfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 1060 850 0 0 {name=l_M_NDL_PA_t lab=VDRV}
C {devices/lab_pin.sym} 1060 910 0 0 {name=l_M_NDL_PA_b lab=LS_N}
C {devices/lab_pin.sym} 1020 880 0 0 {name=l_M_NDL_PA_g lab=INB}
C {devices/lab_pin.sym} 1060 880 0 0 {name=l_M_NDL_PA_bk lab=VDRV}
C {sky130_fd_pr/pfet_g5v0d10v5.sym} 1560 880 0 0 {name=M_NDL_PB
L=0.5
W=4
nf=1
mult=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=pfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 1580 850 0 0 {name=l_M_NDL_PB_t lab=VDRV}
C {devices/lab_pin.sym} 1580 910 0 0 {name=l_M_NDL_PB_b lab=LS_N}
C {devices/lab_pin.sym} 1540 880 0 0 {name=l_M_NDL_PB_g lab=HG_OK}
C {devices/lab_pin.sym} 1580 880 0 0 {name=l_M_NDL_PB_bk lab=VDRV}
C {sky130_fd_pr/nfet_g5v0d10v5.sym} 2080 880 0 0 {name=M_NDL_NA
L=0.5
W=4
nf=1
mult=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=nfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 2100 850 0 0 {name=l_M_NDL_NA_t lab=LS_N}
C {devices/lab_pin.sym} 2100 910 0 0 {name=l_M_NDL_NA_b lab=NDL_x}
C {devices/lab_pin.sym} 2060 880 0 0 {name=l_M_NDL_NA_g lab=INB}
C {devices/lab_pin.sym} 2100 880 0 0 {name=l_M_NDL_NA_bk lab=VGND}
C {sky130_fd_pr/nfet_g5v0d10v5.sym} 2600 880 0 0 {name=M_NDL_NB
L=0.5
W=4
nf=1
mult=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=nfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 2620 850 0 0 {name=l_M_NDL_NB_t lab=NDL_x}
C {devices/lab_pin.sym} 2620 910 0 0 {name=l_M_NDL_NB_b lab=VGND}
C {devices/lab_pin.sym} 2580 880 0 0 {name=l_M_NDL_NB_g lab=HG_OK}
C {devices/lab_pin.sym} 2620 880 0 0 {name=l_M_NDL_NB_bk lab=VGND}
C {sky130_fd_pr/pfet_g5v0d10v5.sym} 3120 880 0 0 {name=M_LD1_P
L=0.5
W=15
nf=2
mult=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=pfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 3140 850 0 0 {name=l_M_LD1_P_t lab=VDRV}
C {devices/lab_pin.sym} 3140 910 0 0 {name=l_M_LD1_P_b lab=LD_1}
C {devices/lab_pin.sym} 3100 880 0 0 {name=l_M_LD1_P_g lab=LS_N}
C {devices/lab_pin.sym} 3140 880 0 0 {name=l_M_LD1_P_bk lab=VDRV}
C {sky130_fd_pr/nfet_g5v0d10v5.sym} 3640 880 0 0 {name=M_LD1_N
L=0.5
W=6
nf=1
mult=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=nfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 3660 850 0 0 {name=l_M_LD1_N_t lab=LD_1}
C {devices/lab_pin.sym} 3660 910 0 0 {name=l_M_LD1_N_b lab=VGND}
C {devices/lab_pin.sym} 3620 880 0 0 {name=l_M_LD1_N_g lab=LS_N}
C {devices/lab_pin.sym} 3660 880 0 0 {name=l_M_LD1_N_bk lab=VGND}
C {sky130_fd_pr/pfet_g5v0d10v5.sym} 0 1100 0 0 {name=M_LD2_P
L=0.5
W=80
nf=8
mult=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=pfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 20 1070 0 0 {name=l_M_LD2_P_t lab=VDRV}
C {devices/lab_pin.sym} 20 1130 0 0 {name=l_M_LD2_P_b lab=LD_2}
C {devices/lab_pin.sym} -20 1100 0 0 {name=l_M_LD2_P_g lab=LD_1}
C {devices/lab_pin.sym} 20 1100 0 0 {name=l_M_LD2_P_bk lab=VDRV}
C {sky130_fd_pr/nfet_g5v0d10v5.sym} 520 1100 0 0 {name=M_LD2_N
L=0.5
W=30
nf=3
mult=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=nfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 540 1070 0 0 {name=l_M_LD2_N_t lab=LD_2}
C {devices/lab_pin.sym} 540 1130 0 0 {name=l_M_LD2_N_b lab=VGND}
C {devices/lab_pin.sym} 500 1100 0 0 {name=l_M_LD2_N_g lab=LD_1}
C {devices/lab_pin.sym} 540 1100 0 0 {name=l_M_LD2_N_bk lab=VGND}
C {sky130_fd_pr/pfet_g5v0d10v5.sym} 1040 1100 0 0 {name=M_LD3_P
L=0.5
W=100
nf=10
mult=5
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=pfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 1060 1070 0 0 {name=l_M_LD3_P_t lab=VDRV}
C {devices/lab_pin.sym} 1060 1130 0 0 {name=l_M_LD3_P_b lab=LGP}
C {devices/lab_pin.sym} 1020 1100 0 0 {name=l_M_LD3_P_g lab=LD_2}
C {devices/lab_pin.sym} 1060 1100 0 0 {name=l_M_LD3_P_bk lab=VDRV}
C {sky130_fd_pr/nfet_g5v0d10v5.sym} 1560 1100 0 0 {name=M_LD3_N
L=0.5
W=100
nf=10
mult=7
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=nfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 1580 1070 0 0 {name=l_M_LD3_N_t lab=LG}
C {devices/lab_pin.sym} 1580 1130 0 0 {name=l_M_LD3_N_b lab=VGND}
C {devices/lab_pin.sym} 1540 1100 0 0 {name=l_M_LD3_N_g lab=LD_2}
C {devices/lab_pin.sym} 1580 1100 0 0 {name=l_M_LD3_N_bk lab=VGND}
C {sky130_fd_pr/pfet_g5v0d10v5.sym} 2080 1100 0 0 {name=M_HSB_P
L=0.5
W=10
nf=1
mult=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=pfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 2100 1070 0 0 {name=l_M_HSB_P_t lab=VDRV}
C {devices/lab_pin.sym} 2100 1130 0 0 {name=l_M_HSB_P_b lab=HS_ON}
C {devices/lab_pin.sym} 2060 1100 0 0 {name=l_M_HSB_P_g lab=HS_ON_N}
C {devices/lab_pin.sym} 2100 1100 0 0 {name=l_M_HSB_P_bk lab=VDRV}
C {sky130_fd_pr/nfet_g5v0d10v5.sym} 2600 1100 0 0 {name=M_HSB_N
L=0.5
W=4
nf=1
mult=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=nfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 2620 1070 0 0 {name=l_M_HSB_N_t lab=HS_ON}
C {devices/lab_pin.sym} 2620 1130 0 0 {name=l_M_HSB_N_b lab=VGND}
C {devices/lab_pin.sym} 2580 1100 0 0 {name=l_M_HSB_N_g lab=HS_ON_N}
C {devices/lab_pin.sym} 2620 1100 0 0 {name=l_M_HSB_N_bk lab=VGND}
C {sky130_fd_pr/pfet_g5v0d10v5.sym} 3120 1100 0 0 {name=M_DN_P1
L=0.5
W=12
nf=1
mult=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=pfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 3140 1070 0 0 {name=l_M_DN_P1_t lab=VIN}
C {devices/lab_pin.sym} 3140 1130 0 0 {name=l_M_DN_P1_b lab=Q_A}
C {devices/lab_pin.sym} 3100 1100 0 0 {name=l_M_DN_P1_g lab=HS_ON_N}
C {devices/lab_pin.sym} 3140 1100 0 0 {name=l_M_DN_P1_bk lab=VIN}
C {sky130_fd_pr/pfet_g5v0d10v5.sym} 3640 1100 0 0 {name=M_DN_P2
L=0.5
W=12
nf=1
mult=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=pfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 3660 1070 0 0 {name=l_M_DN_P2_t lab=VIN}
C {devices/lab_pin.sym} 3660 1130 0 0 {name=l_M_DN_P2_b lab=Q_B}
C {devices/lab_pin.sym} 3620 1100 0 0 {name=l_M_DN_P2_g lab=HS_ON}
C {devices/lab_pin.sym} 3660 1100 0 0 {name=l_M_DN_P2_bk lab=VIN}
C {sky130_fd_pr/nfet_g5v0d10v5.sym} 0 1320 0 0 {name=M_DN_N1
L=1
W=1
nf=1
mult=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=nfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 20 1290 0 0 {name=l_M_DN_N1_t lab=Q_A}
C {devices/lab_pin.sym} 20 1350 0 0 {name=l_M_DN_N1_b lab=VSSH}
C {devices/lab_pin.sym} -20 1320 0 0 {name=l_M_DN_N1_g lab=Q_B}
C {devices/lab_pin.sym} 20 1320 0 0 {name=l_M_DN_N1_bk lab=VGND}
C {sky130_fd_pr/nfet_g5v0d10v5.sym} 520 1320 0 0 {name=M_DN_N2
L=1
W=1
nf=1
mult=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=nfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 540 1290 0 0 {name=l_M_DN_N2_t lab=Q_B}
C {devices/lab_pin.sym} 540 1350 0 0 {name=l_M_DN_N2_b lab=VSSH}
C {devices/lab_pin.sym} 500 1320 0 0 {name=l_M_DN_N2_g lab=Q_A}
C {devices/lab_pin.sym} 540 1320 0 0 {name=l_M_DN_N2_bk lab=VGND}
C {sky130_fd_pr/pfet_g5v0d10v5.sym} 1040 1320 0 0 {name=M_HD1_P
L=0.5
W=7
nf=1
mult=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=pfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 1060 1290 0 0 {name=l_M_HD1_P_t lab=VIN}
C {devices/lab_pin.sym} 1060 1350 0 0 {name=l_M_HD1_P_b lab=HD_1}
C {devices/lab_pin.sym} 1020 1320 0 0 {name=l_M_HD1_P_g lab=Q_B}
C {devices/lab_pin.sym} 1060 1320 0 0 {name=l_M_HD1_P_bk lab=VIN}
C {sky130_fd_pr/nfet_g5v0d10v5.sym} 1560 1320 0 0 {name=M_HD1_N
L=0.5
W=3
nf=1
mult=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=nfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 1580 1290 0 0 {name=l_M_HD1_N_t lab=HD_1}
C {devices/lab_pin.sym} 1580 1350 0 0 {name=l_M_HD1_N_b lab=VSSH}
C {devices/lab_pin.sym} 1540 1320 0 0 {name=l_M_HD1_N_g lab=Q_B}
C {devices/lab_pin.sym} 1580 1320 0 0 {name=l_M_HD1_N_bk lab=VGND}
C {sky130_fd_pr/pfet_g5v0d10v5.sym} 2080 1320 0 0 {name=M_HD2_P
L=0.5
W=30
nf=3
mult=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=pfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 2100 1290 0 0 {name=l_M_HD2_P_t lab=VIN}
C {devices/lab_pin.sym} 2100 1350 0 0 {name=l_M_HD2_P_b lab=HD_2}
C {devices/lab_pin.sym} 2060 1320 0 0 {name=l_M_HD2_P_g lab=HD_1}
C {devices/lab_pin.sym} 2100 1320 0 0 {name=l_M_HD2_P_bk lab=VIN}
C {sky130_fd_pr/nfet_g5v0d10v5.sym} 2600 1320 0 0 {name=M_HD2_N
L=0.5
W=12
nf=1
mult=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=nfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 2620 1290 0 0 {name=l_M_HD2_N_t lab=HD_2}
C {devices/lab_pin.sym} 2620 1350 0 0 {name=l_M_HD2_N_b lab=VSSH}
C {devices/lab_pin.sym} 2580 1320 0 0 {name=l_M_HD2_N_g lab=HD_1}
C {devices/lab_pin.sym} 2620 1320 0 0 {name=l_M_HD2_N_bk lab=VGND}
C {sky130_fd_pr/pfet_g5v0d10v5.sym} 3120 1320 0 0 {name=M_HD3_P
L=0.5
W=100
nf=10
mult=2
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=pfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 3140 1290 0 0 {name=l_M_HD3_P_t lab=VIN}
C {devices/lab_pin.sym} 3140 1350 0 0 {name=l_M_HD3_P_b lab=HD_3}
C {devices/lab_pin.sym} 3100 1320 0 0 {name=l_M_HD3_P_g lab=HD_2}
C {devices/lab_pin.sym} 3140 1320 0 0 {name=l_M_HD3_P_bk lab=VIN}
C {sky130_fd_pr/nfet_g5v0d10v5.sym} 3640 1320 0 0 {name=M_HD3_N
L=0.5
W=70
nf=7
mult=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=nfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 3660 1290 0 0 {name=l_M_HD3_N_t lab=HD_3}
C {devices/lab_pin.sym} 3660 1350 0 0 {name=l_M_HD3_N_b lab=VSSH}
C {devices/lab_pin.sym} 3620 1320 0 0 {name=l_M_HD3_N_g lab=HD_2}
C {devices/lab_pin.sym} 3660 1320 0 0 {name=l_M_HD3_N_bk lab=VGND}
C {sky130_fd_pr/pfet_g5v0d10v5.sym} 0 1540 0 0 {name=M_HD4_P
L=0.5
W=100
nf=10
mult=30
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=pfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 20 1510 0 0 {name=l_M_HD4_P_t lab=VIN}
C {devices/lab_pin.sym} 20 1570 0 0 {name=l_M_HD4_P_b lab=HG}
C {devices/lab_pin.sym} -20 1540 0 0 {name=l_M_HD4_P_g lab=HD_3}
C {devices/lab_pin.sym} 20 1540 0 0 {name=l_M_HD4_P_bk lab=VIN}
C {sky130_fd_pr/nfet_g5v0d10v5.sym} 520 1540 0 0 {name=M_HD4_N
L=0.5
W=100
nf=10
mult=2
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=nfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 540 1510 0 0 {name=l_M_HD4_N_t lab=HG}
C {devices/lab_pin.sym} 540 1570 0 0 {name=l_M_HD4_N_b lab=VSSH}
C {devices/lab_pin.sym} 500 1540 0 0 {name=l_M_HD4_N_g lab=HD_3}
C {devices/lab_pin.sym} 540 1540 0 0 {name=l_M_HD4_N_bk lab=VGND}
C {sky130_fd_pr/res_xhigh_po.sym} 1040 1540 0 0 {name=R_PT W=0.35 L=145 model=res_xhigh_po spiceprefix=X mult=1}
C {devices/lab_pin.sym} 1040 1510 0 0 {name=l_R_PT_p lab=VIN}
C {devices/lab_pin.sym} 1040 1570 0 0 {name=l_R_PT_m lab=V_P}
C {devices/lab_pin.sym} 1020 1540 0 0 {name=l_R_PT_bk lab=VGND}
C {sky130_fd_pr/res_xhigh_po.sym} 1560 1540 0 0 {name=R_PB W=0.35 L=38 model=res_xhigh_po spiceprefix=X mult=1}
C {devices/lab_pin.sym} 1560 1510 0 0 {name=l_R_PB_p lab=V_P}
C {devices/lab_pin.sym} 1560 1570 0 0 {name=l_R_PB_m lab=VGND}
C {devices/lab_pin.sym} 1540 1540 0 0 {name=l_R_PB_bk lab=VGND}
C {sky130_fd_pr/res_xhigh_po.sym} 2080 1540 0 0 {name=R_NT W=0.35 L=145 model=res_xhigh_po spiceprefix=X mult=1}
C {devices/lab_pin.sym} 2080 1510 0 0 {name=l_R_NT_p lab=VSSH}
C {devices/lab_pin.sym} 2080 1570 0 0 {name=l_R_NT_m lab=V_N}
C {devices/lab_pin.sym} 2060 1540 0 0 {name=l_R_NT_bk lab=VGND}
C {sky130_fd_pr/res_xhigh_po.sym} 2600 1540 0 0 {name=R_NB W=0.35 L=38 model=res_xhigh_po spiceprefix=X mult=1}
C {devices/lab_pin.sym} 2600 1510 0 0 {name=l_R_NB_p lab=V_N}
C {devices/lab_pin.sym} 2600 1570 0 0 {name=l_R_NB_m lab=VREF}
C {devices/lab_pin.sym} 2580 1540 0 0 {name=l_R_NB_bk lab=VGND}
C {sky130_fd_pr/res_xhigh_po.sym} 3120 1540 0 0 {name=R_BIAS W=0.35 L=34 model=res_xhigh_po spiceprefix=X mult=1}
C {devices/lab_pin.sym} 3120 1510 0 0 {name=l_R_BIAS_p lab=VDRV}
C {devices/lab_pin.sym} 3120 1570 0 0 {name=l_R_BIAS_m lab=NB}
C {devices/lab_pin.sym} 3100 1540 0 0 {name=l_R_BIAS_bk lab=VGND}
C {sky130_fd_pr/nfet_g5v0d10v5.sym} 3640 1540 0 0 {name=M_BN1
L=1
W=4
nf=1
mult=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=nfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 3660 1510 0 0 {name=l_M_BN1_t lab=NB}
C {devices/lab_pin.sym} 3660 1570 0 0 {name=l_M_BN1_b lab=VGND}
C {devices/lab_pin.sym} 3620 1540 0 0 {name=l_M_BN1_g lab=NB}
C {devices/lab_pin.sym} 3660 1540 0 0 {name=l_M_BN1_bk lab=VGND}
C {sky130_fd_pr/nfet_g5v0d10v5.sym} 0 1760 0 0 {name=M_BN2
L=1
W=4
nf=1
mult=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=nfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 20 1730 0 0 {name=l_M_BN2_t lab=BP}
C {devices/lab_pin.sym} 20 1790 0 0 {name=l_M_BN2_b lab=VGND}
C {devices/lab_pin.sym} -20 1760 0 0 {name=l_M_BN2_g lab=NB}
C {devices/lab_pin.sym} 20 1760 0 0 {name=l_M_BN2_bk lab=VGND}
C {sky130_fd_pr/pfet_g5v0d10v5.sym} 520 1760 0 0 {name=M_BP1
L=1
W=10
nf=1
mult=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=pfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 540 1730 0 0 {name=l_M_BP1_t lab=VDRV}
C {devices/lab_pin.sym} 540 1790 0 0 {name=l_M_BP1_b lab=BP}
C {devices/lab_pin.sym} 500 1760 0 0 {name=l_M_BP1_g lab=BP}
C {devices/lab_pin.sym} 540 1760 0 0 {name=l_M_BP1_bk lab=VDRV}
C {sky130_fd_pr/pfet_g5v0d10v5.sym} 1040 1760 0 0 {name=M_TAIL
L=1
W=40
nf=4
mult=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=pfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 1060 1730 0 0 {name=l_M_TAIL_t lab=VDRV}
C {devices/lab_pin.sym} 1060 1790 0 0 {name=l_M_TAIL_b lab=TAIL}
C {devices/lab_pin.sym} 1020 1760 0 0 {name=l_M_TAIL_g lab=BP}
C {devices/lab_pin.sym} 1060 1760 0 0 {name=l_M_TAIL_bk lab=VDRV}
C {sky130_fd_pr/pfet_g5v0d10v5.sym} 1560 1760 0 0 {name=M_IN1
L=1
W=20
nf=2
mult=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=pfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 1580 1730 0 0 {name=l_M_IN1_t lab=TAIL}
C {devices/lab_pin.sym} 1580 1790 0 0 {name=l_M_IN1_b lab=E1}
C {devices/lab_pin.sym} 1540 1760 0 0 {name=l_M_IN1_g lab=V_P}
C {devices/lab_pin.sym} 1580 1760 0 0 {name=l_M_IN1_bk lab=VDRV}
C {sky130_fd_pr/pfet_g5v0d10v5.sym} 2080 1760 0 0 {name=M_IN2
L=1
W=20
nf=2
mult=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=pfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 2100 1730 0 0 {name=l_M_IN2_t lab=TAIL}
C {devices/lab_pin.sym} 2100 1790 0 0 {name=l_M_IN2_b lab=E2}
C {devices/lab_pin.sym} 2060 1760 0 0 {name=l_M_IN2_g lab=V_N}
C {devices/lab_pin.sym} 2100 1760 0 0 {name=l_M_IN2_bk lab=VDRV}
C {sky130_fd_pr/nfet_g5v0d10v5.sym} 2600 1760 0 0 {name=M_MN1
L=2
W=5
nf=1
mult=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=nfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 2620 1730 0 0 {name=l_M_MN1_t lab=E1}
C {devices/lab_pin.sym} 2620 1790 0 0 {name=l_M_MN1_b lab=VGND}
C {devices/lab_pin.sym} 2580 1760 0 0 {name=l_M_MN1_g lab=E1}
C {devices/lab_pin.sym} 2620 1760 0 0 {name=l_M_MN1_bk lab=VGND}
C {sky130_fd_pr/nfet_g5v0d10v5.sym} 3120 1760 0 0 {name=M_MN2
L=2
W=5
nf=1
mult=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=nfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 3140 1730 0 0 {name=l_M_MN2_t lab=PB}
C {devices/lab_pin.sym} 3140 1790 0 0 {name=l_M_MN2_b lab=VGND}
C {devices/lab_pin.sym} 3100 1760 0 0 {name=l_M_MN2_g lab=E1}
C {devices/lab_pin.sym} 3140 1760 0 0 {name=l_M_MN2_bk lab=VGND}
C {sky130_fd_pr/pfet_g5v0d10v5.sym} 3640 1760 0 0 {name=M_MP1
L=2
W=10
nf=1
mult=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=pfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 3660 1730 0 0 {name=l_M_MP1_t lab=VDRV}
C {devices/lab_pin.sym} 3660 1790 0 0 {name=l_M_MP1_b lab=PB}
C {devices/lab_pin.sym} 3620 1760 0 0 {name=l_M_MP1_g lab=PB}
C {devices/lab_pin.sym} 3660 1760 0 0 {name=l_M_MP1_bk lab=VDRV}
C {sky130_fd_pr/pfet_g5v0d10v5.sym} 0 1980 0 0 {name=M_MP2
L=2
W=10
nf=1
mult=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=pfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 20 1950 0 0 {name=l_M_MP2_t lab=VDRV}
C {devices/lab_pin.sym} 20 2010 0 0 {name=l_M_MP2_b lab=VG}
C {devices/lab_pin.sym} -20 1980 0 0 {name=l_M_MP2_g lab=PB}
C {devices/lab_pin.sym} 20 1980 0 0 {name=l_M_MP2_bk lab=VDRV}
C {sky130_fd_pr/nfet_g5v0d10v5.sym} 520 1980 0 0 {name=M_MN3
L=2
W=5
nf=1
mult=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=nfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 540 1950 0 0 {name=l_M_MN3_t lab=E2}
C {devices/lab_pin.sym} 540 2010 0 0 {name=l_M_MN3_b lab=VGND}
C {devices/lab_pin.sym} 500 1980 0 0 {name=l_M_MN3_g lab=E2}
C {devices/lab_pin.sym} 540 1980 0 0 {name=l_M_MN3_bk lab=VGND}
C {sky130_fd_pr/nfet_g5v0d10v5.sym} 1040 1980 0 0 {name=M_MN4
L=2
W=5
nf=1
mult=1
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=nfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 1060 1950 0 0 {name=l_M_MN4_t lab=VG}
C {devices/lab_pin.sym} 1060 2010 0 0 {name=l_M_MN4_b lab=VGND}
C {devices/lab_pin.sym} 1020 1980 0 0 {name=l_M_MN4_g lab=E2}
C {devices/lab_pin.sym} 1060 1980 0 0 {name=l_M_MN4_bk lab=VGND}
C {sky130_fd_pr/nfet_g5v0d10v5.sym} 1560 1980 0 0 {name=M_SHUNT
L=0.5
W=100
nf=10
mult=2
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')"
nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=nfet_g5v0d10v5
spiceprefix=X}
C {devices/lab_pin.sym} 1580 1950 0 0 {name=l_M_SHUNT_t lab=VSSH}
C {devices/lab_pin.sym} 1580 2010 0 0 {name=l_M_SHUNT_b lab=VGND}
C {devices/lab_pin.sym} 1540 1980 0 0 {name=l_M_SHUNT_g lab=VG}
C {devices/lab_pin.sym} 1580 1980 0 0 {name=l_M_SHUNT_bk lab=VGND}
C {sky130_fd_pr/cap_mim_m3_1.sym} 2080 1980 0 0 {name=C_VSSH model=cap_mim_m3_1 W=50 L=50 MF=80 spiceprefix=X}
C {devices/lab_pin.sym} 2080 1950 0 0 {name=l_C_VSSH_c0 lab=VIN}
C {devices/lab_pin.sym} 2080 2010 0 0 {name=l_C_VSSH_c1 lab=VSSH}
C {sky130_fd_pr/cap_mim_m3_1.sym} 2600 1980 0 0 {name=C_DAMP model=cap_mim_m3_1 W=40 L=40 MF=1 spiceprefix=X}
C {devices/lab_pin.sym} 2600 1950 0 0 {name=l_C_DAMP_c0 lab=VSSH}
C {devices/lab_pin.sym} 2600 2010 0 0 {name=l_C_DAMP_c1 lab=VG}
C {sky130_fd_pr/res_high_po.sym} 3120 1980 0 0 {name=R_FB W=0.35 L=26 model=res_high_po spiceprefix=X mult=1}
C {devices/lab_pin.sym} 3120 1950 0 0 {name=l_R_FB_p lab=VSSH}
C {devices/lab_pin.sym} 3120 2010 0 0 {name=l_R_FB_m lab=VG}
C {devices/lab_pin.sym} 3100 1980 0 0 {name=l_R_FB_bk lab=VGND}
C {sky130_fd_pr/res_high_po.sym} 3640 1980 0 0 {name=R_DN W=0.35 L=34 model=res_high_po spiceprefix=X mult=1}
C {devices/lab_pin.sym} 3640 1950 0 0 {name=l_R_DN_p lab=HS_ON}
C {devices/lab_pin.sym} 3640 2010 0 0 {name=l_R_DN_m lab=HS_ON_N}
C {devices/lab_pin.sym} 3620 1980 0 0 {name=l_R_DN_bk lab=VGND}
C {sky130_fd_pr/cap_mim_m3_1.sym} 0 2200 0 0 {name=C_QA model=cap_mim_m3_1 W=8 L=8 MF=1 spiceprefix=X}
C {devices/lab_pin.sym} 0 2170 0 0 {name=l_C_QA_c0 lab=Q_A}
C {devices/lab_pin.sym} 0 2230 0 0 {name=l_C_QA_c1 lab=VIN}
C {sky130_fd_pr/cap_mim_m3_1.sym} 520 2200 0 0 {name=C_QB model=cap_mim_m3_1 W=7 L=7 MF=1 spiceprefix=X}
C {devices/lab_pin.sym} 520 2170 0 0 {name=l_C_QB_c0 lab=Q_B}
C {devices/lab_pin.sym} 520 2230 0 0 {name=l_C_QB_c1 lab=VIN}
C {sky130_fd_pr/cap_mim_m3_1.sym} 1040 2200 0 0 {name=C_H1 model=cap_mim_m3_1 W=5 L=5 MF=1 spiceprefix=X}
C {devices/lab_pin.sym} 1040 2170 0 0 {name=l_C_H1_c0 lab=HS_ON}
C {devices/lab_pin.sym} 1040 2230 0 0 {name=l_C_H1_c1 lab=VGND}
C {sky130_fd_pr/cap_mim_m3_1.sym} 1560 2200 0 0 {name=C_H2 model=cap_mim_m3_1 W=5 L=5 MF=1 spiceprefix=X}
C {devices/lab_pin.sym} 1560 2170 0 0 {name=l_C_H2_c0 lab=HS_ON_N}
C {devices/lab_pin.sym} 1560 2230 0 0 {name=l_C_H2_c1 lab=VGND}
C {sky130_fd_pr/cap_mim_m3_1.sym} 2080 2200 0 0 {name=C_A model=cap_mim_m3_1 W=8 L=8 MF=1 spiceprefix=X}
C {devices/lab_pin.sym} 2080 2170 0 0 {name=l_C_A_c0 lab=LS_A}
C {devices/lab_pin.sym} 2080 2230 0 0 {name=l_C_A_c1 lab=VGND}
C {sky130_fd_pr/cap_mim_m3_1.sym} 2600 2200 0 0 {name=C_B model=cap_mim_m3_1 W=8 L=8 MF=1 spiceprefix=X}
C {devices/lab_pin.sym} 2600 2170 0 0 {name=l_C_B_c0 lab=LS_B}
C {devices/lab_pin.sym} 2600 2230 0 0 {name=l_C_B_c1 lab=VGND}
C {sky130_fd_pr/cap_mim_m3_1.sym} 3120 2200 0 0 {name=C_INB model=cap_mim_m3_1 W=5 L=5 MF=1 spiceprefix=X}
C {devices/lab_pin.sym} 3120 2170 0 0 {name=l_C_INB_c0 lab=INB}
C {devices/lab_pin.sym} 3120 2230 0 0 {name=l_C_INB_c1 lab=VGND}
C {sky130_fd_pr/cap_mim_m3_1.sym} 3640 2200 0 0 {name=C_INH model=cap_mim_m3_1 W=5 L=5 MF=1 spiceprefix=X}
C {devices/lab_pin.sym} 3640 2170 0 0 {name=l_C_INH_c0 lab=IN_H}
C {devices/lab_pin.sym} 3640 2230 0 0 {name=l_C_INH_c1 lab=VGND}
C {sky130_fd_pr/cap_mim_m3_1.sym} 0 2420 0 0 {name=C_NDH model=cap_mim_m3_1 W=8 L=8 MF=1 spiceprefix=X}
C {devices/lab_pin.sym} 0 2390 0 0 {name=l_C_NDH_c0 lab=NDH_x}
C {devices/lab_pin.sym} 0 2450 0 0 {name=l_C_NDH_c1 lab=VGND}
C {sky130_fd_pr/cap_mim_m3_1.sym} 520 2420 0 0 {name=C_NDL model=cap_mim_m3_1 W=8 L=8 MF=1 spiceprefix=X}
C {devices/lab_pin.sym} 520 2390 0 0 {name=l_C_NDL_c0 lab=NDL_x}
C {devices/lab_pin.sym} 520 2450 0 0 {name=l_C_NDL_c1 lab=VGND}
C {sky130_fd_pr/res_high_po.sym} 1040 2420 0 0 {name=R_LGT W=5.73 L=1 model=res_high_po spiceprefix=X mult=1}
C {devices/lab_pin.sym} 1040 2390 0 0 {name=l_R_LGT_p lab=LGP}
C {devices/lab_pin.sym} 1040 2450 0 0 {name=l_R_LGT_m lab=LG}
C {devices/lab_pin.sym} 1020 2420 0 0 {name=l_R_LGT_bk lab=VGND}
C {sky130_fd_pr/res_high_po.sym} 1560 2420 0 0 {name=R_LGB W=0.35 L=22 model=res_high_po spiceprefix=X mult=1}
C {devices/lab_pin.sym} 1560 2390 0 0 {name=l_R_LGB_p lab=LG}
C {devices/lab_pin.sym} 1560 2450 0 0 {name=l_R_LGB_m lab=VSSH}
C {devices/lab_pin.sym} 1540 2420 0 0 {name=l_R_LGB_bk lab=VGND}
