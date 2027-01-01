"""Source import must never write to a real µVision project or run its build hooks."""
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'runtime'))
from keil.project import inspect_project, Target, detect
from keil.adapt import prepare, adapt_c, pin_hints, bindings, driver_tokens


@pytest.mark.parametrize("device,tool,expected", [
    ("AI32G144K246 Series", "MCS-251", "STC32G144K246"),
    ("STC32G12K128", "C251", "STC32G12K128"),
    ("STC32G8K64 Series", "MCS-251", "STC32G8K64"),
    ("STC8H8K64U", "MCS-51", "STC8H8K64U"),
    ("Ai8051U-8B", "C51", "Ai8051U"),
    ("STC8051U-32Bit Series", "MCS-251", "Ai8051U"),
])
def test_tools_and_aliases(device, tool, expected):
    assert detect(device, tool)[0] == expected


@pytest.mark.parametrize("device,tool", [
    ("STM32F407", "ARM-ADS"), ("Ai8051U", ""), ("Ai8051U-8B", "C251"),
    ("STC32G8K64", "C51"), ("STC8H8K64U", "MCS-251"), ("STC8H8K64U", "ARM-ADS")])
def test_no_silent_misidentification(device, tool):
    with pytest.raises(ValueError):
        detect(device, tool)


def test_keil_import(tmp_path):
    folder = tmp_path/'样例 库'
    folder.mkdir()
    (folder/'头文件').mkdir()
    (folder/'头文件/driver.h').write_bytes('/* 模拟 */\nvoid drive(void);'.encode('gb18030'))
    (folder/'motor.c').write_bytes(b'#include "driver.h"\nvoid drive(void) { }\n')
    (folder/'main.c').write_bytes(b'void main(void){while (1) {}}\n')
    target = r"""<Target><TargetName>测试</TargetName><ToolsetName>MCS-251</ToolsetName>
    <TargetOption><TargetCommonOption><Device>AI32G12K128 Series</Device>
    <BeforeMake><RunUserProg1>1</RunUserProg1><UserProg1Name>never.cmd</UserProg1Name></BeforeMake>
    </TargetCommonOption><Target251><C251><VariousControls><Define>CAR, COUNT=8</Define>
    <IncludePath>.\头文件</IncludePath></VariousControls></C251></Target251></TargetOption>
    <Groups><Group><GroupName>Control</GroupName><Files><File><FilePath>.\main.c</FilePath></File>
    <File><FilePath>.\motor.c</FilePath></File>
    <File><FilePath>.\missing.c</FilePath><FileOption><CommonProperty><IncludeInBuild>0</IncludeInBuild></CommonProperty></FileOption></File>
    </Files></Group></Groups></Target>"""
    project = folder/'工程.uvprojx'
    project.write_bytes(('<Project><Targets>'+target+target.replace('测试','调试')+'</Targets></Project>').encode('gb18030'))
    snapshot = {p:p.read_bytes() for p in folder.rglob('*') if p.is_file()}
    meta = inspect_project(project)
    assert [row['name'] for row in meta['targets']] == ['测试','调试']
    target = Target(project, 1)
    assert target.cpu == "STC32G12K128"
    assert len(target.units) == 2
    assert target.units[0].defines == {'CAR':'1','COUNT':'8'}
    tmp = tmp_path/'output'
    info = prepare(target, tmp, {})
    assert len(info['sources']) == 2
    assert any('模拟' in p.read_text('utf-8') for p in tmp.rglob('*.h'))
    assert {p:p.read_bytes() for p in folder.rglob('*') if p.is_file()} == snapshot
    assert not (tmp_path/'never.cmd').exists()


def test_no_dtd(tmp_path):
    project = tmp_path/'bad.uvproj'
    project.write_bytes(b'<!DOCTYPE r [<!ENTITY problem "no">]><Project>&problem;</Project>')
    with pytest.raises(ValueError):
        inspect_project(project)


def test_supplied_projects():
    sample = ROOT/'sdk/keil-demo/NeedleCar.uvproj'
    names = inspect_project(sample)['targets']
    assert len(names) == 6
    assert len({v['cpu'] for v in names}) == 5
    assert all(len(Target(sample, i).units) == 2 for i in range(len(names)))


def test_cpu_clock_and_modified_project(tmp_path):
    file=tmp_path/'test.uvprojx'
    (tmp_path/'m.c').write_text('void main(void){}')
    file.write_text('<Project><Targets><Target><TargetOption><TargetCommonOption>'
                    '<Device>STC8H8K64U</Device><Cpu>IRAM(0-255) CLOCK(22118400)</Cpu>'
                    '</TargetCommonOption></TargetOption><Groups><Group><Files><File>'
                    '<FilePath>m.c</FilePath></File></Files></Group></Groups></Target></Targets></Project>')
    picked=inspect_project(file)
    assert picked['targets'][0]['clock']==22118400
    prepare(Target(file,0),tmp_path/'out',{})
    assert 'NK_CLOCK 22118400' in (tmp_path/'out/bindings.h').read_text()
    file.write_text(file.read_text().replace('22118400','24000000'))
    with pytest.raises(ValueError,match='配置已变化'):
        Target(file,0,picked['digest'])


