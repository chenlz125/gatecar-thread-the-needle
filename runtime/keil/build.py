"""Offline build helper. The bridge launches this process with the bundled Python in isolated mode."""
from __future__ import annotations
from pathlib import Path
import json
import os
import subprocess
import sys
import hashlib
import re
import shutil
import time

RUNTIME = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RUNTIME))
from compile_controller import compiler, digest
from keil.project import Target, inspect_project
from keil.adapt import HERE, prepare


def _issues(folder, names, message):
    """Expose only a short excerpt from a staged project file named by the diagnostic."""
    result=[]
    for match in re.finditer(r'^(.*?):(\d+):(\d+): (?:fatal )?error: (.*)$',message,re.M):
        label=Path(match[1]).name
        matches=[name for name,original in names.items() if original==label]
        if len(matches)!=1:continue
        body=(folder/matches[0]).read_text('utf8').partition('#line 1 "')[2].partition('\n')[2].splitlines()
        line=int(match[2])
        if not 1<=line<=len(body):continue
        start=max(1,line-3)
        snippet='\n'.join(s[:240] for s in body[start-1:line+3])
        result.append(dict(file=label[:90],line=line,column=int(match[3]),start=start,
                           message=match[4][:240],text=snippet))
        if len(result)>=6:break
    if result:
        (folder.parent/'issues.json').write_text(json.dumps(result,ensure_ascii=False),'utf8')


