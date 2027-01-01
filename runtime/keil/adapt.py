"""Build a disposable source tree. No generated file goes into the user's project."""
from __future__ import annotations

import hashlib
import json
import math
import re
from pathlib import Path

from .project import decode, path_at, read_local

HERE = Path(__file__).resolve().parent
# Mask comments and strings before applying source-level transformations.
LITERALS = re.compile(r'''(?://[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*')''',re.S)
INCLUDE = re.compile(r'^[ \t]*#[ \t]*include\s*([<"])([^"\n>]+)[>"]',re.M)
DRIVERS = re.compile(r'^(?:zf_(?:driver|common|device)_\w+|seekfree_assistant(?:_\w+)?|headfile|'
                     r'(?:seekfree|zf)_(?:adc|gpio|pwm|pit|tim|delay|nvic|uart|encoder|camera|ccd))\.h$',re.I)
STC = re.compile(r'^(?:(?:AI|STC)(?:8051U|32G|8H|8)[\w.-]*|REG(?:X)?(?:51|52|251|X52)|intrins|absacc)\.h$',re.I)
SYSTEM = set('assert ctype errno float inttypes limits locale math memory setjmp signal stdalign stdarg stdbool stddef stdint stdio stdlib string time wchar'.split())
ROLES = ('auto','left','right','steer','fan','left-','right-','off','motor','esc')
PINS = ('A1','A2','A3','A4','B1','B2','B3','B4')
ADC_IDS = ['coilL','coilR','coilQ'] + ['ir'+str(i) for i in range(1,7)]
TIMER = (1,3,12,19,20,21,22,23)


def blank_comments(text):
    def blank(match):
        word=match[0]
        if not word.startswith('/'):
            return word
        return ' '+('\n'*word.count('\n'))
    return LITERALS.sub(blank,text)


def edit(text,pattern,fn,flags=0):
    """Apply matches only to C tokens, not literals, comments or their contents."""
    mask=LITERALS.sub(lambda m:' '*len(m[0]),text)
    class Match:
        def __init__(self,match):
            self.match=match
        def start(self):
            return self.match.start()
        def __getitem__(self,index):
            lo,hi=self.match.span(index)
            return text[lo:hi] if lo>=0 else None
    out=[]
    end=0
    for m in re.finditer(pattern,mask,flags):
        out.extend((text[end:m.start()],fn(Match(m))))
        end=m.end()
    out.append(text[end:])
    return ''.join(out)


def pwm_index(name):
    m=re.fullmatch(r'PWM([AB])_?CH([1-8])(?:[PN])?(?:_P[0-9A-F]+)?',name)
    if m:
        return (int(m[2])-1)%4+4*(m[1]=='B')
    return None