def test_polling_data_spaces_and_bit_bindings():
    src='''const char *msg="xdata while(1)"; unsigned char xdata v;
    sbit RUN = P3^2;
    do { v++; } while(0);
    while (!RUN) { _nop_(); }
    void irq(void) interrupt 1 using 1 { v++; }
    '''
    code=adapt_c(src,0)
    assert '"xdata while(1)"' in code
    assert '#define RUN P32' in code and 'nk_irq(1,irq)' in code
    assert 'while(0);' in code and 'nk_delay(' in code
    assert driver_tokens({'SYSTEM_CLOCK_22_1184M'})['SYSTEM_CLOCK_22_1184M']==22118400


def test_manual_pin_override_and_validation(tmp_path):
    src='#define MOTOR_L (PWMA_CH1P_P60)\n#define MOTOR_DIR_L IO_P64\n#define COIL_RIGHT ADC_CH6_P16'
    assert pin_hints(src)==({0:'left'},{'left':52},{6:'coilR'})
    result=bindings(src,dict(dir={'A1':'!P12'},pwm={'B4':'esc'},adc={'6':'ir1'},start='!P70'),tmp_path)
    assert result['adc'][6]=='ir1' and result['dir'][0]==10 and result['pwm'][7]=='esc'
    assert result['start']=='!P70'
    for opts in [dict(pwm={'A1':'foo'}),dict(adc={'33':'coilL'}),dict(dir={'A3':'P18'}),
                 dict(speed=float('nan')),dict(dead=-1),dict(dead=70.1),dict(full=0),dict(start='P10;()'),dict(start=3)]:
        with pytest.raises(ValueError):
            bindings(src,opts,tmp_path)


def test_preserve_local_headfile(tmp_path):
    (tmp_path/'headfile.h').write_text('#include "STC8H.h"\n#define LOCAL_MOTOR 67\n')
    (tmp_path/'main.c').write_text('#include "headfile.h"\nvoid main(void){}')
    file=tmp_path/'car.uvproj'
    file.write_text('<Project><Targets><Target><TargetName>STC8H8K64U</TargetName>'
                    '<Groups><Group><Files><File><FilePath>main.c</FilePath></File></Files>'
                    '</Group></Groups></Target></Targets></Project>')
    out=tmp_path/'out'
    info=prepare(Target(file,0),out,{})
    assert info['headers']==1 and 'stc8h.h' in info['hardware']
    assert any('LOCAL_MOTOR' in p.read_text() for p in out.glob('part*.h'))


def test_pal_buffer_and_channel_inference(tmp_path):
    info=bindings('#define PAL_W 160\n#define PAL_H 120\n',{},tmp_path)
    assert info['pal']==[160,120] and 'ir6' in info['adc']
    info=bindings('',{'pal':320},tmp_path)
    assert info['pal']==[320,240]
    assert 'NK_PAL_W 320' in (tmp_path/'vision.h').read_text()
    with pytest.raises(ValueError,match='PAL'):
        bindings('',{'pal':99},tmp_path)


def test_register_aliases_and_raw_pwm_mask(tmp_path):
    code=adapt_c('sbit Ready = ADC_CONTR^5; ADC_START=1; while(!Ready);',1)
    assert 'nk_analog_start' in code and 'nk_sfr[188].bits.b5' in code
    src='#define OUT PWMB_CCR7H\nOUT = 42;\n'
    assert bindings(src,{},tmp_path)['calibration']['RAW_PWM']==64


def test_peripheral_token_safety():
    text='''#define WRITE(x) do { PWMA_CCR1L=(x); } while(0)
    static const char *tag="data code interrupt 1 {";
    void start(void){while(ADC_FLAG==0); WRITE(ADC_RESL);}'''
    code=adapt_c(text,0)
    assert 'while(0)' in code and '"data code interrupt 1 {"' in code
    assert 'while(ADC_FLAG==0) nk_delay(1000);' in code
    assert "SBUF='K'" in adapt_c("SBUF='K';",0)


def test_integer_storage_and_loop_scheduling():
    code=adapt_c('''unsigned int duty; signed int err; int x;
    unsigned long int big; short int small_value;
    char *tag="unsigned int";
    void main(void) { while (P32) { check(); } do { x--; } while(x); }
    ''',0)
    assert 'unsigned short duty' in code and 'signed short err' in code and 'short x' in code
    assert 'unsigned long int big' in code and 'short int small_value' in code
    assert '"unsigned int"' in code
    assert 'nk_spin()' in code and 'nk_delay' not in code


def test_model_names_are_not_prefixes():
    for bad in ('STC32G12K1280','STC8H8K64UZ9','STC32G8K64K999'):
        with pytest.raises(ValueError):
            detect(bad,'')
    assert detect('STC32G12K128 Series','MCS-251')==('STC32G12K128','C251')


def test_seekfree_umbrella_preserves_user_includes(tmp_path):
    (tmp_path/'zf_common_headfile.h').write_text('#include "zf_driver_adc.h"\n#include "my_board.h"')
    (tmp_path/'my_board.h').write_text('#define USER_CALIBRATION 42')
    (tmp_path/'main.c').write_text('#include "zf_common_headfile.h"\nvoid main(void){}')
    file=tmp_path/'car.uvproj'
    file.write_text('<Project><Targets><Target><TargetName>STC32G12K128</TargetName>'
                    '<Groups><Group><Files><File><FilePath>main.c</FilePath></File></Files>'
                    '</Group></Groups></Target></Targets></Project>')
    out=tmp_path/'out'
    info=prepare(Target(file,0),out,{})
    assert info['headers']==2 and 'zf_driver_adc.h' in info['hardware']
    assert any('USER_CALIBRATION' in p.read_text() for p in out.glob('part*.h'))
