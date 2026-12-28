v {xschem version=3.4.7 file_version=1.2}
G {}
K {type=subcircuit
format="@name @pinlist @symname"
template="name=x1"
}
V {}
S {}
E {}
N 60 0 1020 0 {}
N 60 760 1020 760 {}
N 220 170 220 0 {}
N 220 200 240 200 {}
N 240 200 240 170 {}
N 220 170 240 170 {}
N 220 230 220 260 {}
N 180 200 160 200 {}
N 160 200 160 260 {}
N 160 260 220 260 {}
N 420 170 420 0 {}
N 420 200 440 200 {}
N 440 200 440 170 {}
N 420 170 440 170 {}
N 420 230 420 330 {}
N 380 200 380 260 {}
N 220 260 380 260 {}
N 380 260 980 260 {}
N 320 370 320 330 {}
N 320 330 420 330 {}
N 420 330 620 330 {}
N 620 330 620 370 {}
N 320 400 340 400 {}
N 340 400 340 0 {}
N 280 400 200 400 {}
N 320 430 320 500 {}
N 620 400 640 400 {}
N 640 400 640 0 {}
N 580 400 560 400 {}
N 560 400 560 440 {}
N 560 440 700 440 {}
N 620 430 620 500 {}
N 320 530 320 500 {}
N 280 560 260 560 {}
N 260 560 260 500 {}
N 260 500 320 500 {}
N 580 560 560 560 {}
N 560 560 560 620 {}
N 560 620 260 620 {}
N 260 620 260 560 {}
N 320 590 320 760 {}
N 320 560 340 560 {}
N 340 560 340 590 {}
N 320 590 340 590 {}
N 620 530 620 500 {}
N 620 590 620 760 {}
N 620 560 640 560 {}
N 640 560 640 590 {}
N 620 590 640 590 {}
N 620 500 800 500 {}
N 800 500 980 500 {}
N 980 560 980 500 {}
N 800 500 800 530 {}
N 800 590 800 620 {}
N 800 620 900 620 {}
N 780 560 700 560 {}
N 700 560 700 760 {}
N 900 560 900 540 {}
N 900 540 1100 540 {}
N 1100 540 1100 470 {}
N 1020 530 1020 430 {}
N 1020 590 1020 760 {}
N 1020 560 1040 560 {}
N 1040 560 1040 590 {}
N 1020 590 1040 590 {}
N 1020 370 1020 0 {}
N 1020 400 1040 400 {}
N 1040 400 1040 370 {}
N 1020 370 1040 370 {}
N 980 400 980 260 {}
N 1020 470 1100 470 {}
T {Error amplifier: a two-stage Miller amplifier with a PMOS input pair
and an NMOS mirror load, on 1.8 V core devices. The sibling sky130-opamp
topology (2AMLogic/sky130-opamp 52f90413) with its input pair flipped to
PMOS so that the 0.6 V feedback tap of DR-0001 section 5.1 is inside the
input range: an NMOS pair cannot reach below about 0.7 V on this PDK.
Every difference from the pinned sibling netlist is listed in
design/error_amp/ERROR_AMP.md.} 60 -120 0 0 0.28 0.28 {}
T {Input pair XM1/XM2: 2 um finger x 240 x 1 = 480 um at L = 1.5 um
(720 um2 each), sized for the DR-0001 section 5.1 offset allocation
(3 sigma <= 1.8 mV): the library's Vth mismatch is A/sqrt(WL) per device.} 1200 -60 0 0 0.28 0.28 {}
T {Mirror load XM3/XM4: 7/10 um. A long channel keeps its Early voltage
high (its Vds difference with the first-stage output then costs little
systematic offset) and its gm below the pair's, so its own mismatch
reaches the input attenuated.} 1200 60 0 0 0.28 0.28 {}
T {Bias: XPB1 is a PMOS diode at the IBIAS pin; the bias current is drawn
OUT of the pin (an external sink). XM5 (tail, x4) and XP7 (second-stage
source, x4) mirror it; unit device 10/2 um.} 1200 180 0 0 0.28 0.28 {}
T {Second stage XM6 (NMOS common source, 10/1 um) with XP7 as its
current-source load; Miller compensation XRz (res_high_po_1p41, L = 20 um,
about 4.86 kohm) in series with XCc (cap_mim_m3_1, 50 x 50 um, about 5 pF)
from the first-stage output d2 to OUT.
Per-instance format on every device: L, W, nf and m (L; W, L and MF) only,
so the pinned combined library's defaults apply to everything else, as in
design/half_bridge.} 1200 300 0 0 0.28 0.28 {}
C {devices/iopin.sym} 60 0 0 0 {name=vdd lab=VDD}
C {devices/iopin.sym} 60 760 0 0 {name=vss lab=VSS}
C {devices/ipin.sym} 700 440 0 0 {name=inp lab=INP}
C {devices/ipin.sym} 200 400 0 0 {name=inn lab=INN}
C {devices/iopin.sym} 1100 470 0 0 {name=out lab=OUT}
C {devices/ipin.sym} 220 260 0 0 {name=ibias lab=IBIAS}
C {devices/lab_pin.sym} 420 330 0 1 {name=p1 lab=tail}
C {devices/lab_pin.sym} 320 500 0 1 {name=p2 lab=d1}
C {devices/lab_pin.sym} 620 500 0 1 {name=p3 lab=d2}
C {devices/lab_pin.sym} 800 620 0 1 {name=p4 lab=cz}
C {sky130_fd_pr/pfet_01v8.sym} 200 200 0 0 {name=XPB1 model=pfet_01v8 spiceprefix=X
W=10 L=2 nf=2 mult=1
format="@name @pinlist sky130_fd_pr__@model L=@L W=@W nf=@nf m=@mult"}
C {sky130_fd_pr/pfet_01v8.sym} 400 200 0 0 {name=XM5 model=pfet_01v8 spiceprefix=X
W=10 L=2 nf=2 mult=4
format="@name @pinlist sky130_fd_pr__@model L=@L W=@W nf=@nf m=@mult"}
C {sky130_fd_pr/pfet_01v8.sym} 300 400 0 0 {name=XM1 model=pfet_01v8 spiceprefix=X
W=480 L=1.5 nf=240 mult=1
format="@name @pinlist sky130_fd_pr__@model L=@L W=@W nf=@nf m=@mult"}
C {sky130_fd_pr/pfet_01v8.sym} 600 400 0 0 {name=XM2 model=pfet_01v8 spiceprefix=X
W=480 L=1.5 nf=240 mult=1
format="@name @pinlist sky130_fd_pr__@model L=@L W=@W nf=@nf m=@mult"}
C {sky130_fd_pr/nfet_01v8.sym} 300 560 0 0 {name=XM3 model=nfet_01v8 spiceprefix=X
W=7 L=10 nf=1 mult=1
format="@name @pinlist sky130_fd_pr__@model L=@L W=@W nf=@nf m=@mult"}
C {sky130_fd_pr/nfet_01v8.sym} 600 560 0 0 {name=XM4 model=nfet_01v8 spiceprefix=X
W=7 L=10 nf=1 mult=1
format="@name @pinlist sky130_fd_pr__@model L=@L W=@W nf=@nf m=@mult"}
C {sky130_fd_pr/res_high_po_1p41.sym} 800 560 0 0 {name=XRz model=res_high_po_1p41 spiceprefix=X
L=20 mult=1
format="@name @pinlist sky130_fd_pr__@model L=@L m=@mult"}
C {sky130_fd_pr/cap_mim_m3_1.sym} 900 590 0 0 {name=XCc model=cap_mim_m3_1 spiceprefix=X
W=50 L=50 MF=1
format="@name @pinlist sky130_fd_pr__@model W=@W L=@L MF=@MF m=@MF"}
C {sky130_fd_pr/nfet_01v8.sym} 1000 560 0 0 {name=XM6 model=nfet_01v8 spiceprefix=X
W=10 L=1 nf=2 mult=1
format="@name @pinlist sky130_fd_pr__@model L=@L W=@W nf=@nf m=@mult"}
C {sky130_fd_pr/pfet_01v8.sym} 1000 400 0 0 {name=XP7 model=pfet_01v8 spiceprefix=X
W=10 L=2 nf=2 mult=4
format="@name @pinlist sky130_fd_pr__@model L=@L W=@W nf=@nf m=@mult"}