def driver_tokens(tokens):
    result={}
    for key in sorted(tokens):
        if (idx:=pwm_index(key)) is not None:
            result[key]=idx
        elif m:=re.fullmatch(r'ADC(?:[12])?_?CH(\d{1,2})(?:_P[\w]+)?',key):
            if int(m[1])<32:
                result[key]=int(m[1])
        elif m:=re.fullmatch(r'ADC_P([01])([0-7])',key):
            result[key]=(1-int(m[1]))*8+int(m[2])
        elif m:=re.fullmatch(r'ADC_SYSclk_DIV_(\d+)',key):
            result[key]=int(m[1])//2-1
        elif m:=re.fullmatch(r'P([0-7])_([0-7])',key):
            result[key]=16*int(m[1])+int(m[2])
        elif m:=re.fullmatch(r'(?:C?TIM_?)([0-7])(?:_P[0-9A-F]+)?',key):
            result[key]=int(m[1])
        elif m:=re.fullmatch(r'IO_P([0-9A-F])([0-7])',key):
            result[key]=int(m[1],16)*8+int(m[2])
        elif m:=re.fullmatch(r'TIM([0-7])_(?:PIT|ENCOE?DER|ENCODER)(?:_P[0-9A-F]+)?',key):
            result[key]=int(m[1])
        elif m:=re.fullmatch(r'SYSTEM_CLOCK_(\d+)(?:_(\d{1,6}))?M',key):
            result[key]=int(m[1])*1000000+int((m[2] or '').ljust(6,'0'))
        elif m:=re.fullmatch(r'UART[1-8]_(?:TX|RX)(?:D)?_P([0-9A-F])([0-7])',key):
            result[key]=int(m[1],16)*8+int(m[2])
        elif re.fullmatch(r'(?:ips114|tft180|ips200)_(?:init|clear|fill|set_(?:dir|font|color)|draw_(?:point|line)|show_(?:string|char|u?int(?:8|16|32)|float|gray_image|binary_image|rgb565_image))',key):
            result[key]='nk_display_init' if key.endswith('_init') else 'nk_display_write'
        elif m:=re.fullmatch(r'UART_([1-8])',key):
            result[key]=int(m[1])-1
    for n in range(8):
        result.update({
            f'tim{n}_irq_handler':f'nk_timer[{n}]',
            f'int{n}_irq_handler':f'nk_ext[{n}]',
            f'uart{n+1}_irq_handler':f'nk_uart[{n}]',
            f'TIM{n}_CLEAR_FLAG':'((void)0)',
            f'INT{n}_CLEAR_FLAG':'((void)0)',
            f'TIMER{n}_IRQn':TIMER[n],
            f'TIMER{n}_VECTOR':TIMER[n],
            f'TIM{n}_VECTOR':TIMER[n],
        })
    for n in range(2,5):
        result.update({
            f'UART{n}_GET_TX_FLAG':f'(S{n}CON&2)',
            f'UART{n}_GET_RX_FLAG':f'(S{n}CON&1)',
            f'UART{n}_CLEAR_TX_FLAG':f'(S{n}CON&=~2)',
            f'UART{n}_CLEAR_RX_FLAG':f'(S{n}CON&=~1)',
        })
    for idx,dev in enumerate(('icm20602','imu660ra','imu660rb','imu963ra','imu660rc')):
        result[dev+'_init(...)']='0'
        for i,part in enumerate(('gyro','acc','mag')):
            result[f'{dev}_get_{part}()']=f'nk_imu({idx},{i})'
            for k,letter in enumerate('xyz'):
                result[f'{dev}_{part}_{letter}']=f'nk_motion[{idx}][{3*i+k}]'
            result[f'{dev}_{part}_transition(v)']=f'((float)(v)/{("16.4f","4096.0f","3.33333f")[i]})'
    return result


def board_aliases():
    for i in range(16):
        name='P'+format(i,'X')
        yield name,f'nk_ports[{i}].byte'
        for k in range(8):
            yield name+str(k),f'nk_ports[{i}].bits.b{k}'
        for k in (0,1):
            yield f'{name}M{k}',f'nk_regs[{80+i*2+k}]'
        for k,suffix in enumerate(('PU','NCS','SR','DR','IE')):
            yield name+suffix,f'nk_regs[{112+k*16+i}]'


