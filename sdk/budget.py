"""Evaluate capture-budget.json. Standard library only. No IO with hardware or external services."""
from pathlib import Path
import json,csv,sys,math

def calculate(spec):
    s=spec
    cap=s['acquisition_limit_Hz']
    hz=s['control_hz'];period=1/hz
    ram=s['xdata_B'];free=ram-s['reserve_control_B']
    cpu=s['cpu_Hz'];budget=cpu*(1-s['reserved_cpu_fraction'])
    adc=s['adc12_limit_sps']
    records=[]
    def row(profile,item,demand,unit,maximum=None,note=''):
        status='计算值' if maximum is None else '数值内' if demand<=maximum else '超限'
        for v in (demand,maximum):
            if v is not None and not math.isfinite(v):raise ValueError(item)
        def f(x):return '' if x is None else round(x,6) if abs(x)>1e5 else round(x,9)
        records.append([profile,item,f(demand),unit,f(maximum),f(None if maximum is None else maximum-demand),status,note])
    def pending(profile,item,note):
        records.append([profile,item,'','','','','受阻',note])
    row('all','控制窗',period*1000,'ms')
    row('all','控制窗总周期',cpu/hz,'cycles',None,'假定主频，未扣除中断与访存')
    row('all','预留控制后可用周期',budget/hz,'cycles',cpu/hz,'按项目比例预留，实物需测最坏执行时间')
    row('all','预留控制后连续 XDATA',free,'B',ram,'仅估计容量，按链接图复核分区与 DMA 寻址')
    c=s['CCD_LINE'];slots=c['lead']+c['active']+c['trail']
    line=slots+c['guard'];batch=c['batch'];dma=(2*batch+c['metadata_B'])*c['channels']
    if line%batch or batch not in (1,2,4,8,16,32,64,128,256):raise ValueError('CCD DMA batches')
    for name,f in c['profiles_Hz'].items():
        key='CCD/'+name;ppm=c['ppm']*1e-6
        fast=f*(1+ppm);slow=f*(1-ppm)
        row(key,'主时钟正偏',fast*c['drive_ratio'],'Hz',cap)
        row(key,'主时钟器件上界',fast*c['drive_ratio'],'Hz',4e6)
        row(key,'读出正偏',fast,'Hz',2e6)
        row(key,'读出负偏下界约束',200000,'Hz',slow,'此行需求为最低读出率，右列为负偏实际值')
        row(key,'12 位 ADC 峰值',fast*c['channels'],'S/s',adc,'片内单 ADC，其他任务未计入')
        row(key,'硬件读出',slots/slow*1e3,'ms',period*1e3)
        row(key,'最慢读出含余量',line/slow*1e3,'ms',period*1e3,'假定独立固定控制窗')
        row(key,'间歇采集平均',line*hz*c['channels'],'S/s',adc)
        row(key,'有效灰度带宽',c['active']*hz,'B/s')
        row(key,'模拟前端可用周期上界',1e6/fast,'µs',None,'还要扣除输出延迟及 ADC 采样孔径')
        row(key,'紧急批次处理时间',batch/fast*1e6,'µs')
        row(key,'原始 DMA 批数',line//batch,'batches/line')
        row(key,'单批占用',dma,'B')
        row(key,'DMA 写带宽等效峰值',fast/batch*dma,'B/s',note='批平均值，元数据集中写入可能产生更高突发')
        row(key,'DMA 写带宽平均值',line*hz/batch*dma,'B/s')
        row(key,'原始和 Y8 双行',2*(line//batch*dma+c['active']),'B',free)
        row(key,'CPU 可用上界',budget/(c['active']*hz),'cycles/active pixel')
        pending(key,'实际 ADC/DMA/IO','需测 SI 或 SH/ICG 相位、模拟建立、跨批连续写、丢样及峰值任务执行时间')
    t=s['TSL1401CL'];key='TSL1401CL';eps=t['ppm']*1e-6
    low=t['Hz']*(1-eps);high=t['Hz']*(1+eps)
    row(key,'CLK 及 ADC 锁存',high,'Hz',cap)
    row(key,'器件最大 CLK',high,'Hz',t['max_Hz'])
    row(key,'12 位 ADC 峰值',high,'S/s',adc)
    row(key,'释放时钟及转移余量',t['release_clock']/low*1e3+t['transfer_us']/1e3,'ms',period*1e3)
    row(key,'标称积分',(period-t['setup']/t['Hz'])*1e3,'ms',100)
    row(key,'单通道双批和 Y8 双行',2*(t['active']*3+c['metadata_B']),'B',free)
    row(key,'有效吞吐',t['active']*hz,'B/s')
    pending(key,'模块安装与板端读出','备选接口，需新适配板与台架实测')
    p=s['ANALOG_VIDEO'];key='PAL'
    ppm=p['reference_ppm']*1e-6;f=p['decoder_Hz'];peak=f*(1+ppm);h=sum(p['line'])
    rate=p['fps'];w,r=p['roi'];out=w*r*rate
    assert h*p['frame_lines']*rate==f and p['bus_bits']==8
    row(key,'参考源',p['crystal_Hz']*(1+ppm),'Hz',cap)
    row(key,'参考公差折算采样上界',peak,'Hz',cap,'不含行锁相环和源偏差，不能视为实测上界')
    row(key,'ADC 片内直采需求',peak,'S/s',adc,'直采路线不采用')
    row(key,'行时间标称',1e6*h/f,'µs')
    row(key,'有效模拟行窗口',1e6*p['line'][2]/f,'µs')
    row(key,'数字消隐',h-p['encoded_active_B'],'B/line')
    row(key,'全流量峰值估算',peak,'B/s')
    row(key,'数字有效区',p['encoded_active_B']*p['active_lines']*rate,'B/s')
    row(key,'整帧含消隐',h*p['frame_lines'],'B',free)
    row(key,'全速输入每字节周期',cpu/peak,'cycles/B')
    row(key,'每控制步原始输入',math.ceil(peak/hz),'B',free)
    row(key,'一帧灰度 ROI',w*r,'B',free)
    row(key,'两帧灰度 ROI',w*r*2,'B',free,'双全帧方案舍弃')
    row(key,'双条带与双缩略图',2*(w*p['strip_rows']+math.prod(p['legacy'])),'B',free)
    row(key,'灰度 ROI 平均吞吐',out,'B/s')
    row(key,'兼容缩略图吞吐',math.prod(p['legacy'])*rate,'B/s')
    row(key,'灰度 ROI 预留后周期',budget/out,'cycles/B',None,'仅在前端已降采样、去色度时适用')
    row(key,'原始流 5ms 缓冲最低需求',math.ceil(peak*period),'B',note='仅覆盖一次 5ms 读端停顿，仍需持续排空')
    pending(key,'前端和行锁相','需核查解码器与缓存资格、源漂移、最坏锁存、FIFO 带宽及同步丢失恢复')
    pending('all','全车电源与引脚','整板原理图、实际峰值电流与各路余量待核')
    return records

def main():
    here=Path(__file__).resolve().parent
    cfg=Path(sys.argv[1]) if len(sys.argv)>1 else here/'capture-budget.json'
    output=Path(sys.argv[2]) if len(sys.argv)>2 else Path.cwd()/'capture-budget.csv'
    rows=calculate(json.loads(cfg.read_text('utf-8-sig')))
    with output.open('w',encoding='utf-8-sig',newline='') as f:
        tab=csv.writer(f)
        tab.writerow(['配置','指标','估计或需求','单位','已知上限或预算','余量','判定','条件'])
        tab.writerows(rows)
    print('Calculated',len(rows),'rows;',sum(r[-2]=='超限' for r in rows),'over budget;',sum(r[-2]=='受阻' for r in rows),'unverified. No physical test.')
if __name__=='__main__':main()