def _resolve_pal(folder, names, report, options, invoke):
    """Ask Clang to resolve the active branch of each translation unit.

    Zero the generated fallback macros only after the original source, so that
    the default aliases in seekfree.h do not override a project-specific size.
    """
    if not report.pop('scanPal'):return
    probes=['#undef NK_PAL_W','#undef NK_PAL_H','#define NK_PAL_W 0','#define NK_PAL_H 0']
    for macro,values in (('PAL_W',(80,160,320)),('PAL_WIDTH',(80,160,320)),
                         ('PAL_H',(60,120,240)),('PAL_HEIGHT',(60,120,240))):
        probes.append('#if defined('+macro+') && ('+macro+') != 0')
        for i,v in enumerate(values):
            probes+=['#'+('el' if i else '')+'if ('+macro+') == '+str(v),'_NK_DIM '+str(80<<i)]
        probes+=['#else','_NK_DIM 0','#endif','#endif']
    sizes=set()
    for name in names:
        language='c++' if name.endswith(('.cpp','.cc')) else 'c'
        content=('#include "'+name+'"\n'+'\n'.join(probes)+'\n').encode()
        raw=invoke(['-E','-P','-x',language,'-'],content)
        sizes.update(map(int,re.findall(rb'^_NK_DIM (\d+)\s*$',raw,re.M)))
    if 0 in sizes or len(sizes)>1:
        raise ValueError('PAL 宏不一致或尺寸不支持。请核对当前 Target 的宽高、文件宏和条件分支。')
    width=next(iter(sizes),options.get('pal') or 80)
    if options.get('pal') and options['pal']!=width:
        raise ValueError(f'PAL 缓冲区与当前工程声明的 {width} × {width*3//4} 不符，请选择「按工程」。')
    report['bindings']['pal']=[width,width*3//4]
    (folder/'vision.h').write_text(f'#define NK_PAL_W {width}\n#define NK_PAL_H {width*3//4}\n',encoding='ascii')


def parameter_list(text):
    if not isinstance(text,str) or len(text)>1100:raise ValueError('参数列表过长')
    fields=[]
    for line in text.splitlines():
        if not line.strip():continue
        if len(fields)>=8:raise ValueError('最多指定 8 个仿真可调参数')
        parts=[k.strip() for k in re.split('[,，]',line)]
        if len(parts)!=4:raise ValueError('每行按 main.c:变量,最小值,最大值,步长 填写')
        if not re.fullmatch(r'[^:/\\<>|"?*\x00-\x1f]{1,128}:[A-Za-z_][A-Za-z_0-9]{0,30}',parts[0]):
            raise ValueError('需要完整文件名及一个数值变量名')
        try:lo,hi,step=map(float,parts[1:])
        except ValueError as e:raise ValueError('请填写有效的最小值、最大值和步长') from e
        if not (-1000000<=lo<hi<=1000000 and 1e-6<=step<=hi-lo and (hi-lo)/step<=1e7):
            raise ValueError('仿真参数范围或步长无效')
        file,key=parts[0].split(':')
        if key.startswith('_nt_') or any(r['name']==key for r in fields):
            raise ValueError('参数名称重复或保留')
        fields.append(dict(file=file,name=key,lo=lo,hi=hi,step=step))
    return fields

def watch_points(folder,sources,names,options,parameters):
    """Only add accessors and explicitly requested setters to temporary units."""
    text=options.get('watch','')
    if not isinstance(text,str) or len(text)>650:raise ValueError('观察变量列表过长')
    requests=[v.strip() for v in re.split('[,，\n]',text) if v.strip()]
    if len(requests)>12:raise ValueError('最多观察 12 个变量')
    for p in parameters:
        path=p['file']+':'+p['name']
        if path not in requests:requests.append(path)
    bindings={}
    labels=[]
    for request in requests:
        match=re.fullmatch(r'([^:/\\<>|"?*\x00-\x1f]{1,128}):([A-Za-z_][A-Za-z_0-9]{0,30})',request)
        if not match:raise ValueError('请用 main.c:变量名，多个变量用逗号分隔')
        file,var=match.groups()
        if var in labels or var.startswith('_nt_') or var in ('targetX','targetY','targetW','targetH'):
            raise ValueError('重复或保留的观察变量名 '+var)
        found=[name for name,_ in sources if names[name].casefold()==file.casefold()]
        if len(found)!=1:raise ValueError('观察变量的源文件须唯一且参与编译 '+file)
        labels.append(var)
        bindings.setdefault(found[0],[]).append(var)
    calls=[]
    for i,(name,variables) in enumerate(bindings.items()):
        label='nk_read_watch_'+str(i)
        lines=['','#ifdef __cplusplus','extern "C"','#endif','void '+label+'(void){']
        for var in variables:
            lines+=['#ifdef '+var,'#error watch points need variables, not macros','#endif',
                    ' (void)sizeof(&'+var+');',
                    ' (void)sizeof(char[(__builtin_classify_type('+var+')==1 || __builtin_classify_type('+var+')==8) ? 1 : -1]);',
                    ' nk_debug("'+var+'",(double)('+var+'));']
        lines+=['}','']
        for slot,spec in enumerate(parameters):
            var=spec['name']
            if var not in variables:continue
            lines+=['#ifdef __cplusplus','extern "C"','#endif',
                    'int nk_live_'+str(slot)+'(double _nt_arg){',
                    ' if(!(_nt_arg >= '+repr(spec['lo'])+' && _nt_arg <= '+repr(spec['hi'])+'))return 0;',
                    ' if(__builtin_classify_type('+var+')==1){',
                    '   long _nt_int=(long)_nt_arg;',
                    '   if((double)_nt_int!=_nt_arg || (double)((__typeof__('+var+'))_nt_int)!=_nt_arg)return 0;',
                    '   '+var+'=(__typeof__('+var+'))_nt_int;',
                    ' } else '+var+'=(__typeof__('+var+'))_nt_arg;',
                    ' return 1;', '}', '']
        with (folder/name).open('a',encoding='utf8') as f:f.write('\n'.join(lines))
        calls.append(label)
    with (folder/'watch_hooks.h').open('w',encoding='ascii') as f:
        for label in calls:f.write('void '+label+'(void);\n')
        f.write('static void nk_read_watches(void){'+''.join(label+'();' for label in calls)+'}\n')
        for slot in range(len(parameters)):f.write('int nk_live_'+str(slot)+'(double);\n')
        f.write('static int nk_parameter(int slot,double v){(void)v;switch(slot){\n')
        for slot in range(len(parameters)):f.write(f'case {slot}:return nk_live_{slot}(v);\n')
        f.write('default:return 0;}}\n')
    return labels


def build(project, target_index, options, stage, cache, expected=None):
    start=time.monotonic()
    target = Target(project, target_index, expected)
    folder = Path(stage)/'src'
    report = prepare(target, folder, options)
    sources = report.pop('sources')
    report.update(target.info, files=len(sources))
    output = Path(stage)/'controller.exe'
    base, env = compiler(cache, folder)
    # All filenames, arguments and the work directory are determined here, never
    # forwarded from <MiscControls>, <UserProg> or Keil's output/debug options.
    args = base + ['-fno-color-diagnostics','-ffunction-sections','-fdata-sections',
                   '-Wl,--gc-sections','-Wno-unknown-pragmas','-Wno-unused-function',
                   '-Wno-pointer-to-int-cast','-Wno-ignored-attributes','-fshort-enums','-funsigned-char',
                   '-I',folder,'-I',HERE,'-I',RUNTIME.parent/'sdk']
    names=report.pop('sourceNames')
    use_cpp = False
    for name,defines in sources:
        if name.endswith(('.cpp','.cc')):
            use_cpp=True
        # Per-file macros must not bleed into the next source file.
        path = folder/name
        preamble = ''.join(f'#define {k} {v}\n' for k,v in defines.items())
        if preamble:
            path.write_text(preamble+path.read_text('utf8'),encoding='utf8')
    warnings=[]
    def invoke(extra,stdin=None):
        remaining=150-(time.monotonic()-start)
        if remaining<=0:raise ValueError('工程编译超时')
        result=subprocess.run(list(map(str,args+['-Qunused-arguments']+extra)),cwd=folder,env=env,
                              creationflags=subprocess.CREATE_NO_WINDOW,input=stdin or b'',
                              stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=min(remaining,100))
        msg=result.stderr.decode('utf8','replace')
        if result.returncode==0:
            warnings.extend(v[:180] for v in msg.splitlines() if 'warning:' in v)
            return result.stdout
        _issues(folder,names,msg)
        lines=msg.replace(str(folder),'').replace(str(HERE),'').splitlines()
        errors=[ln for ln in lines if 'error:' in ln or 'undefined symbol:' in ln]
        hint='请检查头文件、工程宏及外设支持。'
        if 'ips200pro_' in msg.lower():hint='尚未接入 IPS200 Pro 图形界面。'
        elif 'gps_' in msg.lower():hint='车端仿真没有 GPS 接口。'
        elif any(name in msg for name in ('PWM_ARR_ADDR','PWM_CCR_ADDR','PWM_CCER_ADDR','PWM_CCMR_ADDR')):
            hint='暂不支持通过底层地址表读写 PWM 寄存器。车端仿真也不包含发射端电源硬件。'
        elif 'undefined symbol:' in msg:
            hint='存在未链接的函数或变量。请检查参与构建的源码和二进制库依赖。'
        raise ValueError('Keil 工程编译失败。'+hint+'\n'+'\n'.join((errors or lines)[:9])[:1120])
    _resolve_pal(folder,[name for name,_ in sources],report,options,invoke)
    report['parameters']=parameter_list(options.get('parameters',''))
    report['watch']=watch_points(folder,sources,names,options,report['parameters'])
    objects=Path(cache)/'keil-objects'
    objects.mkdir(exist_ok=True)
    reused=0
    link=[]
    for i,name in enumerate([n for n,_ in sources]+[HERE/'sim.c']):
        # Include expanded headers, per-file defines and the language in each
        # key. Never read a persistent cache from an imported Keil project.
        flags=[] if str(name).endswith(('.cpp','.cc')) else ['-std=gnu11']
        data=invoke(flags+['-E','-P',name])
        key=hashlib.sha256((str(flags)+str(name)).encode()+data).hexdigest()
        cached=objects/(key+'.o')
        local=folder/('unit'+str(i)+'.o')
        if cached.is_file() and not cached.is_symlink():
            shutil.copyfile(cached,local)
            if i<len(sources):reused+=1
        else:
            invoke(flags+['-c',name,'-o',local])
            shutil.copyfile(local,cached)
        link.append(local)
    invoke(link+(['-lc++','-lc++abi'] if use_cpp else [])+['-o',output])
    for old in sorted(objects.glob('*.o'),key=lambda p:p.stat().st_mtime)[:-512]:
        old.unlink(missing_ok=True)
    report['cache']=dict(reused=reused,built=len(sources)-reused,ms=round((time.monotonic()-start)*1000))
    report['sha256']=digest(output)
    report['diagnostics']=list(dict.fromkeys(warnings))[:8]
    return report


def main():
    mode, stage, cache = sys.argv[1:]
    stage=Path(stage).resolve()
    selected=Path((stage/'selection.txt').read_text('utf-8-sig').strip())
    if mode=='inspect':
        result=inspect_project(selected)
    elif mode=='build':
        config=json.loads((stage/'request.json').read_text('utf8'))
        result=build(selected,config['index'],config['settings'],stage,Path(cache),config['digest'])
    else:
        raise ValueError('无效的工程操作')
    sys.stdout.buffer.write(json.dumps(result,ensure_ascii=False,allow_nan=False).encode('utf8'))


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        sys.stderr.buffer.write(str(error).encode('utf8','replace'))
        sys.exit(1)
