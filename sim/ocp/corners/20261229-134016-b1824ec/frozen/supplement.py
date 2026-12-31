#!/usr/bin/env python3
"""Second fleet job of a record whose first job hit the job ceiling:
``supplement.py static|mc <first run workspace>``. ``static`` runs the unfinished
points (slope ramp only) and the planted error; ``mc`` the mismatch cells, 40
dies each."""

import sys,json,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import run_ocp as r
which=sys.argv[1]
main=Path(sys.argv[2])  # first run workspace
rep=json.loads((main/'ocp-out'/'report.json').read_text())
done={u['id'] for u in rep['units'] if u['status']=='pass'}
ocp,hb=r.load_netlists()
files={n:(main/'ocp'/n).read_text() for n in ('half_bridge.spice','ocp.spice','ocp_planted.spice','half_bridge_mm.spice')}
th=lambda d:d.replace("set numdgt=10","set numdgt=10\nset num_threads=1",1)
grid=[(c,t,v) for c in r.PROCESS for t in r.TEMPS for v in r.VINS]
if which=='static':
    decks={}
    for p in grid:
        if 'pt-'+r.point_id(*p) in done: continue
        d=r.point_deck(*p,("half_bridge.spice","ocp.spice"),ocp,hb,dynamic=False)
        # static-only unit: same slope ramp and measurements, plus its stress screen
        d=d.replace("\n.endc","\n"+"\n".join(r.stress_all("st",ocp,hb))+"\n.endc")
        decks['pt-'+r.point_id(*p)]=th(d)
    for p in [("tt",27.0,3.3),("ss",125.0,3.0),("ff",-40.0,5.5)]:
        decks['plant-'+r.point_id(*p)]=th(r.point_deck(*p,("half_bridge.spice","ocp_planted.spice"),ocp,hb,dynamic=False))
else:
    cells=[(c,t,r.MC_VIN) for c in r.MC_CORNERS for t in r.TEMPS]
    decks={'mc-'+r.point_id(*p):th(r.mc_deck(*p,("half_bridge_mm.spice","ocp.spice"),40,1000+n)) for n,p in enumerate(cells)}
w=Path(tempfile.mkdtemp(prefix=f'ocp-supp-{which}-'));print(w,len(decks),flush=True)
r.submit(decks,files,w,which,420 if which=='static' else 600,600)
