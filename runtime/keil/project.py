"""Read µVision C51/C251 project metadata. Never invoke Keil, its hooks, or build commands."""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree

MODELS = ('Ai8051U', 'STC32G144K246', 'STC32G12K128', 'STC32G8K64', 'STC8H8K64U')
MAX_SOURCE = 4 << 20
MAX_PROJECT = 8 << 20


def read_local(path, limit=MAX_SOURCE):
    if not path.is_file() or path.stat().st_size > limit:
        raise ValueError(f'文件不存在或超过 {limit >> 20} MiB：{path.name}')
    with path.open('rb') as source:
        data = source.read(limit + 1)
    if len(data) > limit:
        raise ValueError(f'文件太大：{path.name}')
    return data


def decode(data, label):
    try:
        if data.startswith((b'\xfe\xff', b'\xff\xfe')):
            text = data.decode('utf-16')
        else:
            try:
                text = data.decode('utf-8-sig')
            except UnicodeDecodeError:
                text = data.decode('gb18030')
    except UnicodeDecodeError as exc:
        raise ValueError('无法识别源码编码，请使用 UTF-8、GBK 或带 BOM 的 UTF-16：'+label) from exc
    if '\0' in text:
        raise ValueError('不能读取二进制源码：'+label)
    return text.replace('\r\n', '\n').replace('\r', '\n')


def detect(device, toolset):
    name = re.sub('[^A-Z0-9]', '', device.upper())
    tool = re.sub('[^A-Z0-9]', '', toolset.upper())
    if any(x in tool for x in ('ARM','C166','C16X')):
        raise ValueError('此工程使用了非 C51/C251 工具链')
    selected = 'C251' if '251' in tool else 'C51' if '51' in tool else ''
    if re.search(r'(AI|STC)8051U(?=$|8B|32B|SERIES|C51|C251|LQFP|QFN)', name):
        mode = re.search(r'8051U(8|32)B', name)
        expected = ('C51' if mode[1] == '8' else 'C251') if mode else selected
        if not expected:
            raise ValueError('Ai8051U 需要选择 8 位 C51 或 32 位 C251 模式')
        model = MODELS[0]
    else:
        normalized = re.sub(r'AI(?=(?:32G|8H))', 'STC', name)
        model = next((x for x in MODELS[1:] if re.search(
            re.escape(x)+r'(?=$|SERIES|C51|C251|QFN|LQFP|TSSOP|DIP|[0-9]{2}[IC])',normalized)), None)
        if not model:
            raise ValueError('无法识别主控：'+(device[:60] or '工程未指定型号'))
        expected = 'C51' if model == 'STC8H8K64U' else 'C251'
    if selected and selected != expected:
        raise ValueError(f'{model} 与所选工具链 {selected} 不匹配')
    return model, expected


def _xml(file):
    if file.suffix.lower() not in ('.uvproj','.uvprojx'):
        raise ValueError('请选择 .uvproj 或 .uvprojx 文件')
    raw = read_local(file, MAX_PROJECT)
    xml = decode(raw, file.name)
    if re.search(r'<!\s*(DOCTYPE|ENTITY)\b', xml, re.I):
        raise ValueError('不支持包含 DTD 或实体声明的工程')
    try:
        root = ElementTree.fromstring(xml)
    except ElementTree.ParseError as exc:
        raise ValueError('Keil 工程 XML 错误：'+str(exc)) from exc
    for elem in root.iter():
        elem.tag = elem.tag.rsplit('}', 1)[-1]
    targets = root.findall('./Targets/Target')
    if root.tag != 'Project' or not 1 <= len(targets) <= 64:
        raise ValueError('工程应有 1 至 64 个 Target')
    return targets, hashlib.sha256(raw).hexdigest()


def _info(target, index):
    device = (target.findtext('TargetOption/TargetCommonOption/Device') or target.findtext('.//Device') or '').strip()
    name = (target.findtext('TargetName') or f'Target {index+1}').strip()
    tool = target.findtext('ToolsetName') or ''
    if not tool:
        for code in ('C251','C51'):
            if target.find('.//'+code) is not None:
                tool = code
                break
    result = dict(name=name[:100], device=device[:100], index=index)
    clock = re.search(r'\bCLOCK\s*\(\s*(\d+)\s*\)',target.findtext('.//Cpu') or '',re.I)
    if clock and 1000000 <= int(clock[1]) <= 240000000:
        result['clock'] = int(clock[1])
    try:
        try:
            cpu, compiler = detect(device or name, tool)
        except ValueError:
            if not device or not re.fullmatch(r'(?:generic|8051|80251|STC32G)(?: series)?',device,re.I):
                raise
            cpu, compiler = detect(name, tool)
        result.update(cpu=cpu, compiler=compiler)
    except ValueError as exc:
        result['error'] = str(exc)
    return result


def inspect_project(file):
    file = Path(file)
    targets, digest = _xml(file)
    return dict(label=file.name, digest=digest, targets=[_info(t, i) for i,t in enumerate(targets)])