def adapt_c(text,seq):
    text=edit(text,r'\b(?:sfr|sfr16|sbit|__sfr|__sbit)\s+(\w+)\s*=\s*([^;]+);',register)
    text=edit(text,r'(?<![\w.])(?:__)?(?:xdata|idata|pdata|bdata|edata|reentrant|large|small|compact|far|near)\b',
              lambda m:' ')
    text=edit(text,r'\b(?:code|data)\b(?=\s+(?:\*?\s*[_A-Za-z]))',lambda m:' ')
    text=edit(text,r'\b(?:__)?bit\b(?=\s+\w)',lambda m:'unsigned char')
    text=edit(text,r'\b_at_\s+(?:0[xX][\da-fA-F]+|\d+)[uUlL]*',lambda m:'')
    # Match Keil's 16-bit int storage and casts, keeping long int and short int intact.
    # Arithmetic promotions still follow the host C implementation.
    text=edit(text,r'\b(?:(?:short|long)\s+(?:(?:signed|unsigned)\s+)?)?int\b',
              lambda m:'short' if m[0]=='int' else m[0])
    interrupt_count=0
    def interrupt(m):
        nonlocal interrupt_count
        interrupt_count+=1
        hook=f'nk_install_{seq}_{interrupt_count}'
        decl=m[1]
        name=m[2]
        return (f'{decl}; static void __attribute__((constructor)) {hook}(void)'
                f'{{nk_irq({m[3]},{name});}} {decl} {{')
    text=edit(text,r'((?:static\s+)?void\s+(\w+)\s*\(\s*(?:void)?\s*\))\s*(?:__)?interrupt\s*'
              r'\(?\s*(\w+)\s*\)?\s*(?:using\s+\w+\s*)?\{',interrupt)
    text=edit(text,r'\)\s*(?:__)?interrupt\s*\(?\s*\w+\s*\)?\s*(?:using\s+\w+\s*)?;',lambda m:');')
    # Preserve control flow, including nested loops, local variables and blocking delays.
    text=edit(text,r'\bwhile\s*\(\s*(?:1[uUlL]*|true|TRUE)\s*\)',lambda m:'while(nk_cycle())')
    text=edit(text,r'\bfor\s*\(\s*;\s*;\s*\)',lambda m:'for(;nk_cycle();)')
    # Yield on an idle hardware poll, preserving do { ... } while (condition);
    def polling(m):
        if 'nk_cycle(' in m[1] or m[1].strip() in ('0','false','FALSE'):
            return m[0]
        if m[0].endswith(';') and text[:m.start()].rstrip().endswith('}'):
            # An empty while after a closing brace may be the tail of a do loop.
            return f'while(nk_spin(),{m[1]});'
        return f'while({m[1]}) nk_delay(1000);'
    text=edit(text,r'\bwhile\s*\(([^;{}\n]{1,200})\)\s*(?:\{\s*(?:_nop_\s*\(\s*\)\s*;\s*)?\}|;)',polling)
    text=edit(text,r'\bwhile\s*\((?!\s*(?:nk_cycle\(|0\b))(?=[^{};\n]{1,200}\)\s*\{)',
              lambda m:'while(nk_spin(),')
    # Replace the 16-bit address latch with a bounds-checked pointer to its original array.
    if 'DMA_ADC_RXAH' in text:
        text=edit(text,r'\(\s*(?:uint16|unsigned\s+short)\s*\)\s*(\w*[Bb]uffer\w*)\s*;',
                  lambda m:f'(nk_dma_dest({m[1]},sizeof({m[1]})),0);')
    text=edit(text,r'\b(ADC_CONTR|ADC_START|DMA_ADC_CR)\s*(?:\|=|=(?!=))\s*([^;{}]+);',
              lambda m:'do{'+m[0]+('nk_dma_start' if m[1]=='DMA_ADC_CR' else 'nk_analog_start')+'();}while(0);')
    text=edit(text,r'\bS([234]?)BUF\s*=(?!=)\s*[^;{}]+;',
              lambda m:'do{'+m[0]+'nk_uart_tx('+(m[1] or '1')+');}while(0);')
    text=edit(text,r'\b((?:unsigned\s+)?char\s+)putchar\s*\(',lambda m:m[1]+'nk_board_putchar(')
    return text


def register(m):
    name,location=m[1],m[2].strip()
    if re.fullmatch(r'P[0-9A-F][0-7]?',name):
        return ''
    if '^' in location:
        port,bit=(s.strip() for s in location.split('^',1))
        if not re.fullmatch('[0-7]',bit):
            raise ValueError('不支持的 sbit 位置：'+location[:80])
        if re.fullmatch('P[0-9A-F]',port):
            value=port+bit
        else:
            addr={'IE':0xa8,'TCON':0x88,'SCON':0x98,'IE2':0xaf,'AUXR':0x8e,
                  'T4T3M':0xdd,'ADC_CONTR':0xbc}.get(port)
            if addr is None:
                raise ValueError('未映射的位寄存器：'+location[:80])
            value=f'nk_sfr[{addr}].bits.b{bit}'
    elif re.fullmatch(r'(0[xX][0-9a-fA-F]+|[0-9]+)',location):
        addr=int(location,0)
        if addr>255 or 'sfr16' in m[0]:
            raise ValueError('未映射的特殊寄存器：'+name)
        if 'bit' in m[0]:
            port={0x80:0,0x90:1,0xa0:2,0xb0:3,0xc0:4,0xc8:5,0xe8:6,0xf8:7}.get(addr&248)
            value=f'nk_sfr[{addr&248}].bits.b{addr&7}' if port is None else f'P{port}{addr&7}'
        else:
            value=f'nk_sfr[{addr}].byte'
    else:
        raise ValueError('不支持的寄存器声明：'+name)
    return f'\n#ifndef {name}\n#define {name} {value}\n#endif\n'


