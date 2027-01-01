"""Offline build helper. The bridge launches this process with the bundled Python in isolated mode."""
from __future__ import annotations
from pathlib import Path
import json
import os
import subprocess
import sys

RUNTIME = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RUNTIME))
from compile_controller import compiler, digest
from keil.project import Target, inspect_project
from keil.adapt import HERE, prepare


def build(project, target_index, options, stage, cache, expected=None):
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
    use_cpp = False
    for name,defines in sources:
        if name.endswith(('.cpp','.cc')):
            use_cpp=True
        # Per-file macros must not bleed into the next source file.
        path = folder/name
        preamble = ''.join(f'#define {k} {v}\n' for k,v in defines.items())
        if preamble:
            path.write_text(preamble+path.read_text('utf8'),encoding='utf8')
        args.append(name)
    args.append(HERE/'sim.c')
    if use_cpp:
        args.extend(['-lc++','-lc++abi'])
    else:
        args.append('-std=gnu11')
    args.extend(['-o',output])
    result = subprocess.run(list(map(str,args)),cwd=folder,env=env,creationflags=subprocess.CREATE_NO_WINDOW,
                            stdout=subprocess.PIPE,stderr=subprocess.PIPE,stdin=subprocess.DEVNULL,timeout=100)
    msg=(result.stderr or result.stdout).decode('utf8','replace')
    if result.returncode or not output.is_file():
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
    report['sha256']=digest(output)
    report['diagnostics']=[s[:150] for s in msg.splitlines() if 'warning:' in s][:6]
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
