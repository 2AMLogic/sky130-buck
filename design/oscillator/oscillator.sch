v {xschem version=3.4.7 file_version=1.2
* sky130-buck oscillator and PWM ramp (issue #42). Connectivity is by net
* label only. See design/README.md for the circuit and its assumptions.
}
G {}
K {type=subcircuit
format="@name @pinlist @symname"
template="name=x1"
}
V {}
S {}
E {}
C {devices/iopin.sym} 0 100 0 0 {name=port0 lab=VDDC}
C {devices/iopin.sym} 0 160 0 0 {name=port1 lab=VIN}
C {devices/iopin.sym} 0 220 0 0 {name=port2 lab=VGND}
C {devices/opin.sym} 0 280 0 0 {name=port3 lab=CLK}
C {devices/opin.sym} 0 340 0 0 {name=port4 lab=RAMP}
C {devices/ipin.sym} 0 400 0 0 {name=port5 lab=B0}
C {devices/ipin.sym} 0 460 0 0 {name=port6 lab=B1}
C {devices/ipin.sym} 0 520 0 0 {name=port7 lab=B2}
C {devices/ipin.sym} 0 580 0 0 {name=port8 lab=B3}
C {devices/ipin.sym} 0 640 0 0 {name=port9 lab=B4}
C {sky130_fd_pr/pfet_01v8.sym} 200 200 0 0 {name=MSB
model=pfet_01v8
spiceprefix=X
W=36
L=0.15
nf=6
mult=1
ad="'int((@nf + 1)/2) * @W / @nf * 0.29'"
pd="'2*int((@nf + 1)/2) * (@W / @nf + 0.29)'"
as="'int((@nf + 2)/2) * @W / @nf * 0.29'"
ps="'2*int((@nf + 2)/2) * (@W / @nf + 0.29)'"
nrd="'0.29 / @W '"
nrs="'0.29 / @W '"
sa=0
sb=0
sd=0}
C {devices/lab_pin.sym} 220 230 0 0 {name=l1 lab=tb}
C {devices/lab_pin.sym} 180 200 0 0 {name=l2 lab=VGND}
C {devices/lab_pin.sym} 220 170 0 0 {name=l3 lab=VDDC}
C {devices/lab_pin.sym} 220 200 0 0 {name=l4 lab=VDDC}
C {sky130_fd_pr/res_high_po_0p35.sym} 360 200 0 0 {name=XRB L=181.98 model=res_high_po_0p35 spiceprefix=X mult=1
format="@name @pinlist sky130_fd_pr__@model L=@L m=@mult"}
C {devices/lab_pin.sym} 360 170 0 0 {name=l5 lab=tb}
C {devices/lab_pin.sym} 360 230 0 0 {name=l6 lab=CT}
C {devices/lab_pin.sym} 340 200 0 0 {name=l7 lab=VGND}
C {sky130_fd_pr/pfet_01v8.sym} 520 200 0 0 {name=IB0P
model=pfet_01v8
spiceprefix=X
W=2
L=0.15
nf=1
mult=1
ad="'int((@nf + 1)/2) * @W / @nf * 0.29'"
pd="'2*int((@nf + 1)/2) * (@W / @nf + 0.29)'"
as="'int((@nf + 2)/2) * @W / @nf * 0.29'"
ps="'2*int((@nf + 2)/2) * (@W / @nf + 0.29)'"
nrd="'0.29 / @W '"
nrs="'0.29 / @W '"
sa=0
sb=0
sd=0}
C {devices/lab_pin.sym} 540 230 0 0 {name=l8 lab=nb0}
C {devices/lab_pin.sym} 500 200 0 0 {name=l9 lab=B0}
C {devices/lab_pin.sym} 540 170 0 0 {name=l10 lab=VDDC}
C {devices/lab_pin.sym} 540 200 0 0 {name=l11 lab=VDDC}
C {sky130_fd_pr/nfet_01v8.sym} 680 200 0 0 {name=IB0N
model=nfet_01v8
spiceprefix=X
W=1
L=0.15
nf=1
mult=1
ad="'int((@nf + 1)/2) * @W / @nf * 0.29'"
pd="'2*int((@nf + 1)/2) * (@W / @nf + 0.29)'"
as="'int((@nf + 2)/2) * @W / @nf * 0.29'"
ps="'2*int((@nf + 2)/2) * (@W / @nf + 0.29)'"
nrd="'0.29 / @W '"
nrs="'0.29 / @W '"
sa=0
sb=0
sd=0}
C {devices/lab_pin.sym} 700 170 0 0 {name=l12 lab=nb0}
C {devices/lab_pin.sym} 660 200 0 0 {name=l13 lab=B0}
C {devices/lab_pin.sym} 700 230 0 0 {name=l14 lab=VGND}
C {devices/lab_pin.sym} 700 200 0 0 {name=l15 lab=VGND}
C {sky130_fd_pr/pfet_01v8.sym} 840 200 0 0 {name=MS0
model=pfet_01v8
spiceprefix=X
W=1
L=0.15
nf=1
mult=1
ad="'int((@nf + 1)/2) * @W / @nf * 0.29'"
pd="'2*int((@nf + 1)/2) * (@W / @nf + 0.29)'"
as="'int((@nf + 2)/2) * @W / @nf * 0.29'"
ps="'2*int((@nf + 2)/2) * (@W / @nf + 0.29)'"
nrd="'0.29 / @W '"
nrs="'0.29 / @W '"
sa=0
sb=0
sd=0}
C {devices/lab_pin.sym} 860 230 0 0 {name=l16 lab=t0}
C {devices/lab_pin.sym} 820 200 0 0 {name=l17 lab=nb0}
C {devices/lab_pin.sym} 860 170 0 0 {name=l18 lab=VDDC}
C {devices/lab_pin.sym} 860 200 0 0 {name=l19 lab=VDDC}
C {sky130_fd_pr/res_high_po_0p35.sym} 1000 200 0 0 {name=XR0_0 L=426 model=res_high_po_0p35 spiceprefix=X mult=1
format="@name @pinlist sky130_fd_pr__@model L=@L m=@mult"}
C {devices/lab_pin.sym} 1000 170 0 0 {name=l20 lab=t0}
C {devices/lab_pin.sym} 1000 230 0 0 {name=l21 lab=t0_1}
C {devices/lab_pin.sym} 980 200 0 0 {name=l22 lab=VGND}
C {sky130_fd_pr/res_high_po_0p35.sym} 1160 200 0 0 {name=XR0_1 L=426 model=res_high_po_0p35 spiceprefix=X mult=1
format="@name @pinlist sky130_fd_pr__@model L=@L m=@mult"}
C {devices/lab_pin.sym} 1160 170 0 0 {name=l23 lab=t0_1}
C {devices/lab_pin.sym} 1160 230 0 0 {name=l24 lab=t0_2}
C {devices/lab_pin.sym} 1140 200 0 0 {name=l25 lab=VGND}
C {sky130_fd_pr/res_high_po_0p35.sym} 1320 200 0 0 {name=XR0_2 L=426 model=res_high_po_0p35 spiceprefix=X mult=1
format="@name @pinlist sky130_fd_pr__@model L=@L m=@mult"}
C {devices/lab_pin.sym} 1320 170 0 0 {name=l26 lab=t0_2}
C {devices/lab_pin.sym} 1320 230 0 0 {name=l27 lab=t0_3}
C {devices/lab_pin.sym} 1300 200 0 0 {name=l28 lab=VGND}
C {sky130_fd_pr/res_high_po_0p35.sym} 1480 200 0 0 {name=XR0_3 L=426 model=res_high_po_0p35 spiceprefix=X mult=1
format="@name @pinlist sky130_fd_pr__@model L=@L m=@mult"}
C {devices/lab_pin.sym} 1480 170 0 0 {name=l29 lab=t0_3}
C {devices/lab_pin.sym} 1480 230 0 0 {name=l30 lab=t0_4}
C {devices/lab_pin.sym} 1460 200 0 0 {name=l31 lab=VGND}
C {sky130_fd_pr/res_high_po_0p35.sym} 1640 200 0 0 {name=XR0_4 L=426 model=res_high_po_0p35 spiceprefix=X mult=1
format="@name @pinlist sky130_fd_pr__@model L=@L m=@mult"}
C {devices/lab_pin.sym} 1640 170 0 0 {name=l32 lab=t0_4}
C {devices/lab_pin.sym} 1640 230 0 0 {name=l33 lab=t0_5}
C {devices/lab_pin.sym} 1620 200 0 0 {name=l34 lab=VGND}
C {sky130_fd_pr/res_high_po_0p35.sym} 1800 200 0 0 {name=XR0_5 L=426 model=res_high_po_0p35 spiceprefix=X mult=1
format="@name @pinlist sky130_fd_pr__@model L=@L m=@mult"}
C {devices/lab_pin.sym} 1800 170 0 0 {name=l35 lab=t0_5}
C {devices/lab_pin.sym} 1800 230 0 0 {name=l36 lab=t0_6}
C {devices/lab_pin.sym} 1780 200 0 0 {name=l37 lab=VGND}
C {sky130_fd_pr/res_high_po_0p35.sym} 1960 200 0 0 {name=XR0_6 L=426 model=res_high_po_0p35 spiceprefix=X mult=1
format="@name @pinlist sky130_fd_pr__@model L=@L m=@mult"}
C {devices/lab_pin.sym} 1960 170 0 0 {name=l38 lab=t0_6}
C {devices/lab_pin.sym} 1960 230 0 0 {name=l39 lab=t0_7}
C {devices/lab_pin.sym} 1940 200 0 0 {name=l40 lab=VGND}
C {sky130_fd_pr/res_high_po_0p35.sym} 200 400 0 0 {name=XR0_7 L=426 model=res_high_po_0p35 spiceprefix=X mult=1
format="@name @pinlist sky130_fd_pr__@model L=@L m=@mult"}
C {devices/lab_pin.sym} 200 370 0 0 {name=l41 lab=t0_7}
C {devices/lab_pin.sym} 200 430 0 0 {name=l42 lab=t0_8}
C {devices/lab_pin.sym} 180 400 0 0 {name=l43 lab=VGND}
C {sky130_fd_pr/res_high_po_0p35.sym} 360 400 0 0 {name=XR0_8 L=426 model=res_high_po_0p35 spiceprefix=X mult=1
format="@name @pinlist sky130_fd_pr__@model L=@L m=@mult"}
C {devices/lab_pin.sym} 360 370 0 0 {name=l44 lab=t0_8}
C {devices/lab_pin.sym} 360 430 0 0 {name=l45 lab=t0_9}
C {devices/lab_pin.sym} 340 400 0 0 {name=l46 lab=VGND}
C {sky130_fd_pr/res_high_po_0p35.sym} 520 400 0 0 {name=XR0_9 L=426 model=res_high_po_0p35 spiceprefix=X mult=1
format="@name @pinlist sky130_fd_pr__@model L=@L m=@mult"}
C {devices/lab_pin.sym} 520 370 0 0 {name=l47 lab=t0_9}
C {devices/lab_pin.sym} 520 430 0 0 {name=l48 lab=t0_10}
C {devices/lab_pin.sym} 500 400 0 0 {name=l49 lab=VGND}
C {sky130_fd_pr/res_high_po_0p35.sym} 680 400 0 0 {name=XR0_10 L=426 model=res_high_po_0p35 spiceprefix=X mult=1
format="@name @pinlist sky130_fd_pr__@model L=@L m=@mult"}
C {devices/lab_pin.sym} 680 370 0 0 {name=l50 lab=t0_10}
C {devices/lab_pin.sym} 680 430 0 0 {name=l51 lab=t0_11}
C {devices/lab_pin.sym} 660 400 0 0 {name=l52 lab=VGND}
C {sky130_fd_pr/res_high_po_0p35.sym} 840 400 0 0 {name=XR0_11 L=426 model=res_high_po_0p35 spiceprefix=X mult=1
format="@name @pinlist sky130_fd_pr__@model L=@L m=@mult"}
C {devices/lab_pin.sym} 840 370 0 0 {name=l53 lab=t0_11}
C {devices/lab_pin.sym} 840 430 0 0 {name=l54 lab=t0_12}
C {devices/lab_pin.sym} 820 400 0 0 {name=l55 lab=VGND}
C {sky130_fd_pr/res_high_po_0p35.sym} 1000 400 0 0 {name=XR0_12 L=426 model=res_high_po_0p35 spiceprefix=X mult=1
format="@name @pinlist sky130_fd_pr__@model L=@L m=@mult"}
C {devices/lab_pin.sym} 1000 370 0 0 {name=l56 lab=t0_12}
C {devices/lab_pin.sym} 1000 430 0 0 {name=l57 lab=t0_13}
C {devices/lab_pin.sym} 980 400 0 0 {name=l58 lab=VGND}
C {sky130_fd_pr/res_high_po_0p35.sym} 1160 400 0 0 {name=XR0_13 L=426 model=res_high_po_0p35 spiceprefix=X mult=1
format="@name @pinlist sky130_fd_pr__@model L=@L m=@mult"}
C {devices/lab_pin.sym} 1160 370 0 0 {name=l59 lab=t0_13}
C {devices/lab_pin.sym} 1160 430 0 0 {name=l60 lab=t0_14}
C {devices/lab_pin.sym} 1140 400 0 0 {name=l61 lab=VGND}
C {sky130_fd_pr/res_high_po_0p35.sym} 1320 400 0 0 {name=XR0_14 L=426 model=res_high_po_0p35 spiceprefix=X mult=1
format="@name @pinlist sky130_fd_pr__@model L=@L m=@mult"}
C {devices/lab_pin.sym} 1320 370 0 0 {name=l62 lab=t0_14}
C {devices/lab_pin.sym} 1320 430 0 0 {name=l63 lab=t0_15}
C {devices/lab_pin.sym} 1300 400 0 0 {name=l64 lab=VGND}
C {sky130_fd_pr/res_high_po_0p35.sym} 1480 400 0 0 {name=XR0_15 L=426 model=res_high_po_0p35 spiceprefix=X mult=1
format="@name @pinlist sky130_fd_pr__@model L=@L m=@mult"}
C {devices/lab_pin.sym} 1480 370 0 0 {name=l65 lab=t0_15}
C {devices/lab_pin.sym} 1480 430 0 0 {name=l66 lab=CT}
C {devices/lab_pin.sym} 1460 400 0 0 {name=l67 lab=VGND}
C {sky130_fd_pr/pfet_01v8.sym} 1640 400 0 0 {name=IB1P
model=pfet_01v8
spiceprefix=X
W=2
L=0.15
nf=1
mult=1
ad="'int((@nf + 1)/2) * @W / @nf * 0.29'"
pd="'2*int((@nf + 1)/2) * (@W / @nf + 0.29)'"
as="'int((@nf + 2)/2) * @W / @nf * 0.29'"
ps="'2*int((@nf + 2)/2) * (@W / @nf + 0.29)'"
nrd="'0.29 / @W '"
nrs="'0.29 / @W '"
sa=0
sb=0
sd=0}
C {devices/lab_pin.sym} 1660 430 0 0 {name=l68 lab=nb1}
C {devices/lab_pin.sym} 1620 400 0 0 {name=l69 lab=B1}
C {devices/lab_pin.sym} 1660 370 0 0 {name=l70 lab=VDDC}
C {devices/lab_pin.sym} 1660 400 0 0 {name=l71 lab=VDDC}
C {sky130_fd_pr/nfet_01v8.sym} 1800 400 0 0 {name=IB1N
model=nfet_01v8
spiceprefix=X
W=1
L=0.15
nf=1
mult=1
ad="'int((@nf + 1)/2) * @W / @nf * 0.29'"
pd="'2*int((@nf + 1)/2) * (@W / @nf + 0.29)'"
as="'int((@nf + 2)/2) * @W / @nf * 0.29'"
ps="'2*int((@nf + 2)/2) * (@W / @nf + 0.29)'"
nrd="'0.29 / @W '"
nrs="'0.29 / @W '"
sa=0
sb=0
sd=0}
C {devices/lab_pin.sym} 1820 370 0 0 {name=l72 lab=nb1}
C {devices/lab_pin.sym} 1780 400 0 0 {name=l73 lab=B1}
C {devices/lab_pin.sym} 1820 430 0 0 {name=l74 lab=VGND}
C {devices/lab_pin.sym} 1820 400 0 0 {name=l75 lab=VGND}
C {sky130_fd_pr/pfet_01v8.sym} 1960 400 0 0 {name=MS1
model=pfet_01v8
spiceprefix=X
W=2
L=0.15
nf=1
mult=1
ad="'int((@nf + 1)/2) * @W / @nf * 0.29'"
pd="'2*int((@nf + 1)/2) * (@W / @nf + 0.29)'"
as="'int((@nf + 2)/2) * @W / @nf * 0.29'"
ps="'2*int((@nf + 2)/2) * (@W / @nf + 0.29)'"
nrd="'0.29 / @W '"
nrs="'0.29 / @W '"
sa=0
sb=0
sd=0}
C {devices/lab_pin.sym} 1980 430 0 0 {name=l76 lab=t1}
C {devices/lab_pin.sym} 1940 400 0 0 {name=l77 lab=nb1}
C {devices/lab_pin.sym} 1980 370 0 0 {name=l78 lab=VDDC}
C {devices/lab_pin.sym} 1980 400 0 0 {name=l79 lab=VDDC}
C {sky130_fd_pr/res_high_po_0p35.sym} 200 600 0 0 {name=XR1_0 L=430.9 model=res_high_po_0p35 spiceprefix=X mult=1
format="@name @pinlist sky130_fd_pr__@model L=@L m=@mult"}
C {devices/lab_pin.sym} 200 570 0 0 {name=l80 lab=t1}
C {devices/lab_pin.sym} 200 630 0 0 {name=l81 lab=t1_1}
C {devices/lab_pin.sym} 180 600 0 0 {name=l82 lab=VGND}
C {sky130_fd_pr/res_high_po_0p35.sym} 360 600 0 0 {name=XR1_1 L=430.9 model=res_high_po_0p35 spiceprefix=X mult=1
format="@name @pinlist sky130_fd_pr__@model L=@L m=@mult"}
C {devices/lab_pin.sym} 360 570 0 0 {name=l83 lab=t1_1}
C {devices/lab_pin.sym} 360 630 0 0 {name=l84 lab=t1_2}
C {devices/lab_pin.sym} 340 600 0 0 {name=l85 lab=VGND}
C {sky130_fd_pr/res_high_po_0p35.sym} 520 600 0 0 {name=XR1_2 L=430.9 model=res_high_po_0p35 spiceprefix=X mult=1
format="@name @pinlist sky130_fd_pr__@model L=@L m=@mult"}
C {devices/lab_pin.sym} 520 570 0 0 {name=l86 lab=t1_2}
C {devices/lab_pin.sym} 520 630 0 0 {name=l87 lab=t1_3}
C {devices/lab_pin.sym} 500 600 0 0 {name=l88 lab=VGND}
C {sky130_fd_pr/res_high_po_0p35.sym} 680 600 0 0 {name=XR1_3 L=430.9 model=res_high_po_0p35 spiceprefix=X mult=1
format="@name @pinlist sky130_fd_pr__@model L=@L m=@mult"}
C {devices/lab_pin.sym} 680 570 0 0 {name=l89 lab=t1_3}
C {devices/lab_pin.sym} 680 630 0 0 {name=l90 lab=t1_4}
C {devices/lab_pin.sym} 660 600 0 0 {name=l91 lab=VGND}
C {sky130_fd_pr/res_high_po_0p35.sym} 840 600 0 0 {name=XR1_4 L=430.9 model=res_high_po_0p35 spiceprefix=X mult=1
format="@name @pinlist sky130_fd_pr__@model L=@L m=@mult"}
C {devices/lab_pin.sym} 840 570 0 0 {name=l92 lab=t1_4}
C {devices/lab_pin.sym} 840 630 0 0 {name=l93 lab=t1_5}
C {devices/lab_pin.sym} 820 600 0 0 {name=l94 lab=VGND}
C {sky130_fd_pr/res_high_po_0p35.sym} 1000 600 0 0 {name=XR1_5 L=430.9 model=res_high_po_0p35 spiceprefix=X mult=1
format="@name @pinlist sky130_fd_pr__@model L=@L m=@mult"}
C {devices/lab_pin.sym} 1000 570 0 0 {name=l95 lab=t1_5}
C {devices/lab_pin.sym} 1000 630 0 0 {name=l96 lab=t1_6}
C {devices/lab_pin.sym} 980 600 0 0 {name=l97 lab=VGND}
C {sky130_fd_pr/res_high_po_0p35.sym} 1160 600 0 0 {name=XR1_6 L=430.9 model=res_high_po_0p35 spiceprefix=X mult=1
format="@name @pinlist sky130_fd_pr__@model L=@L m=@mult"}
C {devices/lab_pin.sym} 1160 570 0 0 {name=l98 lab=t1_6}
C {devices/lab_pin.sym} 1160 630 0 0 {name=l99 lab=t1_7}
C {devices/lab_pin.sym} 1140 600 0 0 {name=l100 lab=VGND}
C {sky130_fd_pr/res_high_po_0p35.sym} 1320 600 0 0 {name=XR1_7 L=430.9 model=res_high_po_0p35 spiceprefix=X mult=1
format="@name @pinlist sky130_fd_pr__@model L=@L m=@mult"}
C {devices/lab_pin.sym} 1320 570 0 0 {name=l101 lab=t1_7}
C {devices/lab_pin.sym} 1320 630 0 0 {name=l102 lab=CT}
C {devices/lab_pin.sym} 1300 600 0 0 {name=l103 lab=VGND}
C {sky130_fd_pr/pfet_01v8.sym} 1480 600 0 0 {name=IB2P
model=pfet_01v8
spiceprefix=X
W=2
L=0.15
nf=1
mult=1
ad="'int((@nf + 1)/2) * @W / @nf * 0.29'"
pd="'2*int((@nf + 1)/2) * (@W / @nf + 0.29)'"
as="'int((@nf + 2)/2) * @W / @nf * 0.29'"
ps="'2*int((@nf + 2)/2) * (@W / @nf + 0.29)'"
nrd="'0.29 / @W '"
nrs="'0.29 / @W '"
sa=0
sb=0
sd=0}
C {devices/lab_pin.sym} 1500 630 0 0 {name=l104 lab=nb2}
C {devices/lab_pin.sym} 1460 600 0 0 {name=l105 lab=B2}
C {devices/lab_pin.sym} 1500 570 0 0 {name=l106 lab=VDDC}
C {devices/lab_pin.sym} 1500 600 0 0 {name=l107 lab=VDDC}
C {sky130_fd_pr/nfet_01v8.sym} 1640 600 0 0 {name=IB2N
model=nfet_01v8
spiceprefix=X
W=1
L=0.15
nf=1
mult=1
ad="'int((@nf + 1)/2) * @W / @nf * 0.29'"
pd="'2*int((@nf + 1)/2) * (@W / @nf + 0.29)'"
as="'int((@nf + 2)/2) * @W / @nf * 0.29'"
ps="'2*int((@nf + 2)/2) * (@W / @nf + 0.29)'"
nrd="'0.29 / @W '"
nrs="'0.29 / @W '"
sa=0
sb=0
sd=0}
C {devices/lab_pin.sym} 1660 570 0 0 {name=l108 lab=nb2}
C {devices/lab_pin.sym} 1620 600 0 0 {name=l109 lab=B2}
C {devices/lab_pin.sym} 1660 630 0 0 {name=l110 lab=VGND}
C {devices/lab_pin.sym} 1660 600 0 0 {name=l111 lab=VGND}
C {sky130_fd_pr/pfet_01v8.sym} 1800 600 0 0 {name=MS2
model=pfet_01v8
spiceprefix=X
W=4
L=0.15
nf=1
mult=1
ad="'int((@nf + 1)/2) * @W / @nf * 0.29'"
pd="'2*int((@nf + 1)/2) * (@W / @nf + 0.29)'"
as="'int((@nf + 2)/2) * @W / @nf * 0.29'"
ps="'2*int((@nf + 2)/2) * (@W / @nf + 0.29)'"
nrd="'0.29 / @W '"
nrs="'0.29 / @W '"
sa=0
sb=0
sd=0}
C {devices/lab_pin.sym} 1820 630 0 0 {name=l112 lab=t2}
C {devices/lab_pin.sym} 1780 600 0 0 {name=l113 lab=nb2}
C {devices/lab_pin.sym} 1820 570 0 0 {name=l114 lab=VDDC}
C {devices/lab_pin.sym} 1820 600 0 0 {name=l115 lab=VDDC}
C {sky130_fd_pr/res_high_po_0p35.sym} 1960 600 0 0 {name=XR2_0 L=413.9 model=res_high_po_0p35 spiceprefix=X mult=1
format="@name @pinlist sky130_fd_pr__@model L=@L m=@mult"}
C {devices/lab_pin.sym} 1960 570 0 0 {name=l116 lab=t2}
C {devices/lab_pin.sym} 1960 630 0 0 {name=l117 lab=t2_1}
C {devices/lab_pin.sym} 1940 600 0 0 {name=l118 lab=VGND}
C {sky130_fd_pr/res_high_po_0p35.sym} 200 800 0 0 {name=XR2_1 L=413.9 model=res_high_po_0p35 spiceprefix=X mult=1
format="@name @pinlist sky130_fd_pr__@model L=@L m=@mult"}
C {devices/lab_pin.sym} 200 770 0 0 {name=l119 lab=t2_1}
C {devices/lab_pin.sym} 200 830 0 0 {name=l120 lab=t2_2}
C {devices/lab_pin.sym} 180 800 0 0 {name=l121 lab=VGND}
C {sky130_fd_pr/res_high_po_0p35.sym} 360 800 0 0 {name=XR2_2 L=413.9 model=res_high_po_0p35 spiceprefix=X mult=1
format="@name @pinlist sky130_fd_pr__@model L=@L m=@mult"}
C {devices/lab_pin.sym} 360 770 0 0 {name=l122 lab=t2_2}
C {devices/lab_pin.sym} 360 830 0 0 {name=l123 lab=t2_3}
C {devices/lab_pin.sym} 340 800 0 0 {name=l124 lab=VGND}
C {sky130_fd_pr/res_high_po_0p35.sym} 520 800 0 0 {name=XR2_3 L=413.9 model=res_high_po_0p35 spiceprefix=X mult=1
format="@name @pinlist sky130_fd_pr__@model L=@L m=@mult"}
C {devices/lab_pin.sym} 520 770 0 0 {name=l125 lab=t2_3}
C {devices/lab_pin.sym} 520 830 0 0 {name=l126 lab=CT}
C {devices/lab_pin.sym} 500 800 0 0 {name=l127 lab=VGND}
C {sky130_fd_pr/pfet_01v8.sym} 680 800 0 0 {name=IB3P
model=pfet_01v8
spiceprefix=X
W=2
L=0.15
nf=1
mult=1
ad="'int((@nf + 1)/2) * @W / @nf * 0.29'"
pd="'2*int((@nf + 1)/2) * (@W / @nf + 0.29)'"
as="'int((@nf + 2)/2) * @W / @nf * 0.29'"
ps="'2*int((@nf + 2)/2) * (@W / @nf + 0.29)'"
nrd="'0.29 / @W '"
nrs="'0.29 / @W '"
sa=0
sb=0
sd=0}
C {devices/lab_pin.sym} 700 830 0 0 {name=l128 lab=nb3}
C {devices/lab_pin.sym} 660 800 0 0 {name=l129 lab=B3}
C {devices/lab_pin.sym} 700 770 0 0 {name=l130 lab=VDDC}
C {devices/lab_pin.sym} 700 800 0 0 {name=l131 lab=VDDC}
C {sky130_fd_pr/nfet_01v8.sym} 840 800 0 0 {name=IB3N
model=nfet_01v8
spiceprefix=X
W=1
L=0.15
nf=1
mult=1
ad="'int((@nf + 1)/2) * @W / @nf * 0.29'"
pd="'2*int((@nf + 1)/2) * (@W / @nf + 0.29)'"
as="'int((@nf + 2)/2) * @W / @nf * 0.29'"
ps="'2*int((@nf + 2)/2) * (@W / @nf + 0.29)'"
nrd="'0.29 / @W '"
nrs="'0.29 / @W '"
sa=0
sb=0
sd=0}
C {devices/lab_pin.sym} 860 770 0 0 {name=l132 lab=nb3}
C {devices/lab_pin.sym} 820 800 0 0 {name=l133 lab=B3}
C {devices/lab_pin.sym} 860 830 0 0 {name=l134 lab=VGND}
C {devices/lab_pin.sym} 860 800 0 0 {name=l135 lab=VGND}
C {sky130_fd_pr/pfet_01v8.sym} 1000 800 0 0 {name=MS3
model=pfet_01v8
spiceprefix=X
W=8
L=0.15
nf=1
mult=1
ad="'int((@nf + 1)/2) * @W / @nf * 0.29'"
pd="'2*int((@nf + 1)/2) * (@W / @nf + 0.29)'"
as="'int((@nf + 2)/2) * @W / @nf * 0.29'"
ps="'2*int((@nf + 2)/2) * (@W / @nf + 0.29)'"
nrd="'0.29 / @W '"
nrs="'0.29 / @W '"
sa=0
sb=0
sd=0}
C {devices/lab_pin.sym} 1020 830 0 0 {name=l136 lab=t3}
C {devices/lab_pin.sym} 980 800 0 0 {name=l137 lab=nb3}
C {devices/lab_pin.sym} 1020 770 0 0 {name=l138 lab=VDDC}
C {devices/lab_pin.sym} 1020 800 0 0 {name=l139 lab=VDDC}
C {sky130_fd_pr/res_high_po_0p35.sym} 1160 800 0 0 {name=XR3_0 L=406 model=res_high_po_0p35 spiceprefix=X mult=1
format="@name @pinlist sky130_fd_pr__@model L=@L m=@mult"}
C {devices/lab_pin.sym} 1160 770 0 0 {name=l140 lab=t3}
C {devices/lab_pin.sym} 1160 830 0 0 {name=l141 lab=t3_1}
C {devices/lab_pin.sym} 1140 800 0 0 {name=l142 lab=VGND}
C {sky130_fd_pr/res_high_po_0p35.sym} 1320 800 0 0 {name=XR3_1 L=406 model=res_high_po_0p35 spiceprefix=X mult=1
format="@name @pinlist sky130_fd_pr__@model L=@L m=@mult"}
C {devices/lab_pin.sym} 1320 770 0 0 {name=l143 lab=t3_1}
C {devices/lab_pin.sym} 1320 830 0 0 {name=l144 lab=CT}
C {devices/lab_pin.sym} 1300 800 0 0 {name=l145 lab=VGND}
C {sky130_fd_pr/pfet_01v8.sym} 1480 800 0 0 {name=IB4P
model=pfet_01v8
spiceprefix=X
W=2
L=0.15
nf=1
mult=1
ad="'int((@nf + 1)/2) * @W / @nf * 0.29'"
pd="'2*int((@nf + 1)/2) * (@W / @nf + 0.29)'"
as="'int((@nf + 2)/2) * @W / @nf * 0.29'"
ps="'2*int((@nf + 2)/2) * (@W / @nf + 0.29)'"
nrd="'0.29 / @W '"
nrs="'0.29 / @W '"
sa=0
sb=0
sd=0}
C {devices/lab_pin.sym} 1500 830 0 0 {name=l146 lab=nb4}
C {devices/lab_pin.sym} 1460 800 0 0 {name=l147 lab=B4}
C {devices/lab_pin.sym} 1500 770 0 0 {name=l148 lab=VDDC}
C {devices/lab_pin.sym} 1500 800 0 0 {name=l149 lab=VDDC}
C {sky130_fd_pr/nfet_01v8.sym} 1640 800 0 0 {name=IB4N
model=nfet_01v8
spiceprefix=X
W=1
L=0.15
nf=1
mult=1
ad="'int((@nf + 1)/2) * @W / @nf * 0.29'"
pd="'2*int((@nf + 1)/2) * (@W / @nf + 0.29)'"
as="'int((@nf + 2)/2) * @W / @nf * 0.29'"
ps="'2*int((@nf + 2)/2) * (@W / @nf + 0.29)'"
nrd="'0.29 / @W '"
nrs="'0.29 / @W '"
sa=0
sb=0
sd=0}
C {devices/lab_pin.sym} 1660 770 0 0 {name=l150 lab=nb4}
C {devices/lab_pin.sym} 1620 800 0 0 {name=l151 lab=B4}
C {devices/lab_pin.sym} 1660 830 0 0 {name=l152 lab=VGND}
C {devices/lab_pin.sym} 1660 800 0 0 {name=l153 lab=VGND}
C {sky130_fd_pr/pfet_01v8.sym} 1800 800 0 0 {name=MS4
model=pfet_01v8
spiceprefix=X
W=16
L=0.15
nf=1
mult=1
ad="'int((@nf + 1)/2) * @W / @nf * 0.29'"
pd="'2*int((@nf + 1)/2) * (@W / @nf + 0.29)'"
as="'int((@nf + 2)/2) * @W / @nf * 0.29'"
ps="'2*int((@nf + 2)/2) * (@W / @nf + 0.29)'"
nrd="'0.29 / @W '"
nrs="'0.29 / @W '"
sa=0
sb=0
sd=0}
C {devices/lab_pin.sym} 1820 830 0 0 {name=l154 lab=t4}
C {devices/lab_pin.sym} 1780 800 0 0 {name=l155 lab=nb4}
C {devices/lab_pin.sym} 1820 770 0 0 {name=l156 lab=VDDC}
C {devices/lab_pin.sym} 1820 800 0 0 {name=l157 lab=VDDC}
C {sky130_fd_pr/res_high_po_0p35.sym} 1960 800 0 0 {name=XR4_0 L=402 model=res_high_po_0p35 spiceprefix=X mult=1
format="@name @pinlist sky130_fd_pr__@model L=@L m=@mult"}
C {devices/lab_pin.sym} 1960 770 0 0 {name=l158 lab=t4}
C {devices/lab_pin.sym} 1960 830 0 0 {name=l159 lab=CT}
C {devices/lab_pin.sym} 1940 800 0 0 {name=l160 lab=VGND}
C {sky130_fd_pr/cap_mim_m3_1.sym} 200 1000 0 0 {name=CT W=22.36 L=22.36 MF=4 model=cap_mim_m3_1 spiceprefix=X}
C {devices/lab_pin.sym} 200 970 0 0 {name=l161 lab=CT}
C {devices/lab_pin.sym} 200 1030 0 0 {name=l162 lab=VGND}
C {sky130_fd_pr/nfet_01v8.sym} 360 1000 0 0 {name=MDIS
model=nfet_01v8
spiceprefix=X
W=12
L=0.15
nf=2
mult=1
ad="'int((@nf + 1)/2) * @W / @nf * 0.29'"
pd="'2*int((@nf + 1)/2) * (@W / @nf + 0.29)'"
as="'int((@nf + 2)/2) * @W / @nf * 0.29'"
ps="'2*int((@nf + 2)/2) * (@W / @nf + 0.29)'"
nrd="'0.29 / @W '"
nrs="'0.29 / @W '"
sa=0
sb=0
sd=0}
C {devices/lab_pin.sym} 380 970 0 0 {name=l163 lab=CT}
C {devices/lab_pin.sym} 340 1000 0 0 {name=l164 lab=DIS}
C {devices/lab_pin.sym} 380 1030 0 0 {name=l165 lab=VGND}
C {devices/lab_pin.sym} 380 1000 0 0 {name=l166 lab=VGND}
C {sky130_fd_pr/pfet_01v8.sym} 520 1000 0 0 {name=DG1P
model=pfet_01v8
spiceprefix=X
W=1
L=0.15
nf=1
mult=1
ad="'int((@nf + 1)/2) * @W / @nf * 0.29'"
pd="'2*int((@nf + 1)/2) * (@W / @nf + 0.29)'"
as="'int((@nf + 2)/2) * @W / @nf * 0.29'"
ps="'2*int((@nf + 2)/2) * (@W / @nf + 0.29)'"
nrd="'0.29 / @W '"
nrs="'0.29 / @W '"
sa=0
sb=0
sd=0}
C {devices/lab_pin.sym} 540 1030 0 0 {name=l167 lab=qn}
C {devices/lab_pin.sym} 500 1000 0 0 {name=l168 lab=Q}
C {devices/lab_pin.sym} 540 970 0 0 {name=l169 lab=VDDC}
C {devices/lab_pin.sym} 540 1000 0 0 {name=l170 lab=VDDC}
C {sky130_fd_pr/nfet_01v8.sym} 680 1000 0 0 {name=DG1N
model=nfet_01v8
spiceprefix=X
W=0.5
L=0.15
nf=1
mult=1
ad="'int((@nf + 1)/2) * @W / @nf * 0.29'"
pd="'2*int((@nf + 1)/2) * (@W / @nf + 0.29)'"
as="'int((@nf + 2)/2) * @W / @nf * 0.29'"
ps="'2*int((@nf + 2)/2) * (@W / @nf + 0.29)'"
nrd="'0.29 / @W '"
nrs="'0.29 / @W '"
sa=0
sb=0
sd=0}
C {devices/lab_pin.sym} 700 970 0 0 {name=l171 lab=qn}
C {devices/lab_pin.sym} 660 1000 0 0 {name=l172 lab=Q}
C {devices/lab_pin.sym} 700 1030 0 0 {name=l173 lab=VGND}
C {devices/lab_pin.sym} 700 1000 0 0 {name=l174 lab=VGND}
C {sky130_fd_pr/pfet_01v8.sym} 840 1000 0 0 {name=DG2P
model=pfet_01v8
spiceprefix=X
W=2
L=0.5
nf=1
mult=1
ad="'int((@nf + 1)/2) * @W / @nf * 0.29'"
pd="'2*int((@nf + 1)/2) * (@W / @nf + 0.29)'"
as="'int((@nf + 2)/2) * @W / @nf * 0.29'"
ps="'2*int((@nf + 2)/2) * (@W / @nf + 0.29)'"
nrd="'0.29 / @W '"
nrs="'0.29 / @W '"
sa=0
sb=0
sd=0}
C {devices/lab_pin.sym} 860 1030 0 0 {name=l175 lab=DIS}
C {devices/lab_pin.sym} 820 1000 0 0 {name=l176 lab=qn}
C {devices/lab_pin.sym} 860 970 0 0 {name=l177 lab=VDDC}
C {devices/lab_pin.sym} 860 1000 0 0 {name=l178 lab=VDDC}
C {sky130_fd_pr/nfet_01v8.sym} 1000 1000 0 0 {name=DG2N
model=nfet_01v8
spiceprefix=X
W=1
L=0.5
nf=1
mult=1
ad="'int((@nf + 1)/2) * @W / @nf * 0.29'"
pd="'2*int((@nf + 1)/2) * (@W / @nf + 0.29)'"
as="'int((@nf + 2)/2) * @W / @nf * 0.29'"
ps="'2*int((@nf + 2)/2) * (@W / @nf + 0.29)'"
nrd="'0.29 / @W '"
nrs="'0.29 / @W '"
sa=0
sb=0
sd=0}
C {devices/lab_pin.sym} 1020 970 0 0 {name=l179 lab=DIS}
C {devices/lab_pin.sym} 980 1000 0 0 {name=l180 lab=qn}
C {devices/lab_pin.sym} 1020 1030 0 0 {name=l181 lab=VGND}
C {devices/lab_pin.sym} 1020 1000 0 0 {name=l182 lab=VGND}
C {sky130_fd_pr/cap_mim_m3_1.sym} 1160 1000 0 0 {name=CDIS W=6 L=6 MF=1 model=cap_mim_m3_1 spiceprefix=X}
C {devices/lab_pin.sym} 1160 970 0 0 {name=l183 lab=DIS}
C {devices/lab_pin.sym} 1160 1030 0 0 {name=l184 lab=VGND}
C {sky130_fd_pr/res_high_po_0p35.sym} 1320 1000 0 0 {name=XRD0 L=200 model=res_high_po_0p35 spiceprefix=X mult=1
format="@name @pinlist sky130_fd_pr__@model L=@L m=@mult"}
C {devices/lab_pin.sym} 1320 970 0 0 {name=l185 lab=VDDC}
C {devices/lab_pin.sym} 1320 1030 0 0 {name=l186 lab=d1}
C {devices/lab_pin.sym} 1300 1000 0 0 {name=l187 lab=VGND}
C {sky130_fd_pr/res_high_po_0p35.sym} 1480 1000 0 0 {name=XRD1 L=200 model=res_high_po_0p35 spiceprefix=X mult=1
format="@name @pinlist sky130_fd_pr__@model L=@L m=@mult"}
C {devices/lab_pin.sym} 1480 970 0 0 {name=l188 lab=d1}
C {devices/lab_pin.sym} 1480 1030 0 0 {name=l189 lab=VTH}
C {devices/lab_pin.sym} 1460 1000 0 0 {name=l190 lab=VGND}
C {sky130_fd_pr/res_high_po_0p35.sym} 1640 1000 0 0 {name=XRD2 L=200 model=res_high_po_0p35 spiceprefix=X mult=1
format="@name @pinlist sky130_fd_pr__@model L=@L m=@mult"}
C {devices/lab_pin.sym} 1640 970 0 0 {name=l191 lab=VTH}
C {devices/lab_pin.sym} 1640 1030 0 0 {name=l192 lab=d3}
C {devices/lab_pin.sym} 1620 1000 0 0 {name=l193 lab=VGND}
C {sky130_fd_pr/res_high_po_0p35.sym} 1800 1000 0 0 {name=XRD3 L=200 model=res_high_po_0p35 spiceprefix=X mult=1
format="@name @pinlist sky130_fd_pr__@model L=@L m=@mult"}
C {devices/lab_pin.sym} 1800 970 0 0 {name=l194 lab=d3}
C {devices/lab_pin.sym} 1800 1030 0 0 {name=l195 lab=d4}
C {devices/lab_pin.sym} 1780 1000 0 0 {name=l196 lab=VGND}
C {sky130_fd_pr/res_high_po_0p35.sym} 1960 1000 0 0 {name=XRD4 L=200 model=res_high_po_0p35 spiceprefix=X mult=1
format="@name @pinlist sky130_fd_pr__@model L=@L m=@mult"}
C {devices/lab_pin.sym} 1960 970 0 0 {name=l197 lab=d4}
C {devices/lab_pin.sym} 1960 1030 0 0 {name=l198 lab=VGND}
C {devices/lab_pin.sym} 1940 1000 0 0 {name=l199 lab=VGND}
C {sky130_fd_pr/cap_mim_m3_1.sym} 200 1200 0 0 {name=CTH W=22.36 L=22.36 MF=1 model=cap_mim_m3_1 spiceprefix=X}
C {devices/lab_pin.sym} 200 1170 0 0 {name=l200 lab=VTH}
C {devices/lab_pin.sym} 200 1230 0 0 {name=l201 lab=VGND}
C {sky130_fd_pr/res_high_po_0p35.sym} 360 1200 0 0 {name=XRBIAS L=220 model=res_high_po_0p35 spiceprefix=X mult=1
format="@name @pinlist sky130_fd_pr__@model L=@L m=@mult"}
C {devices/lab_pin.sym} 360 1170 0 0 {name=l202 lab=VDDC}
C {devices/lab_pin.sym} 360 1230 0 0 {name=l203 lab=NB}
C {devices/lab_pin.sym} 340 1200 0 0 {name=l204 lab=VGND}
C {sky130_fd_pr/nfet_01v8.sym} 520 1200 0 0 {name=MB
model=nfet_01v8
spiceprefix=X
W=2
L=0.5
nf=1
mult=1
ad="'int((@nf + 1)/2) * @W / @nf * 0.29'"
pd="'2*int((@nf + 1)/2) * (@W / @nf + 0.29)'"
as="'int((@nf + 2)/2) * @W / @nf * 0.29'"
ps="'2*int((@nf + 2)/2) * (@W / @nf + 0.29)'"
nrd="'0.29 / @W '"
nrs="'0.29 / @W '"
sa=0
sb=0
sd=0}
C {devices/lab_pin.sym} 540 1170 0 0 {name=l205 lab=NB}
C {devices/lab_pin.sym} 500 1200 0 0 {name=l206 lab=NB}
C {devices/lab_pin.sym} 540 1230 0 0 {name=l207 lab=VGND}
C {devices/lab_pin.sym} 540 1200 0 0 {name=l208 lab=VGND}
C {sky130_fd_pr/nfet_01v8.sym} 680 1200 0 0 {name=MT
model=nfet_01v8
spiceprefix=X
W=2
L=0.5
nf=1
mult=4
ad="'int((@nf + 1)/2) * @W / @nf * 0.29'"
pd="'2*int((@nf + 1)/2) * (@W / @nf + 0.29)'"
as="'int((@nf + 2)/2) * @W / @nf * 0.29'"
ps="'2*int((@nf + 2)/2) * (@W / @nf + 0.29)'"
nrd="'0.29 / @W '"
nrs="'0.29 / @W '"
sa=0
sb=0
sd=0}
C {devices/lab_pin.sym} 700 1170 0 0 {name=l209 lab=tail}
C {devices/lab_pin.sym} 660 1200 0 0 {name=l210 lab=NB}
C {devices/lab_pin.sym} 700 1230 0 0 {name=l211 lab=VGND}
C {devices/lab_pin.sym} 700 1200 0 0 {name=l212 lab=VGND}
C {sky130_fd_pr/nfet_01v8.sym} 840 1200 0 0 {name=M1
model=nfet_01v8
spiceprefix=X
W=4
L=0.3
nf=1
mult=1
ad="'int((@nf + 1)/2) * @W / @nf * 0.29'"
pd="'2*int((@nf + 1)/2) * (@W / @nf + 0.29)'"
as="'int((@nf + 2)/2) * @W / @nf * 0.29'"
ps="'2*int((@nf + 2)/2) * (@W / @nf + 0.29)'"
nrd="'0.29 / @W '"
nrs="'0.29 / @W '"
sa=0
sb=0
sd=0}
C {devices/lab_pin.sym} 860 1170 0 0 {name=l213 lab=o1}
C {devices/lab_pin.sym} 820 1200 0 0 {name=l214 lab=CT}
C {devices/lab_pin.sym} 860 1230 0 0 {name=l215 lab=tail}
C {devices/lab_pin.sym} 860 1200 0 0 {name=l216 lab=VGND}
C {sky130_fd_pr/nfet_01v8.sym} 1000 1200 0 0 {name=M2
model=nfet_01v8
spiceprefix=X
W=4
L=0.3
nf=1
mult=1
ad="'int((@nf + 1)/2) * @W / @nf * 0.29'"
pd="'2*int((@nf + 1)/2) * (@W / @nf + 0.29)'"
as="'int((@nf + 2)/2) * @W / @nf * 0.29'"
ps="'2*int((@nf + 2)/2) * (@W / @nf + 0.29)'"
nrd="'0.29 / @W '"
nrs="'0.29 / @W '"
sa=0
sb=0
sd=0}
C {devices/lab_pin.sym} 1020 1170 0 0 {name=l217 lab=o2}
C {devices/lab_pin.sym} 980 1200 0 0 {name=l218 lab=VTH}
C {devices/lab_pin.sym} 1020 1230 0 0 {name=l219 lab=tail}
C {devices/lab_pin.sym} 1020 1200 0 0 {name=l220 lab=VGND}
C {sky130_fd_pr/pfet_01v8.sym} 1160 1200 0 0 {name=M3
model=pfet_01v8
spiceprefix=X
W=3
L=0.3
nf=1
mult=1
ad="'int((@nf + 1)/2) * @W / @nf * 0.29'"
pd="'2*int((@nf + 1)/2) * (@W / @nf + 0.29)'"
as="'int((@nf + 2)/2) * @W / @nf * 0.29'"
ps="'2*int((@nf + 2)/2) * (@W / @nf + 0.29)'"
nrd="'0.29 / @W '"
nrs="'0.29 / @W '"
sa=0
sb=0
sd=0}
C {devices/lab_pin.sym} 1180 1230 0 0 {name=l221 lab=o2}
C {devices/lab_pin.sym} 1140 1200 0 0 {name=l222 lab=o2}
C {devices/lab_pin.sym} 1180 1170 0 0 {name=l223 lab=VDDC}
C {devices/lab_pin.sym} 1180 1200 0 0 {name=l224 lab=VDDC}
C {sky130_fd_pr/pfet_01v8.sym} 1320 1200 0 0 {name=M4
model=pfet_01v8
spiceprefix=X
W=3
L=0.3
nf=1
mult=1
ad="'int((@nf + 1)/2) * @W / @nf * 0.29'"
pd="'2*int((@nf + 1)/2) * (@W / @nf + 0.29)'"
as="'int((@nf + 2)/2) * @W / @nf * 0.29'"
ps="'2*int((@nf + 2)/2) * (@W / @nf + 0.29)'"
nrd="'0.29 / @W '"
nrs="'0.29 / @W '"
sa=0
sb=0
sd=0}
C {devices/lab_pin.sym} 1340 1230 0 0 {name=l225 lab=o1}
C {devices/lab_pin.sym} 1300 1200 0 0 {name=l226 lab=o2}
C {devices/lab_pin.sym} 1340 1170 0 0 {name=l227 lab=VDDC}
C {devices/lab_pin.sym} 1340 1200 0 0 {name=l228 lab=VDDC}
C {sky130_fd_pr/pfet_01v8.sym} 1480 1200 0 0 {name=M5
model=pfet_01v8
spiceprefix=X
W=4
L=0.3
nf=1
mult=1
ad="'int((@nf + 1)/2) * @W / @nf * 0.29'"
pd="'2*int((@nf + 1)/2) * (@W / @nf + 0.29)'"
as="'int((@nf + 2)/2) * @W / @nf * 0.29'"
ps="'2*int((@nf + 2)/2) * (@W / @nf + 0.29)'"
nrd="'0.29 / @W '"
nrs="'0.29 / @W '"
sa=0
sb=0
sd=0}
C {devices/lab_pin.sym} 1500 1230 0 0 {name=l229 lab=cmp}
C {devices/lab_pin.sym} 1460 1200 0 0 {name=l230 lab=o1}
C {devices/lab_pin.sym} 1500 1170 0 0 {name=l231 lab=VDDC}
C {devices/lab_pin.sym} 1500 1200 0 0 {name=l232 lab=VDDC}
C {sky130_fd_pr/nfet_01v8.sym} 1640 1200 0 0 {name=M6
model=nfet_01v8
spiceprefix=X
W=2
L=0.5
nf=1
mult=2
ad="'int((@nf + 1)/2) * @W / @nf * 0.29'"
pd="'2*int((@nf + 1)/2) * (@W / @nf + 0.29)'"
as="'int((@nf + 2)/2) * @W / @nf * 0.29'"
ps="'2*int((@nf + 2)/2) * (@W / @nf + 0.29)'"
nrd="'0.29 / @W '"
nrs="'0.29 / @W '"
sa=0
sb=0
sd=0}
C {devices/lab_pin.sym} 1660 1170 0 0 {name=l233 lab=cmp}
C {devices/lab_pin.sym} 1620 1200 0 0 {name=l234 lab=NB}
C {devices/lab_pin.sym} 1660 1230 0 0 {name=l235 lab=VGND}
C {devices/lab_pin.sym} 1660 1200 0 0 {name=l236 lab=VGND}
C {sky130_fd_pr/pfet_01v8.sym} 1800 1200 0 0 {name=I1P
model=pfet_01v8
spiceprefix=X
W=2
L=0.15
nf=1
mult=1
ad="'int((@nf + 1)/2) * @W / @nf * 0.29'"
pd="'2*int((@nf + 1)/2) * (@W / @nf + 0.29)'"
as="'int((@nf + 2)/2) * @W / @nf * 0.29'"
ps="'2*int((@nf + 2)/2) * (@W / @nf + 0.29)'"
nrd="'0.29 / @W '"
nrs="'0.29 / @W '"
sa=0
sb=0
sd=0}
C {devices/lab_pin.sym} 1820 1230 0 0 {name=l237 lab=cmpb}
C {devices/lab_pin.sym} 1780 1200 0 0 {name=l238 lab=cmp}
C {devices/lab_pin.sym} 1820 1170 0 0 {name=l239 lab=VDDC}
C {devices/lab_pin.sym} 1820 1200 0 0 {name=l240 lab=VDDC}
C {sky130_fd_pr/nfet_01v8.sym} 1960 1200 0 0 {name=I1N
model=nfet_01v8
spiceprefix=X
W=1
L=0.15
nf=1
mult=1
ad="'int((@nf + 1)/2) * @W / @nf * 0.29'"
pd="'2*int((@nf + 1)/2) * (@W / @nf + 0.29)'"
as="'int((@nf + 2)/2) * @W / @nf * 0.29'"
ps="'2*int((@nf + 2)/2) * (@W / @nf + 0.29)'"
nrd="'0.29 / @W '"
nrs="'0.29 / @W '"
sa=0
sb=0
sd=0}
C {devices/lab_pin.sym} 1980 1170 0 0 {name=l241 lab=cmpb}
C {devices/lab_pin.sym} 1940 1200 0 0 {name=l242 lab=cmp}
C {devices/lab_pin.sym} 1980 1230 0 0 {name=l243 lab=VGND}
C {devices/lab_pin.sym} 1980 1200 0 0 {name=l244 lab=VGND}
C {sky130_fd_pr/pfet_01v8.sym} 200 1400 0 0 {name=I2P
model=pfet_01v8
spiceprefix=X
W=4
L=0.15
nf=1
mult=1
ad="'int((@nf + 1)/2) * @W / @nf * 0.29'"
pd="'2*int((@nf + 1)/2) * (@W / @nf + 0.29)'"
as="'int((@nf + 2)/2) * @W / @nf * 0.29'"
ps="'2*int((@nf + 2)/2) * (@W / @nf + 0.29)'"
nrd="'0.29 / @W '"
nrs="'0.29 / @W '"
sa=0
sb=0
sd=0}
C {devices/lab_pin.sym} 220 1430 0 0 {name=l245 lab=S}
C {devices/lab_pin.sym} 180 1400 0 0 {name=l246 lab=cmpb}
C {devices/lab_pin.sym} 220 1370 0 0 {name=l247 lab=VDDC}
C {devices/lab_pin.sym} 220 1400 0 0 {name=l248 lab=VDDC}
C {sky130_fd_pr/nfet_01v8.sym} 360 1400 0 0 {name=I2N
model=nfet_01v8
spiceprefix=X
W=2
L=0.15
nf=1
mult=1
ad="'int((@nf + 1)/2) * @W / @nf * 0.29'"
pd="'2*int((@nf + 1)/2) * (@W / @nf + 0.29)'"
as="'int((@nf + 2)/2) * @W / @nf * 0.29'"
ps="'2*int((@nf + 2)/2) * (@W / @nf + 0.29)'"
nrd="'0.29 / @W '"
nrs="'0.29 / @W '"
sa=0
sb=0
sd=0}
C {devices/lab_pin.sym} 380 1370 0 0 {name=l249 lab=S}
C {devices/lab_pin.sym} 340 1400 0 0 {name=l250 lab=cmpb}
C {devices/lab_pin.sym} 380 1430 0 0 {name=l251 lab=VGND}
C {devices/lab_pin.sym} 380 1400 0 0 {name=l252 lab=VGND}
C {sky130_fd_pr/pfet_01v8.sym} 520 1400 0 0 {name=NQPA
model=pfet_01v8
spiceprefix=X
W=4
L=0.15
nf=1
mult=1
ad="'int((@nf + 1)/2) * @W / @nf * 0.29'"
pd="'2*int((@nf + 1)/2) * (@W / @nf + 0.29)'"
as="'int((@nf + 2)/2) * @W / @nf * 0.29'"
ps="'2*int((@nf + 2)/2) * (@W / @nf + 0.29)'"
nrd="'0.29 / @W '"
nrs="'0.29 / @W '"
sa=0
sb=0
sd=0}
C {devices/lab_pin.sym} 540 1430 0 0 {name=l253 lab=XNQ_x}
C {devices/lab_pin.sym} 500 1400 0 0 {name=l254 lab=R}
C {devices/lab_pin.sym} 540 1370 0 0 {name=l255 lab=VDDC}
C {devices/lab_pin.sym} 540 1400 0 0 {name=l256 lab=VDDC}
C {sky130_fd_pr/pfet_01v8.sym} 680 1400 0 0 {name=NQPB
model=pfet_01v8
spiceprefix=X
W=4
L=0.15
nf=1
mult=1
ad="'int((@nf + 1)/2) * @W / @nf * 0.29'"
pd="'2*int((@nf + 1)/2) * (@W / @nf + 0.29)'"
as="'int((@nf + 2)/2) * @W / @nf * 0.29'"
ps="'2*int((@nf + 2)/2) * (@W / @nf + 0.29)'"
nrd="'0.29 / @W '"
nrs="'0.29 / @W '"
sa=0
sb=0
sd=0}
C {devices/lab_pin.sym} 700 1430 0 0 {name=l257 lab=Q}
C {devices/lab_pin.sym} 660 1400 0 0 {name=l258 lab=QB}
C {devices/lab_pin.sym} 700 1370 0 0 {name=l259 lab=XNQ_x}
C {devices/lab_pin.sym} 700 1400 0 0 {name=l260 lab=VDDC}
C {sky130_fd_pr/nfet_01v8.sym} 840 1400 0 0 {name=NQNA
model=nfet_01v8
spiceprefix=X
W=1
L=0.15
nf=1
mult=1
ad="'int((@nf + 1)/2) * @W / @nf * 0.29'"
pd="'2*int((@nf + 1)/2) * (@W / @nf + 0.29)'"
as="'int((@nf + 2)/2) * @W / @nf * 0.29'"
ps="'2*int((@nf + 2)/2) * (@W / @nf + 0.29)'"
nrd="'0.29 / @W '"
nrs="'0.29 / @W '"
sa=0
sb=0
sd=0}
C {devices/lab_pin.sym} 860 1370 0 0 {name=l261 lab=Q}
C {devices/lab_pin.sym} 820 1400 0 0 {name=l262 lab=R}
C {devices/lab_pin.sym} 860 1430 0 0 {name=l263 lab=VGND}
C {devices/lab_pin.sym} 860 1400 0 0 {name=l264 lab=VGND}
C {sky130_fd_pr/nfet_01v8.sym} 1000 1400 0 0 {name=NQNB
model=nfet_01v8
spiceprefix=X
W=1
L=0.15
nf=1
mult=1
ad="'int((@nf + 1)/2) * @W / @nf * 0.29'"
pd="'2*int((@nf + 1)/2) * (@W / @nf + 0.29)'"
as="'int((@nf + 2)/2) * @W / @nf * 0.29'"
ps="'2*int((@nf + 2)/2) * (@W / @nf + 0.29)'"
nrd="'0.29 / @W '"
nrs="'0.29 / @W '"
sa=0
sb=0
sd=0}
C {devices/lab_pin.sym} 1020 1370 0 0 {name=l265 lab=Q}
C {devices/lab_pin.sym} 980 1400 0 0 {name=l266 lab=QB}
C {devices/lab_pin.sym} 1020 1430 0 0 {name=l267 lab=VGND}
C {devices/lab_pin.sym} 1020 1400 0 0 {name=l268 lab=VGND}
C {sky130_fd_pr/pfet_01v8.sym} 1160 1400 0 0 {name=NQBPA
model=pfet_01v8
spiceprefix=X
W=4
L=0.15
nf=1
mult=1
ad="'int((@nf + 1)/2) * @W / @nf * 0.29'"
pd="'2*int((@nf + 1)/2) * (@W / @nf + 0.29)'"
as="'int((@nf + 2)/2) * @W / @nf * 0.29'"
ps="'2*int((@nf + 2)/2) * (@W / @nf + 0.29)'"
nrd="'0.29 / @W '"
nrs="'0.29 / @W '"
sa=0
sb=0
sd=0}
C {devices/lab_pin.sym} 1180 1430 0 0 {name=l269 lab=XNQB_x}
C {devices/lab_pin.sym} 1140 1400 0 0 {name=l270 lab=S}
C {devices/lab_pin.sym} 1180 1370 0 0 {name=l271 lab=VDDC}
C {devices/lab_pin.sym} 1180 1400 0 0 {name=l272 lab=VDDC}
C {sky130_fd_pr/pfet_01v8.sym} 1320 1400 0 0 {name=NQBPB
model=pfet_01v8
spiceprefix=X
W=4
L=0.15
nf=1
mult=1
ad="'int((@nf + 1)/2) * @W / @nf * 0.29'"
pd="'2*int((@nf + 1)/2) * (@W / @nf + 0.29)'"
as="'int((@nf + 2)/2) * @W / @nf * 0.29'"
ps="'2*int((@nf + 2)/2) * (@W / @nf + 0.29)'"
nrd="'0.29 / @W '"
nrs="'0.29 / @W '"
sa=0
sb=0
sd=0}
C {devices/lab_pin.sym} 1340 1430 0 0 {name=l273 lab=QB}
C {devices/lab_pin.sym} 1300 1400 0 0 {name=l274 lab=Q}
C {devices/lab_pin.sym} 1340 1370 0 0 {name=l275 lab=XNQB_x}
C {devices/lab_pin.sym} 1340 1400 0 0 {name=l276 lab=VDDC}
C {sky130_fd_pr/nfet_01v8.sym} 1480 1400 0 0 {name=NQBNA
model=nfet_01v8
spiceprefix=X
W=1
L=0.15
nf=1
mult=1
ad="'int((@nf + 1)/2) * @W / @nf * 0.29'"
pd="'2*int((@nf + 1)/2) * (@W / @nf + 0.29)'"
as="'int((@nf + 2)/2) * @W / @nf * 0.29'"
ps="'2*int((@nf + 2)/2) * (@W / @nf + 0.29)'"
nrd="'0.29 / @W '"
nrs="'0.29 / @W '"
sa=0
sb=0
sd=0}
C {devices/lab_pin.sym} 1500 1370 0 0 {name=l277 lab=QB}
C {devices/lab_pin.sym} 1460 1400 0 0 {name=l278 lab=S}
C {devices/lab_pin.sym} 1500 1430 0 0 {name=l279 lab=VGND}
C {devices/lab_pin.sym} 1500 1400 0 0 {name=l280 lab=VGND}
C {sky130_fd_pr/nfet_01v8.sym} 1640 1400 0 0 {name=NQBNB
model=nfet_01v8
spiceprefix=X
W=1
L=0.15
nf=1
mult=1
ad="'int((@nf + 1)/2) * @W / @nf * 0.29'"
pd="'2*int((@nf + 1)/2) * (@W / @nf + 0.29)'"
as="'int((@nf + 2)/2) * @W / @nf * 0.29'"
ps="'2*int((@nf + 2)/2) * (@W / @nf + 0.29)'"
nrd="'0.29 / @W '"
nrs="'0.29 / @W '"
sa=0
sb=0
sd=0}
C {devices/lab_pin.sym} 1660 1370 0 0 {name=l281 lab=QB}
C {devices/lab_pin.sym} 1620 1400 0 0 {name=l282 lab=Q}
C {devices/lab_pin.sym} 1660 1430 0 0 {name=l283 lab=VGND}
C {devices/lab_pin.sym} 1660 1400 0 0 {name=l284 lab=VGND}
C {sky130_fd_pr/pfet_01v8.sym} 1800 1400 0 0 {name=D1P
model=pfet_01v8
spiceprefix=X
W=1
L=1
nf=1
mult=1
ad="'int((@nf + 1)/2) * @W / @nf * 0.29'"
pd="'2*int((@nf + 1)/2) * (@W / @nf + 0.29)'"
as="'int((@nf + 2)/2) * @W / @nf * 0.29'"
ps="'2*int((@nf + 2)/2) * (@W / @nf + 0.29)'"
nrd="'0.29 / @W '"
nrs="'0.29 / @W '"
sa=0
sb=0
sd=0}
C {devices/lab_pin.sym} 1820 1430 0 0 {name=l285 lab=a1}
C {devices/lab_pin.sym} 1780 1400 0 0 {name=l286 lab=Q}
C {devices/lab_pin.sym} 1820 1370 0 0 {name=l287 lab=VDDC}
C {devices/lab_pin.sym} 1820 1400 0 0 {name=l288 lab=VDDC}
C {sky130_fd_pr/nfet_01v8.sym} 1960 1400 0 0 {name=D1N
model=nfet_01v8
spiceprefix=X
W=0.5
L=1
nf=1
mult=1
ad="'int((@nf + 1)/2) * @W / @nf * 0.29'"
pd="'2*int((@nf + 1)/2) * (@W / @nf + 0.29)'"
as="'int((@nf + 2)/2) * @W / @nf * 0.29'"
ps="'2*int((@nf + 2)/2) * (@W / @nf + 0.29)'"
nrd="'0.29 / @W '"
nrs="'0.29 / @W '"
sa=0
sb=0
sd=0}
C {devices/lab_pin.sym} 1980 1370 0 0 {name=l289 lab=a1}
C {devices/lab_pin.sym} 1940 1400 0 0 {name=l290 lab=Q}
C {devices/lab_pin.sym} 1980 1430 0 0 {name=l291 lab=VGND}
C {devices/lab_pin.sym} 1980 1400 0 0 {name=l292 lab=VGND}
C {sky130_fd_pr/cap_mim_m3_1.sym} 200 1600 0 0 {name=CD1 W=9 L=9 MF=1 model=cap_mim_m3_1 spiceprefix=X}
C {devices/lab_pin.sym} 200 1570 0 0 {name=l293 lab=a1}
C {devices/lab_pin.sym} 200 1630 0 0 {name=l294 lab=VGND}
C {sky130_fd_pr/pfet_01v8.sym} 360 1600 0 0 {name=D2P
model=pfet_01v8
spiceprefix=X
W=1
L=0.5
nf=1
mult=1
ad="'int((@nf + 1)/2) * @W / @nf * 0.29'"
pd="'2*int((@nf + 1)/2) * (@W / @nf + 0.29)'"
as="'int((@nf + 2)/2) * @W / @nf * 0.29'"
ps="'2*int((@nf + 2)/2) * (@W / @nf + 0.29)'"
nrd="'0.29 / @W '"
nrs="'0.29 / @W '"
sa=0
sb=0
sd=0}
C {devices/lab_pin.sym} 380 1630 0 0 {name=l295 lab=a2}
C {devices/lab_pin.sym} 340 1600 0 0 {name=l296 lab=a1}
C {devices/lab_pin.sym} 380 1570 0 0 {name=l297 lab=VDDC}
C {devices/lab_pin.sym} 380 1600 0 0 {name=l298 lab=VDDC}
C {sky130_fd_pr/nfet_01v8.sym} 520 1600 0 0 {name=D2N
model=nfet_01v8
spiceprefix=X
W=0.5
L=0.5
nf=1
mult=1
ad="'int((@nf + 1)/2) * @W / @nf * 0.29'"
pd="'2*int((@nf + 1)/2) * (@W / @nf + 0.29)'"
as="'int((@nf + 2)/2) * @W / @nf * 0.29'"
ps="'2*int((@nf + 2)/2) * (@W / @nf + 0.29)'"
nrd="'0.29 / @W '"
nrs="'0.29 / @W '"
sa=0
sb=0
sd=0}
C {devices/lab_pin.sym} 540 1570 0 0 {name=l299 lab=a2}
C {devices/lab_pin.sym} 500 1600 0 0 {name=l300 lab=a1}
C {devices/lab_pin.sym} 540 1630 0 0 {name=l301 lab=VGND}
C {devices/lab_pin.sym} 540 1600 0 0 {name=l302 lab=VGND}
C {sky130_fd_pr/pfet_01v8.sym} 680 1600 0 0 {name=D3P
model=pfet_01v8
spiceprefix=X
W=1
L=1
nf=1
mult=1
ad="'int((@nf + 1)/2) * @W / @nf * 0.29'"
pd="'2*int((@nf + 1)/2) * (@W / @nf + 0.29)'"
as="'int((@nf + 2)/2) * @W / @nf * 0.29'"
ps="'2*int((@nf + 2)/2) * (@W / @nf + 0.29)'"
nrd="'0.29 / @W '"
nrs="'0.29 / @W '"
sa=0
sb=0
sd=0}
C {devices/lab_pin.sym} 700 1630 0 0 {name=l303 lab=a3}
C {devices/lab_pin.sym} 660 1600 0 0 {name=l304 lab=a2}
C {devices/lab_pin.sym} 700 1570 0 0 {name=l305 lab=VDDC}
C {devices/lab_pin.sym} 700 1600 0 0 {name=l306 lab=VDDC}
C {sky130_fd_pr/nfet_01v8.sym} 840 1600 0 0 {name=D3N
model=nfet_01v8
spiceprefix=X
W=0.5
L=1
nf=1
mult=1
ad="'int((@nf + 1)/2) * @W / @nf * 0.29'"
pd="'2*int((@nf + 1)/2) * (@W / @nf + 0.29)'"
as="'int((@nf + 2)/2) * @W / @nf * 0.29'"
ps="'2*int((@nf + 2)/2) * (@W / @nf + 0.29)'"
nrd="'0.29 / @W '"
nrs="'0.29 / @W '"
sa=0
sb=0
sd=0}
C {devices/lab_pin.sym} 860 1570 0 0 {name=l307 lab=a3}
C {devices/lab_pin.sym} 820 1600 0 0 {name=l308 lab=a2}
C {devices/lab_pin.sym} 860 1630 0 0 {name=l309 lab=VGND}
C {devices/lab_pin.sym} 860 1600 0 0 {name=l310 lab=VGND}
C {sky130_fd_pr/cap_mim_m3_1.sym} 1000 1600 0 0 {name=CD3 W=9 L=9 MF=1 model=cap_mim_m3_1 spiceprefix=X}
C {devices/lab_pin.sym} 1000 1570 0 0 {name=l311 lab=a3}
C {devices/lab_pin.sym} 1000 1630 0 0 {name=l312 lab=VGND}
C {sky130_fd_pr/pfet_01v8.sym} 1160 1600 0 0 {name=D4P
model=pfet_01v8
spiceprefix=X
W=2
L=0.15
nf=1
mult=1
ad="'int((@nf + 1)/2) * @W / @nf * 0.29'"
pd="'2*int((@nf + 1)/2) * (@W / @nf + 0.29)'"
as="'int((@nf + 2)/2) * @W / @nf * 0.29'"
ps="'2*int((@nf + 2)/2) * (@W / @nf + 0.29)'"
nrd="'0.29 / @W '"
nrs="'0.29 / @W '"
sa=0
sb=0
sd=0}
C {devices/lab_pin.sym} 1180 1630 0 0 {name=l313 lab=R}
C {devices/lab_pin.sym} 1140 1600 0 0 {name=l314 lab=a3}
C {devices/lab_pin.sym} 1180 1570 0 0 {name=l315 lab=VDDC}
C {devices/lab_pin.sym} 1180 1600 0 0 {name=l316 lab=VDDC}
C {sky130_fd_pr/nfet_01v8.sym} 1320 1600 0 0 {name=D4N
model=nfet_01v8
spiceprefix=X
W=1
L=0.15
nf=1
mult=1
ad="'int((@nf + 1)/2) * @W / @nf * 0.29'"
pd="'2*int((@nf + 1)/2) * (@W / @nf + 0.29)'"
as="'int((@nf + 2)/2) * @W / @nf * 0.29'"
ps="'2*int((@nf + 2)/2) * (@W / @nf + 0.29)'"
nrd="'0.29 / @W '"
nrs="'0.29 / @W '"
sa=0
sb=0
sd=0}
C {devices/lab_pin.sym} 1340 1570 0 0 {name=l317 lab=R}
C {devices/lab_pin.sym} 1300 1600 0 0 {name=l318 lab=a3}
C {devices/lab_pin.sym} 1340 1630 0 0 {name=l319 lab=VGND}
C {devices/lab_pin.sym} 1340 1600 0 0 {name=l320 lab=VGND}
C {sky130_fd_pr/pfet_01v8.sym} 1480 1600 0 0 {name=C1P
model=pfet_01v8
spiceprefix=X
W=2
L=0.15
nf=1
mult=1
ad="'int((@nf + 1)/2) * @W / @nf * 0.29'"
pd="'2*int((@nf + 1)/2) * (@W / @nf + 0.29)'"
as="'int((@nf + 2)/2) * @W / @nf * 0.29'"
ps="'2*int((@nf + 2)/2) * (@W / @nf + 0.29)'"
nrd="'0.29 / @W '"
nrs="'0.29 / @W '"
sa=0
sb=0
sd=0}
C {devices/lab_pin.sym} 1500 1630 0 0 {name=l321 lab=clkb}
C {devices/lab_pin.sym} 1460 1600 0 0 {name=l322 lab=Q}
C {devices/lab_pin.sym} 1500 1570 0 0 {name=l323 lab=VDDC}
C {devices/lab_pin.sym} 1500 1600 0 0 {name=l324 lab=VDDC}
C {sky130_fd_pr/nfet_01v8.sym} 1640 1600 0 0 {name=C1N
model=nfet_01v8
spiceprefix=X
W=1
L=0.15
nf=1
mult=1
ad="'int((@nf + 1)/2) * @W / @nf * 0.29'"
pd="'2*int((@nf + 1)/2) * (@W / @nf + 0.29)'"
as="'int((@nf + 2)/2) * @W / @nf * 0.29'"
ps="'2*int((@nf + 2)/2) * (@W / @nf + 0.29)'"
nrd="'0.29 / @W '"
nrs="'0.29 / @W '"
sa=0
sb=0
sd=0}
C {devices/lab_pin.sym} 1660 1570 0 0 {name=l325 lab=clkb}
C {devices/lab_pin.sym} 1620 1600 0 0 {name=l326 lab=Q}
C {devices/lab_pin.sym} 1660 1630 0 0 {name=l327 lab=VGND}
C {devices/lab_pin.sym} 1660 1600 0 0 {name=l328 lab=VGND}
C {sky130_fd_pr/pfet_01v8.sym} 1800 1600 0 0 {name=C2P
model=pfet_01v8
spiceprefix=X
W=4
L=0.15
nf=1
mult=1
ad="'int((@nf + 1)/2) * @W / @nf * 0.29'"
pd="'2*int((@nf + 1)/2) * (@W / @nf + 0.29)'"
as="'int((@nf + 2)/2) * @W / @nf * 0.29'"
ps="'2*int((@nf + 2)/2) * (@W / @nf + 0.29)'"
nrd="'0.29 / @W '"
nrs="'0.29 / @W '"
sa=0
sb=0
sd=0}
C {devices/lab_pin.sym} 1820 1630 0 0 {name=l329 lab=CLK}
C {devices/lab_pin.sym} 1780 1600 0 0 {name=l330 lab=clkb}
C {devices/lab_pin.sym} 1820 1570 0 0 {name=l331 lab=VDDC}
C {devices/lab_pin.sym} 1820 1600 0 0 {name=l332 lab=VDDC}
C {sky130_fd_pr/nfet_01v8.sym} 1960 1600 0 0 {name=C2N
model=nfet_01v8
spiceprefix=X
W=2
L=0.15
nf=1
mult=1
ad="'int((@nf + 1)/2) * @W / @nf * 0.29'"
pd="'2*int((@nf + 1)/2) * (@W / @nf + 0.29)'"
as="'int((@nf + 2)/2) * @W / @nf * 0.29'"
ps="'2*int((@nf + 2)/2) * (@W / @nf + 0.29)'"
nrd="'0.29 / @W '"
nrs="'0.29 / @W '"
sa=0
sb=0
sd=0}
C {devices/lab_pin.sym} 1980 1570 0 0 {name=l333 lab=CLK}
C {devices/lab_pin.sym} 1940 1600 0 0 {name=l334 lab=clkb}
C {devices/lab_pin.sym} 1980 1630 0 0 {name=l335 lab=VGND}
C {devices/lab_pin.sym} 1980 1600 0 0 {name=l336 lab=VGND}
C {sky130_fd_pr/pfet_01v8.sym} 200 1800 0 0 {name=NRPA
model=pfet_01v8
spiceprefix=X
W=4
L=0.15
nf=1
mult=1
ad="'int((@nf + 1)/2) * @W / @nf * 0.29'"
pd="'2*int((@nf + 1)/2) * (@W / @nf + 0.29)'"
as="'int((@nf + 2)/2) * @W / @nf * 0.29'"
ps="'2*int((@nf + 2)/2) * (@W / @nf + 0.29)'"
nrd="'0.29 / @W '"
nrs="'0.29 / @W '"
sa=0
sb=0
sd=0}
C {devices/lab_pin.sym} 220 1830 0 0 {name=l337 lab=XNR_x}
C {devices/lab_pin.sym} 180 1800 0 0 {name=l338 lab=Q}
C {devices/lab_pin.sym} 220 1770 0 0 {name=l339 lab=VDDC}
C {devices/lab_pin.sym} 220 1800 0 0 {name=l340 lab=VDDC}
C {sky130_fd_pr/pfet_01v8.sym} 360 1800 0 0 {name=NRPB
model=pfet_01v8
spiceprefix=X
W=4
L=0.15
nf=1
mult=1
ad="'int((@nf + 1)/2) * @W / @nf * 0.29'"
pd="'2*int((@nf + 1)/2) * (@W / @nf + 0.29)'"
as="'int((@nf + 2)/2) * @W / @nf * 0.29'"
ps="'2*int((@nf + 2)/2) * (@W / @nf + 0.29)'"
nrd="'0.29 / @W '"
nrs="'0.29 / @W '"
sa=0
sb=0
sd=0}
C {devices/lab_pin.sym} 380 1830 0 0 {name=l341 lab=rstb}
C {devices/lab_pin.sym} 340 1800 0 0 {name=l342 lab=R}
C {devices/lab_pin.sym} 380 1770 0 0 {name=l343 lab=XNR_x}
C {devices/lab_pin.sym} 380 1800 0 0 {name=l344 lab=VDDC}
C {sky130_fd_pr/nfet_01v8.sym} 520 1800 0 0 {name=NRNA
model=nfet_01v8
spiceprefix=X
W=1
L=0.15
nf=1
mult=1
ad="'int((@nf + 1)/2) * @W / @nf * 0.29'"
pd="'2*int((@nf + 1)/2) * (@W / @nf + 0.29)'"
as="'int((@nf + 2)/2) * @W / @nf * 0.29'"
ps="'2*int((@nf + 2)/2) * (@W / @nf + 0.29)'"
nrd="'0.29 / @W '"
nrs="'0.29 / @W '"
sa=0
sb=0
sd=0}
C {devices/lab_pin.sym} 540 1770 0 0 {name=l345 lab=rstb}
C {devices/lab_pin.sym} 500 1800 0 0 {name=l346 lab=Q}
C {devices/lab_pin.sym} 540 1830 0 0 {name=l347 lab=VGND}
C {devices/lab_pin.sym} 540 1800 0 0 {name=l348 lab=VGND}
C {sky130_fd_pr/nfet_01v8.sym} 680 1800 0 0 {name=NRNB
model=nfet_01v8
spiceprefix=X
W=1
L=0.15
nf=1
mult=1
ad="'int((@nf + 1)/2) * @W / @nf * 0.29'"
pd="'2*int((@nf + 1)/2) * (@W / @nf + 0.29)'"
as="'int((@nf + 2)/2) * @W / @nf * 0.29'"
ps="'2*int((@nf + 2)/2) * (@W / @nf + 0.29)'"
nrd="'0.29 / @W '"
nrs="'0.29 / @W '"
sa=0
sb=0
sd=0}
C {devices/lab_pin.sym} 700 1770 0 0 {name=l349 lab=rstb}
C {devices/lab_pin.sym} 660 1800 0 0 {name=l350 lab=R}
C {devices/lab_pin.sym} 700 1830 0 0 {name=l351 lab=VGND}
C {devices/lab_pin.sym} 700 1800 0 0 {name=l352 lab=VGND}
C {sky130_fd_pr/pfet_01v8.sym} 840 1800 0 0 {name=RIP
model=pfet_01v8
spiceprefix=X
W=8
L=0.8
nf=1
mult=1
ad="'int((@nf + 1)/2) * @W / @nf * 0.29'"
pd="'2*int((@nf + 1)/2) * (@W / @nf + 0.29)'"
as="'int((@nf + 2)/2) * @W / @nf * 0.29'"
ps="'2*int((@nf + 2)/2) * (@W / @nf + 0.29)'"
nrd="'0.29 / @W '"
nrs="'0.29 / @W '"
sa=0
sb=0
sd=0}
C {devices/lab_pin.sym} 860 1830 0 0 {name=l353 lab=RST}
C {devices/lab_pin.sym} 820 1800 0 0 {name=l354 lab=rstb}
C {devices/lab_pin.sym} 860 1770 0 0 {name=l355 lab=VDDC}
C {devices/lab_pin.sym} 860 1800 0 0 {name=l356 lab=VDDC}
C {sky130_fd_pr/nfet_01v8.sym} 1000 1800 0 0 {name=RIN
model=nfet_01v8
spiceprefix=X
W=0.5
L=0.8
nf=1
mult=1
ad="'int((@nf + 1)/2) * @W / @nf * 0.29'"
pd="'2*int((@nf + 1)/2) * (@W / @nf + 0.29)'"
as="'int((@nf + 2)/2) * @W / @nf * 0.29'"
ps="'2*int((@nf + 2)/2) * (@W / @nf + 0.29)'"
nrd="'0.29 / @W '"
nrs="'0.29 / @W '"
sa=0
sb=0
sd=0}
C {devices/lab_pin.sym} 1020 1770 0 0 {name=l357 lab=RST}
C {devices/lab_pin.sym} 980 1800 0 0 {name=l358 lab=rstb}
C {devices/lab_pin.sym} 1020 1830 0 0 {name=l359 lab=VGND}
C {devices/lab_pin.sym} 1020 1800 0 0 {name=l360 lab=VGND}
C {sky130_fd_pr/cap_mim_m3_1.sym} 1160 1800 0 0 {name=CRST W=10 L=10 MF=1 model=cap_mim_m3_1 spiceprefix=X}
C {devices/lab_pin.sym} 1160 1770 0 0 {name=l361 lab=RST}
C {devices/lab_pin.sym} 1160 1830 0 0 {name=l362 lab=VGND}
C {sky130_fd_pr/res_high_po_0p35.sym} 1320 1800 0 0 {name=XRR L=2095 model=res_high_po_0p35 spiceprefix=X mult=1
format="@name @pinlist sky130_fd_pr__@model L=@L m=@mult"}
C {devices/lab_pin.sym} 1320 1770 0 0 {name=l363 lab=VIN}
C {devices/lab_pin.sym} 1320 1830 0 0 {name=l364 lab=RAMP}
C {devices/lab_pin.sym} 1300 1800 0 0 {name=l365 lab=VGND}
C {sky130_fd_pr/cap_mim_m3_1.sym} 1480 1800 0 0 {name=CR W=31.62 L=31.62 MF=1 model=cap_mim_m3_1 spiceprefix=X}
C {devices/lab_pin.sym} 1480 1770 0 0 {name=l366 lab=RAMP}
C {devices/lab_pin.sym} 1480 1830 0 0 {name=l367 lab=VGND}
C {sky130_fd_pr/nfet_g5v0d10v5.sym} 1640 1800 0 0 {name=MRR
model=nfet_g5v0d10v5
spiceprefix=X
W=20
L=0.5
nf=2
mult=1
ad="'int((@nf + 1)/2) * @W / @nf * 0.29'"
pd="'2*int((@nf + 1)/2) * (@W / @nf + 0.29)'"
as="'int((@nf + 2)/2) * @W / @nf * 0.29'"
ps="'2*int((@nf + 2)/2) * (@W / @nf + 0.29)'"
nrd="'0.29 / @W '"
nrs="'0.29 / @W '"
sa=0
sb=0
sd=0}
C {devices/lab_pin.sym} 1660 1770 0 0 {name=l368 lab=RAMP}
C {devices/lab_pin.sym} 1620 1800 0 0 {name=l369 lab=RST}
C {devices/lab_pin.sym} 1660 1830 0 0 {name=l370 lab=VGND}
C {devices/lab_pin.sym} 1660 1800 0 0 {name=l371 lab=VGND}
