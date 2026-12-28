v {xschem version=3.4.7 file_version=1.2}
G {}
K {type=subcircuit
format="@name @pinlist @symname"
template="name=x1"
}
V {}
S {}
E {}
N 320 100 320 170 {}
N 360 200 360 170 {}
N 320 200 360 200 {}
N 320 170 360 170 {}
N 320 230 320 370 {}
N 100 200 280 200 {}
N 100 400 280 400 {}
N 320 400 360 400 {}
N 360 400 360 430 {}
N 320 430 360 430 {}
N 320 430 320 500 {}
N 320 300 400 300 {}
T {HS: sky130_fd_pr__pfet_g5v0d10v5
10 um finger x 10 fingers x 300 = 30 mm at L = 0.5 um
source and bulk on VIN, drain on SW, gate on HG} 440 120 0 0 0.28 0.28 {}
T {LS: sky130_fd_pr__nfet_g5v0d10v5
10 um finger x 10 fingers x 100 = 10 mm at L = 0.5 um
source and bulk on VGND (power ground), drain on SW, gate on LG} 440 360 0 0 0.28 0.28 {}
T {Per-instance format: L, W, nf and m only. nrd/nrs and
ad/as/pd/ps are omitted so the pinned combined library
defaults apply (DR-0001 appendix, screening geometry).} 440 500 0 0 0.28 0.28 {}
C {devices/iopin.sym} 320 100 0 0 {name=vin lab=VIN}
C {devices/iopin.sym} 400 300 0 0 {name=sw lab=SW}
C {devices/ipin.sym} 100 200 0 0 {name=gh lab=HG}
C {devices/ipin.sym} 100 400 0 0 {name=gl lab=LG}
C {devices/iopin.sym} 320 500 0 0 {name=vgnd lab=VGND}
C {sky130_fd_pr/pfet_g5v0d10v5.sym} 300 200 0 0 {name=XHS model=pfet_g5v0d10v5 spiceprefix=X
W=100 L=0.5 nf=10 mult=300
format="@name @pinlist sky130_fd_pr__@model L=@L W=@W nf=@nf m=@mult"}
C {sky130_fd_pr/nfet_g5v0d10v5.sym} 300 400 0 0 {name=XLS model=nfet_g5v0d10v5 spiceprefix=X
W=100 L=0.5 nf=10 mult=100
format="@name @pinlist sky130_fd_pr__@model L=@L W=@W nf=@nf m=@mult"}
