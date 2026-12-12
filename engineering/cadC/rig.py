"""Extract mass property lookup tables from actual neutral-steer SW evaluations.
Use one value per 0.5 degree. An axial translation changes a centroid linearly
and an inertia about the centre of mass quadratically (parallel-axis theorem).
"""
import json, csv, math
from compose import VIEWS, ROOT
def table():
 rows=list(csv.DictReader((VIEWS/'Adjustment.csv').read_text(encoding='utf-8-sig').splitlines()))
 assert len(rows)==126 and all(int(r['interferences'])==0 for r in rows)
 data={}
 for kind in ['CCD_LINE','ANALOG_VIDEO']:
  lookup=data[kind]=[]
  for k in range(-10,11):
   sl=[]
   for h in [8.5,9,10]:
    r,=[e for e in rows if e['mode']==kind and float(e['angle_deg'])==k*.5 and float(e['inlet_mm'])==h]
    assert abs(float(r['camera_deg'])-k*.5)<.001
    row=[float(r[i]) for i in ('kg','cg_m','cgy_m','cgz_m','ix','iy','iz')]
    assert all(map(math.isfinite,row))
    sl.append([float(f'{a:.14g}') for a in row])
   lookup.append(sl)
  mass=json.loads((VIEWS/f'mass_{kind}.json').read_text(encoding='utf-8-sig'))
  for a,b in zip(lookup[10][1],[mass[5],mass[0],-mass[2],mass[1],mass[6],mass[8],mass[7]]):
   assert abs(a-b)<1e-10,(a,b)
 path=ROOT/'plugin'/'studio'/'rig-data.js'
 path.write_text('// From SOLIDWORKS: cadC/rig.py. Neutral steering, SI.\nexport default '+
    json.dumps(data,separators=(',',':')).replace(']],[[',']],\n[[')+'\n',encoding='utf8')
 print('Measured',len(rows),'mount/inlet combinations ->',path.name)
if __name__=='__main__':table()