def path_at(base, value):
    value = value.strip().strip('"').replace('\\','/')
    if (not value or value.startswith('//') or re.search(r'[\x00-\x1f<>|*?]',value)
            or ':' in re.sub('^[a-zA-Z]:/', '', value)):
        raise ValueError('工程中有无效路径或网络共享路径：'+value[:90])
    path = (base/value).resolve()
    if str(path).startswith('\\\\'):
        raise ValueError('请将工程及依赖放在本机磁盘')
    return path


def _enabled(elem):
    return not any((v.text or '').strip() == '0'
                   for v in elem.findall('./CommonProperty/IncludeInBuild')) if elem is not None else True


def _options(node, compiler, folder, defines, dirs):
    if node is None:
        return
    # Use only C preprocessor settings. No assembler, linker or custom command options.
    for settings in node.findall('.//'+compiler+'/VariousControls'):
        for directory in (settings.findtext('IncludePath') or '').split(';'):
            if directory.strip():
                path = path_at(folder, directory)
                if path not in dirs:
                    dirs.append(path)
        for key in ('Undefine', 'Define'):
            fields = settings.findtext(key) or ''
            for m in re.finditer(r'(?:[^\s,;"]|"(?:\\.|[^"\\])*")+', fields):
                label, sep, value = m[0].partition('=')
                if not re.fullmatch(r'[A-Za-z_]\w*',label) or len(value) > 2048:
                    raise ValueError('不支持此宏定义：'+label[:60])
                if key == 'Define':
                    defines[label] = value if sep else '1'
                else:
                    defines.pop(label, None)
    if len(dirs)>128 or len(defines)>512:
        raise ValueError('工程包含路径或预定义宏过多')


@dataclass
class Unit:
    path: Path
    defines: dict
    dirs: list


class Target:
    def __init__(self, file, index, expected=None):
        self.path = Path(file).resolve()
        self.folder = self.path.parent
        targets, digest = _xml(self.path)
        if expected is not None and digest != expected:
            raise ValueError('工程配置已变化，请重新选择')
        if type(index) is not int or not 0 <= index < len(targets):
            raise ValueError('无效的 Target')
        target = targets[index]
        self.info = _info(target, index)
        if self.info.get('error'):
            raise ValueError(self.info['error'])
        self.cpu, self.compiler = self.info['cpu'],self.info['compiler']
        self.units, self.drivers, self.headers, self.binary = [], [], [], []
        self.hooks = any((n.text or '').strip()=='1' for n in target.iter() if n.tag.startswith('RunUserProg'))
        self.digest = digest
        self.legacy = any('seekfree_libraries/zf_' in (n.text or '').lower().replace('\\','/')
                          for n in target.findall('.//FilePath'))
        self.defines, self.dirs = {}, []
        _options(target.find('TargetOption'), self.compiler, self.folder, self.defines, self.dirs)
        seen = set()
        for section in target.findall('Groups/Group'):
            group = section.find('GroupOption')
            if not _enabled(group):
                continue
            for entry in section.findall('Files/File'):
                options = entry.find('FileOption')
                if not _enabled(options):
                    continue
                raw = entry.findtext('FilePath') or entry.findtext('FileName') or ''
                extension = Path(raw).suffix.lower()
                if extension not in {'.c','.h','.inc','.a51','.a251','.s','.asm','.lib','.obj','.cpp','.hpp','.cc'}:
                    continue
                path = path_at(self.folder, raw)
                if path in seen:
                    continue
                seen.add(path)
                if len(seen)>1200:
                    raise ValueError('工程条目超过 1200 个')
                lower = path.name.lower()
                if extension in ('.h','.hpp','.inc'):
                    self.headers.append(path)
                elif extension not in ('.c','.cpp','.cc'):
                    self.binary.append(path)
                elif self.legacy and (
                      path.parent.name.lower()=='seekfree_libraries' and lower.startswith('zf_')
                      or path.parent.name.lower() in ('seekfree_peripheral','seekfree_components') and lower.startswith('seekfree_')
                      or path.parent.name.lower()=='libraries' and lower in ('board.c','common.c')):
                    self.drivers.append(path)
                elif (lower.startswith(('zf_driver_', 'zf_device_', 'zf_common_'))
                      and path.parent.name.lower() in ('zf_common','zf_driver','zf_device')
                      or lower in ('seekfree_assistant.c','seekfree_assistant_interface.c','seekfree_assistant_inface.c')
                      and path.parent.name.lower()=='zf_components'):
                    self.drivers.append(path)
                else:
                    defines, dirs = dict(self.defines), list(self.dirs)
                    _options(group, self.compiler, self.folder, defines, dirs)
                    _options(options, self.compiler, self.folder, defines, dirs)
                    if not path.is_file():
                        raise ValueError('找不到工程源码：'+raw[:160]+'。请保留工程目录结构。')
                    self.units.append(Unit(path, defines, dirs))
        if not self.units or len(self.units)>180:
            raise ValueError('所选 Target 需包含 1 至 180 个应用源码文件')
