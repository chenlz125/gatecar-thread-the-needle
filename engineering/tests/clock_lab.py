"""Synthetic sanity tests for the hardware worksheets. No bench results created."""
from pathlib import Path
import sys, tempfile, csv, json
work=Path(__file__).resolve().parents[1]
sdk=work/'plugin'/'sdk'
sys.path.insert(0,str(sdk))
import check_capture as cc, budget
cfg=json.loads((sdk/'capture-budget.json').read_text('utf-8-sig'))
rows=budget.calculate(cfg)
over=[(p,item) for p,item,*_,state,note in rows if state=='超限']
assert len(rows)==68 and len(over)==5 and ('CCD/reference','12 位 ADC 峰值') in over
assert not any(p=='CCD/board_candidate' for p,item in over)
cc.template(sdk/'templates'/'capture.csv')
with tempfile.TemporaryDirectory(prefix='clock-fixture-',dir=work/'tmp') as tmp:
    home=Path(tmp);data=home/'capture.csv'
    cc.template(data)
    assert cc.check(home)['errors']
    with data.open(encoding='utf-8-sig') as f:lines=list(csv.DictReader(f))
    record=home/'NOT-A-REAL-TRACE.txt'
    record.write_text('synthetic clock checker test fixture',encoding='utf-8')
    for x in lines:
        name=x['clock'];kind=x['config']
        freq=14318180 if name=='XTAL' else 27e6 if kind=='ANALOG_VIDEO' else 1e6 if name=='phiM' else 5e5
        x.update(source='synthetic',board='fake',hardware='none',firmware_sha256='a'*64,evidence='direct',method='fixture',
             temperature_C='21',supply_V='3.3',current_mA='10',instrument='synthetic',probe='none',sample_Hz='1e9',
             period_min_ns=str(1e9/freq),period_max_ns=str(1e9/freq),period_error_ns='.0001',timebase_ppm='10',
             duration_s='600',buffer_high_B='780',capacity_B='900',overflows='0',missing_lines='0',overruns='0',
             peak_control_us='3800',sync_ok='1',trace=record.name,trace_sha256=cc.sha(record))
    def solve(items):
        with data.open('w',encoding='utf-8-sig',newline='') as f:
            tab=csv.DictWriter(f,cc.NAMES);tab.writeheader();tab.writerows(items)
        return cc.check(home,tuple(cc.CLOCKS))
    clean=solve(lines);assert clean['result']=='synthetic_tool_test_only',clean
    assert len(clean['states'])==21
    bad=[dict(trace_sha256='a'*64),dict(trace='../absent.dat'),dict(trace=''),dict(overflows=1),
         dict(capacity_B=700),dict(period_min_ns=245),dict(period_max_ns='nan'),dict(peak_control_us=5100),
         dict(sync_ok=0),dict(overruns=1),dict(missing_lines=1),dict(source='real'),dict(timebase_ppm=50000,period_min_ns=254)]
    for x in bad:
        altered=[dict(lines[0],**x)]+lines[1:]
        assert solve(altered)['errors'],x
    assert solve([dict(z,duration_s=599) for z in lines])['errors']
    assert solve(lines[:-1])['errors']
    assert solve(lines+lines[:1])['errors']
    print('PASS synthetic only: 68 budget rows, 21 clock x stage inputs,',len(bad)+3,'incomplete/invalid conditions rejected')
