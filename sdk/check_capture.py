"""V-08. Offline cross-check of measurements, not a verifier of physical provenance."""
from pathlib import Path
import argparse,csv,hashlib,json,math,sys

CLOCKS={
    'CCD_LINE':{'phiM':(4e5,4e6),'ADC':(2e5,2e6)},
    'ANALOG_VIDEO':{'XTAL':(14318180*.99995,14318180*1.00005),'ADC':(0,3e7),'SCLK':(0,3e7)},
    'TSL1401CL':{'CLK':(5000,8e6),'ADC':(5000,8e6)}
}
STAGES=('startup','steady','recovery')
NAMES='source board hardware firmware_sha256 config stage clock evidence method temperature_C supply_V current_mA instrument probe sample_Hz period_min_ns period_max_ns period_error_ns timebase_ppm duration_s buffer_high_B capacity_B overflows missing_lines overruns peak_control_us sync_ok trace trace_sha256'.split()

def template(path):
    with path.open('w',encoding='utf-8-sig',newline='') as fs:
        t=csv.DictWriter(fs,NAMES);t.writeheader()
        for k,ports in CLOCKS.items():
            for stage in STAGES:
                for clock in ports:
                    t.writerow(dict(source='real',config=k,stage=stage,clock=clock))

def sha(file):
    h=hashlib.sha256()
    with file.open('rb') as src:
        for part in iter(lambda:src.read(1048576),b''):h.update(part)
    return h.hexdigest()

def check(folder,profiles=('CCD_LINE','ANALOG_VIDEO')):
    folder=Path(folder).resolve(strict=True)
    summary={'states':[],'errors':[],'notes':[],'inputs':{},'review':'measurements not authenticated'}
    problems=summary['errors']
    needed={(k,st,p) for k in profiles for st in STAGES for p in CLOCKS[k]}
    found=set();seen=set(); boards={}; sources=set();hashes={}
    with (folder/'capture.csv').open(encoding='utf-8-sig',newline='') as f:
        tab=csv.DictReader(f)
        if not tab.fieldnames or set(tab.fieldnames)!=set(NAMES) or len(set(tab.fieldnames))!=len(NAMES):
            raise ValueError('capture.csv column names differ from template')
        for ix,r in enumerate(tab,2):
            if not any(r.values()):continue
            label='line %s '%ix
            try:
                if None in r or any(s is None for s in r.values()):raise ValueError('number of columns')
                row={k:v.strip() for k,v in r.items()}
                profile,stage,name=key=(row['config'],row['stage'],row['clock'])
                if profile not in CLOCKS or stage not in STAGES or name not in CLOCKS[profile]:raise ValueError('unknown config, stage or clock')
                if profile not in profiles:continue
                if key in seen:raise ValueError('duplicate measurement')
                seen.add(key)
                absent=[k for k in NAMES if not row[k]]
                if absent:raise ValueError('missing '+','.join(absent))
                if row['source'] not in ('real','synthetic'):raise ValueError('source')
                sources.add(row['source'])
                ident=(row['board'],row['hardware'],row['firmware_sha256'])
                if len(ident[2])!=64 or any(x not in '0123456789abcdefABCDEF' for x in ident[2]):raise ValueError('firmware_sha256')
                if boards.setdefault(profile,ident)!=ident:raise ValueError('changed board, hardware or firmware')
                path=(folder/row['trace']).resolve()
                if Path(row['trace']).is_absolute() or folder not in path.parents or not path.is_file() or not path.stat().st_size:
                    raise ValueError('missing or external trace')
                if path not in hashes:hashes[path]=sha(path)
                if row['trace_sha256'].lower()!=hashes[path]:raise ValueError('trace_sha256')
                if row['evidence'] not in ('direct','derived'):raise ValueError('evidence direct or derived')
                if row['evidence']=='derived':
                    summary['notes'].append(label+'derived path and conversion ratio require engineering review')
                def num(k,lo=0,hi=1e15,positive=False,integer=False):
                    a=float(row[k])
                    if not math.isfinite(a) or not lo<=a<=hi or positive and a==0 or integer and not a.is_integer():
                        raise ValueError(k)
                    return a
                num('temperature_C',-80,180)
                volts=num('supply_V',0,60,positive=True)
                num('current_mA',0,100000,positive=True)
                fs=num('sample_Hz',positive=True)
                dt=num('period_error_ns')
                eps=num('timebase_ppm',0,1e5)/1e6
                fast=num('period_min_ns',positive=True)
                slow=num('period_max_ns',fast)
                low_t=(fast-dt)*(1-eps)
                if low_t<=0:raise ValueError('invalid period uncertainty')
                ceiling=1e9/low_t;floor=1e9/((slow+dt)*(1+eps))
                lower,upper=CLOCKS[profile][name]
                issues=[]
                if ceiling>min(upper,30e6)+1e-6 or floor+1e-6<lower:issues.append('clock interval outside limit')
                if row['evidence']=='direct' and fs<ceiling*2:issues.append('sample rate below 2x clock, insufficient edge evidence')
                duration=num('duration_s',positive=True)
                if stage=='steady' and duration<600:issues.append('less than 600 seconds')
                cap=num('capacity_B',positive=True,integer=True)
                if num('buffer_high_B',integer=True)>cap:issues.append('buffer high water')
                for k in ('overflows','missing_lines','overruns'):
                    if num(k,integer=True)!=0:issues.append(k)
                if num('peak_control_us',positive=True)>5000:issues.append('control period exceeded')
                if row['sync_ok']!='1':issues.append('synchronization or field order')
                summary['states'].append(dict(line=ix,config=profile,stage=stage,clock=name,lower_Hz=floor,
                    upper_Hz=ceiling,slack_Hz=min(upper,30e6)-ceiling,issues=issues,trace_sha256=hashes[path]))
                found.add(key)
                problems.extend(label+x for x in issues)
            except (ValueError,OSError) as e:
                problems.append(label+str(e))
    summary['inputs']={k:v for k,v in boards.items()}
    if len(sources)>1:problems.append('cannot mix synthetic and real rows')
    for missing in sorted(needed-found):problems.append('unverified '+' / '.join(missing))
    summary['source']=next(iter(sources)) if len(sources)==1 else 'unknown'
    summary['result']='incomplete_or_outside_limits' if problems else ('synthetic_tool_test_only' if 'synthetic' in sources else 'numerical_screen_only_manual_review_required')
    return summary

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path,help='contains capture.csv and relative trace files')
    p.add_argument('--optional-tsl',action='store_true',help='also check the experimental 128-pixel module')
    p.add_argument('--template',action='store_true',help='create blank capture.csv in a new directory')
    a=p.parse_args()
    if a.template:
        a.folder.mkdir(parents=True,exist_ok=False);template(a.folder/'capture.csv')
        sys.exit(0)
    try:
        result=check(a.folder,tuple(CLOCKS) if a.optional_tsl else ('CCD_LINE','ANALOG_VIDEO'))
        print(json.dumps(result,ensure_ascii=False,indent=2))
        sys.exit(2 if result['errors'] else 0)
    except (OSError,ValueError) as exc:
        print(str(exc),file=sys.stderr);sys.exit(2)