def pin_hints(text):
    roles={}
    dirs={}
    adc={}
    for name,value in re.findall(r'^[ \t]*#\s*define\s+(\w+)[ \t]+\(*\s*(\w+)', text, re.M):
        name=name.upper()
        if match:=re.fullmatch(r'IO_P([0-9A-F])([0-7])',value):
            if 'DIR' in name:
                side='right' if re.search(r'RIGHT|_R\b|_R_|^R_',name) else 'left'
                dirs[side]=int(match[1],16)*8+int(match[2])
        if match:=re.fullmatch(r'ADC(?:[12])?_?CH(\d+)(?:_P\w+)?',value):
            for key,port in [('LEFT','coilL'),('RIGHT','coilR'),('_L','coilL'),('_R','coilR'),('_Q','coilQ')]:
                if name.endswith(key) and int(match[1])<32:
                    adc[int(match[1])]=port
        idx=pwm_index(value)
        if idx is None:continue
        if re.search(r'SERVO|STEER|DUOJI|RUDDER',name):role='steer'
        elif re.search(r'FAN|BLOWER|SUCTION|VACUUM|NEGATIVE',name):role='fan'
        elif re.search(r'LEFT|_L\d?$|^L_',name):role='left-' if name.endswith('2') else 'left'
        elif re.search(r'RIGHT|_R\d?$|^R_',name):role='right-' if name.endswith('2') else 'right'
        elif 'MOTOR' in name:role='motor'
        else:continue
        roles[idx]=role
    return roles,dirs,adc


def bindings(text, settings, folder):
    if not isinstance(settings,dict):raise ValueError('无效的外设配置')
    for key in ('adc','pwm','dir'):
        if not isinstance(settings.get(key,{}),dict):raise ValueError('无效的外设配置')
    start=settings.get('start','')
    if not isinstance(start,str) or (start and not re.fullmatch(r'!?P[0-9A-F][0-7]',start)):
        raise ValueError('启动引脚示例为 P70 或 !P70')
    roles,dirs,channels=pin_hints(text)
    adc=['']*32
    for i,name in enumerate(ADC_IDS):adc[i]=name
    adc[8:10]=['coilL','coilR']
    adc[10]='ir6'
    for i,name in channels.items():adc[i]=name
    if 'em_adc_dma_buffer' in text:
        adc[0]=adc[1]='coilL'
        adc[4]=adc[5]='coilR'
    for ch,device in settings.get('adc',{}).items():
        if not str(ch).isdigit() or not 0<=int(ch)<32 or device not in ADC_IDS+['']:
            raise ValueError('无效的 ADC 连接')
        adc[int(ch)]=device
    out=[];pins=[];active=[]
    for i,name in enumerate(PINS):
        role=settings.get('pwm',{}).get(name,'auto')
        if role=='auto':role=roles.get(i,'auto')
        if role not in ROLES:raise ValueError('无效的 PWM 连接')
        out.append(ROLES.index(role))
        direction=settings.get('dir',{}).get(name,'auto')
        if direction=='auto':
            pin=dirs.get(role,-1)
        elif direction in ('','off'):pin=-1
        elif isinstance(direction,str) and re.fullmatch(r'!?P[0-9A-F][0-7]',direction):
            pin=8*int(direction[-2],16)+int(direction[-1])
        else:raise ValueError('方向引脚示例为 P64 或 !P64')
        pins.append(pin);active.append(int(not direction.startswith('!')))
    def number(key,default,min_v,max_v):
        v=settings.get(key,default)
        if type(v) not in (int,float) or not math.isfinite(v) or not min_v<=v<=max_v:
            raise ValueError(f'{key} 应在 {min_v} 到 {max_v} 之间')
        return v
    params={'NK_FULL':int(number('full',10000,1,65535)),
            'NK_MAX_SPEED':number('speed',8,0.01,8),
            'NK_DEAD_PCT':number('dead',0,0,70),
            'NK_CENTER':number('center',1500,500,2500),
            'NK_GAIN':number('gain',0.09,-1,1),
            'NK_CLOCK':int(number('clock',30000000,1000000,240000000)),
            'NK_START_PIN':8*int(start[-2],16)+int(start[-1]) if start else -1,
            'NK_START_LEVEL':int(not start.startswith('!')),
            'NK_PRESS_MS':int(number('press',500,0,60000)),
            'NK_HOLD_MS':int(number('hold',150,5,60000))}
    width=settings.get('pal',0)
    if type(width) is not int or width not in (0,80,160,320):raise ValueError('无效的 PAL 缓冲区宽度')
    if width==0:
        auto=re.search(r'^\s*#\s*define\s+PAL_W(?:IDTH)?\s+\(?\s*(80|160|320)\b',text,re.M)
        width=int(auto[1]) if auto else 80
    height=width*3//4
    (folder/'vision.h').write_text(f'#define NK_PAL_W {width}\n#define NK_PAL_H {height}\n',encoding='ascii')
    mask=0
    for pin in re.findall(r'\bPWM[AB]_CCR([1-8])[HL]\b',text):
        mask |= 1<<(int(pin)-1)
    params['NK_RAW_PWM']=mask
    with (folder/'bindings.h').open('w',encoding='ascii') as dest:
        for name,value in params.items():print(f'#define {name} {value}',file=dest)
        print('static const char *const adc_map[]={'+','.join(json.dumps(v) for v in adc)+'};', file=dest)
        for name,values in [('pwm_map',out),('dir_map',pins),('dir_high',active)]:
            print('static const int '+name+'[]={'+','.join(str(n) for n in values)+'};', file=dest)
    return dict(adc=adc,pwm=[ROLES[v] for v in out],dir=pins,start=start,pal=[width,height],
                dirHigh=active,calibration={k[3:]:v for k,v in params.items()})


def prepare(target, folder, settings):
    """Project-local application headers are resolved recursively for each translation unit."""
    folder=Path(folder)
    folder.mkdir(parents=True,exist_ok=True)
    sources=[];contents={};seen={};hardware=set();used=set()
    digest=hashlib.sha256(target.digest.encode('ascii'))
    total=0
    def process(path,dirs,depth=0):
        nonlocal total
        key=(path,tuple(dirs))
        if key in seen:return seen[key]
        if depth>60 or len(seen)>=1000:raise ValueError('头文件包含层级或文件数过多')
        if path.suffix.lower() not in ('.c','.cpp','.cc','.h','.hpp','.inc','.inl'):
            raise ValueError('不支持的源文件类型：'+path.name[:100])
        raw=read_local(path)
        total+=len(raw)
        if total>32<<20:raise ValueError('参与编译的本地源码超过 32 MiB')
        digest.update(hashlib.sha256(raw).digest())
        seq=len(seen)
        modname=f'part{seq:04}'+path.suffix.lower()
        seen[key]=modname
        text=decode(raw,path.name)
        code=blank_comments(text)
        def include(m):
            requested=m[2].strip().replace('\\','/')
            name=requested.split('/')[-1].lower()
            if name.endswith('.h') and name[:-2] in SYSTEM and '/' not in requested:
                return '#include <'+name+'>'
            if STC.fullmatch(name):
                hardware.add(name)
                return '#include "stc.h"'
            if DRIVERS.fullmatch(name) and name not in ('headfile.h','zf_common_headfile.h'):
                hardware.add(name)
                return '#include "seekfree.h"'
            for parent in [path.parent,*dirs]:
                candidate=path_at(parent,requested)
                if candidate.is_file():
                    if target.legacy and (candidate.parent.name.lower() in ('seekfree_libraries','seekfree_peripheral','seekfree_components')
                       and name.startswith(('zf_','seekfree_')) or candidate.parent.name.lower()=='libraries' and name in ('board.h','common.h')):
                        hardware.add(name)
                        return '#include "seekfree.h"'
                    return '#include "'+process(candidate,dirs,depth+1)+'"'
            if name in ('headfile.h','zf_common_headfile.h'):
                hardware.add(name)
                return '#include "seekfree.h"'
            # The normal preprocessor controls inactive #if branches.
            if '/' not in requested and re.fullmatch(r'[\w.]+',requested):
                return m[0]
            return '#error missing include: '+requested[:100]
        modified=INCLUDE.sub(include,code)
        used.update(re.findall(r'\b[A-Za-z_]\w*\b',modified))
        body=adapt_c(modified,seq)
        if path in (unit.path for unit in target.units):
            head='#include "nk_target.h"\n'
            if re.search(r'\b(?:void|int|signed)\s+main\s*\(',modified):
                head+='#define main nk_user_main\n'
                body+='\n#undef main\nvoid nk_entry(void){ (void)nk_user_main(); }\n'
        else:head=''
        label=path.name.replace('"','_')
        # Keep comments for source inspection without changing active line numbers.
        if path.suffix.lower() in ('.h','.hpp'):
            comments=''.join(m[0]+'\n' for m in LITERALS.finditer(text) if m[0].startswith('/*'))
            head+=comments
        (folder/modname).write_text(head+f'#line 1 "{label}"\n'+body+'\n',encoding='utf8')
        contents[path]=code
        return modname
    for unit in target.units:
        name=process(unit.path,unit.dirs)
        sources.append((name,unit.defines))
        used.update(re.findall(r'\b[A-Za-z_]\w*\b',' '.join(unit.defines.values())))
    text='\n'.join(contents.values())
    if not isinstance(settings,dict):raise ValueError('无效的外设配置')
    links=bindings(text,{'clock':target.info.get('clock',30000000),**settings},folder)
    aliases=dict(board_aliases())
    aliases.update(driver_tokens(used))
    for name in re.findall(r'\bvoid\s+((?:tim|int|uart)[0-9]_irq_handler)\s*\(',text):
        aliases.pop(name,None)
    if target.legacy:
        aliases['NK_LEGACY_ZF']=1
        for fn in ('gpio_set_level','gpio_get_level'):
            if re.search(r'\b(?:void|uint8|unsigned\s+char)\s+'+fn+r'\s*\(',text):
                aliases['NK_APP_'+fn.upper()]=1
    aliases['__'+target.compiler+'__']='960' if target.compiler=='C51' else '560'
    aliases['NK_'+target.cpu.upper()]=1
    with (folder/'nk_target.h').open('w',encoding='utf8') as h:
        print('#pragma once\n#include "port.h"',file=h)
        for key,value in aliases.items():
            print(f'#ifndef {key.split("(")[0]}\n#define {key} {value}\n#endif',file=h)
    warnings=[]
    if target.hooks:warnings.append('已跳过 Keil 自定义构建命令')
    if target.binary:
        warnings.append('仿真使用本机启动与驱动接口，不链接 '+ '、'.join(p.name for p in target.binary[:5]))
    if 'DMA_ADC_CR' in used:warnings.append('ADC DMA 按已交付的采样块模拟，不复现总线时序')
    if not any(k.startswith(('pwm_init','pwm_set_duty','pwm_duty','PWMA_CCR','PWMB_CCR')) for k in used):
        warnings.append('未识别到驱动 PWM。采集或显示例程可运行，未发出电机指令时小车会停在原地。')
    if any(v.startswith(('ips','tft','seekfree_assistant_','uart_','printf','wireless_uart','ble6a20','SBUF')) for v in used):
        warnings.append('调试文本可在「串口输出」查看。屏幕不渲染，不连接真实串口或上位机，串口无外部输入。')
    if any(v.startswith('iap_') for v in used):
        warnings.append('IAP 仅在本轮试跑的内存中保留，重新发车后恢复空白')
    if any(v.startswith('imu660rc_') for v in used):
        warnings.append('姿态由可用的加速度和角速度估算，未读取场地真值')
    return dict(sources=sources,headers=len(seen)-len(target.units),hardware=sorted(hardware),
                scanPal=bool(re.search(r'^\s*#\s*define\s+PAL_(?:W|H|WIDTH|HEIGHT)\b', text, re.M))
                    or any({'PAL_W','PAL_H','PAL_WIDTH','PAL_HEIGHT'} & defs.keys() for _,defs in sources),
                sourceNames={name:path.name for (path,_),name in seen.items()},
                drivers=len(target.drivers),bindings=links,hash=digest.hexdigest(),warnings=warnings)
