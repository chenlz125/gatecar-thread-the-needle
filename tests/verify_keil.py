"""Exercise isolated Python, the offline compiler and the real NMF1 binary protocol on Windows."""
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile


def sensor(name, kind, values=(), pixels=b'', width=0, height=0, seq=0, flags=3,quality=(),aux=()):
    return (struct.pack('<8i2d7i', kind,len(name),seq,flags,0,width,height,0,0,0,len(values),len(quality),len(aux),
                        len(pixels),0,0,0) + name.encode('ascii') +
            struct.pack('<'+'d'*len(values), *values) + struct.pack('<'+'i'*len(quality),*quality) +
            struct.pack('<'+'d'*len(aux),*aux) + pixels)


def observations(tick, left=0, right=0, brightness=0, line=False):
    w,h = (1500,1) if line else (80,60)
    return (struct.pack('<3i',0x31464d4e,tick,3) +
            sensor('coilL',1,[left],seq=tick) + sensor('coilR',1,[right],seq=tick) +
            sensor('eye',2,pixels=bytes([brightness])*(w*h),width=w,height=h,seq=tick))


def play(exe, frames):
    result = subprocess.run([exe],cwd=exe.parent, input=b''.join(frames),timeout=12,
                            capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW)
    assert result.returncode == 0, (result.returncode,result.stderr[:200])
    assert len(result.stdout) == 32*len(frames), (len(result.stdout),result.stderr[:200])
    response = list(struct.iter_unpack('<ii3d',result.stdout))
    for tick,row in enumerate(response):
        assert row[:2]==(0x31444d43,tick) and all(math.isfinite(x) for x in row),row
    return [r[2:] for r in response]


def make_picker(root):
    sys.path.insert(0,str(root))
    from bridge import Studio

    class Selected(Studio):
        # Only replace the human selection in the Windows picker.
        def _execute(self,args,*a,**kw):
            if args[0].name=='ChooseController.exe':
                assert args[2]=='--keil'
                (args[1]/'selection.txt').write_text(str(self.project),encoding='utf8')
                return self.project.name
            return super()._execute(args,*a,**kw)
    return Selected(root,None,None)


def register_cases(app,source,exe):
    """Use the same target definitions but a non-Seekfree program and raw timer/ADC/PWM."""
    project=source/'寄存器.uvprojx'
    project.write_bytes((source/'NeedleCar.uvproj').read_bytes())
    (source/'src/main.c').write_bytes(r'''/* 启动按键 */
#ifdef __C51__
#include "STC8H.h"
#else
#include "STC32Gxx.h"
#endif
sbit START = P7^0;
static volatile unsigned char ticks;
extern void motor(unsigned int value);
void timer0_interrupt(void) interrupt 1 using 1 {
    ticks++;
}
void main(void) {
    unsigned int xdata result;
    AUXR=0x80; TH0=0x8a; TL0=0xd0;
    ET0=TR0=EA=1;
    ADCCFG=0x20;
    while (START) { _nop_(); }
    for(;;) {
        ADC_CONTR = 0x80;
        ADC_START=1;
        while (!ADC_FLAG);
        result=((unsigned int)ADC_RES<<8)|ADC_RESL;
        motor(result+ticks);
    }
}
'''.encode('gb18030'))
    (source/'src/control.c').write_text(r'''
#ifdef __C51__
#include "STC8H.h"
#else
#include "STC32Gxx.h"
#endif
void motor(unsigned int duty) {
    PWMA_ARRH=0x27; PWMA_ARRL=0x0f;
    PWMA_CCR1H=duty>>8;
    PWMA_CCR1L=duty;
}
''',encoding='ascii')
    app.project=project
    picked=app._choose_keil()
    for index,target in enumerate(picked['targets']):
        settings=dict(start='!P70',press=10,hold=20,clock=30000000,adc={'0':'coilR'})
        app._build_keil(dict(token=picked['token'],index=index,settings=settings))
        rows=play(exe,[observations(i,2400,1200) for i in range(5)])
        assert all(row==(0,0,0) for row in rows[:2]),rows
        for i,row in enumerate(rows[2:],2):
            assert math.isclose(row[0],(1200+5*i)*.0008,abs_tol=1e-6),rows
        print('PASS register IRQ, GPIO, ADC, PWM',target['cpu'],target['compiler'],flush=True)


def board_case(app,source,exe):
    (source/'src/control.c').write_text('/* unused */',encoding='ascii')
    (source/'src/main.c').write_text(r'''
#include "zf_common_headfile.h"
#define MOTOR_PWM PWMA_CH1P_P60
#define FAN_PWM PWMB_CH3_P33
#define SERVO_PWM PWMB_CH1_P74
static volatile uint16 ticks,started;
void timer(void) interrupt T2_VECTOR {ticks++;}
void key(void) interrupt INT0_VECTOR {started++;}
void main(void) {
    uint8 eeprom[2]={6,8},mem[2]={0};
    fifo_struct q;
    uint16 store[2],u,v=0;
    uint32 count;
    clock_init(SYSTEM_CLOCK_30M);
    T2H=0x8a; T2L=0xd0; T2x12=T2R=ET2=EA=1;
    exti_init(INT0_P32,EXTI_TRIGGER_FALLING);
    iap_init();iap_erase_page(0);iap_write_buff(0,eeprom,2);iap_read_buff(0,mem,2);
    fifo_init(&q,FIFO_DATA_16BIT,store,2);
    encoder_dir_init(TIM2_ENCOEDER,IO_P30,TIM2_ENCOEDER_P12);
    pwm_init(MOTOR_PWM,17000,0);
    pwm_init(SERVO_PWM,50,750);
    pwm_init(FAN_PWM,17000,0);
    while(1){
        imu660ra_get_gyro();
        dl1b_get_distance();
        u=dl1b_distance_mm;
        fifo_write_buffer(&q,&u,1);
        count=1;
        fifo_read_buffer(&q,&v,&count,FIFO_READ_AND_CLEAN);
        pwm_set_duty(MOTOR_PWM,v+mem[0]+ticks+started*100);
        printf("board %d\n",(int)(ticks/5));
        pwm_set_duty(SERVO_PWM,750+encoder_get_count(TIM2_ENCOEDER));
        encoder_clear_count(TIM2_ENCOEDER);
        if (pal_finish_flag) {
            pwm_set_duty(FAN_PWM,pal_image[PAL_H-1][PAL_W-1]+imu660ra_gyro_z);
            pal_finish_flag=0;
        }
    }
}
''',encoding='ascii')
    picked=app._choose_keil()
    for size in (80,160,320):
        settings=dict(pal=size,start='!P32',press=10,hold=5)
        report=app._build_keil(dict(token=picked['token'],index=0,settings=settings))
        assert report['controller']['keil']['bindings']['pal']==[size,size*3//4]
        frames=[]
        for i in range(4):
            pixels=bytes([1,2,3,120+i])
            frames.append(struct.pack('<3i',0x31464d4e,i,4)+
                          sensor('eye',2,pixels=pixels,width=2,height=2,seq=i)+
                          sensor('tof',4,[12,601+i,800],quality=[2,0,0],seq=i)+
                          sensor('imu',5,[0,0,10,0,0,1],seq=i)+
                          sensor('rearL',7,[0,i*5],seq=i))
        for i,(v,steer,fan) in enumerate(play(exe,frames)):
            assert math.isclose(v,(607+i*6+(100 if i>=2 else 0))*.0008,abs_tol=1e-6),(i,v)
            assert math.isclose(steer,i*.9,abs_tol=1e-5),(i,steer)
            assert math.isclose(fan,(284+i)/10000,abs_tol=1e-6),(i,fan)
        assert 'board 3' in app._keil_output()['text']
        print('PASS',size,'PAL resampling, ToF quality, IMU, encoder, button IRQ, Timer2, FIFO, IAP',flush=True)


def legacy_case(app,source,exe):
    legacy=source/'libraries/seekfree_libraries'
    legacy.mkdir(parents=True)
    (legacy/'zf_adc.c').write_text('#error original_board_should_not_compile',encoding='ascii')
    (source/'src/control.c').write_text('/* optional application */',encoding='ascii')
    (source/'src/main.c').write_text(r'''
#include "headfile.h"
volatile unsigned int ticks;
void timer0_isr(void) interrupt 1 {ticks++;}
void main(void) {
    board_init();
    adc_init(ADC_P10,ADC_SYSclk_DIV_16);
    pwm_init(PWMA_CH1P_P60,17000,0);
    pit_timer_ms(TIM_0,1);
    EnableGlobalIRQ();
    if(sizeof(int)!=2)while(1);
    while(1){
        unsigned int v=adc_once(ADC_P10,ADC_10BIT);
        pwm_duty(PWMA_CH1P_P60,v+ticks);
        SBUF='K';while(!TI);TI=0;
        S2BUF='2';while(!UART2_GET_TX_FLAG);UART2_CLEAR_TX_FLAG;
    }
}
''',encoding='ascii')
    contents=(source/'NeedleCar.uvproj').read_text('utf8').replace('<Files>','<Files><File>'
          '<FilePath>libraries/seekfree_libraries/zf_adc.c</FilePath></File>')
    app.project=source/'legacy.uvproj'
    app.project.write_text(contents,encoding='utf8')
    picked=app._choose_keil()
    item=app._build_keil(dict(token=picked['token'],index=3))['controller']
    assert item['keil']['drivers']==1
    result=play(exe,[observations(i,2000) for i in range(4)])
    for i,(speed,_,_) in enumerate(result):
        assert math.isclose(speed,(500+i*5)*.0008,abs_tol=.000001),result
    assert app._keil_output()['text']=='K2K2K2K2'
    print('PASS legacy STC8H8K64U ADC, 16-bit int, timers, UART and PWM',flush=True)


def verify(root):
    app=make_picker(root)
    previous=os.environ['PATH']
    try:
        os.environ['PATH']=str(Path(os.environ['SystemRoot'])/'System32')
        assert not any(shutil.which(n) for n in ['gcc','clang','python','UV4','C51','C251'])
        source=app.home/'含 空格的工程'
        shutil.copytree(root/'sdk/keil-demo',source)
        app.project=source/'NeedleCar.uvproj'
        snapshot=lambda:{p.relative_to(source):hashlib.sha256(p.read_bytes()).hexdigest()
                         for p in source.rglob('*') if p.is_file()}
        before=snapshot()
        data=app._choose_keil()
        assert len(data['targets'])==6 and 'path' not in data
        exe=app.home/'chosen/controller.exe'
        hashes=set()
        for index,t in enumerate(data['targets']):
            item=app._build_keil(dict(token=data['token'],index=index))['controller']
            report=item['keil']
            assert report['files']==2 and report['headers']==1 and t['cpu']==report['cpu']
            hashes.add(item['sha256'])
            frames=[observations(0),observations(1,2400,1200,160),observations(2,1200,2400,32,True)]
            outputs=play(exe,frames)
            assert 'ADC=2400,1200' in app._keil_output()['text']
            assert outputs[0]==(0,0,0),outputs
            for row,adc,steer,fan in [(outputs[1],2400,10.8,.116),(outputs[2],1200,-8.64,.1032)]:
                assert math.isclose(row[0],(1200+index*50+adc//16)*8/10000,abs_tol=.00001),outputs
                assert math.isclose(row[1],steer,abs_tol=.0001) and math.isclose(row[2],fan),outputs
            print('PASS',report['cpu'],report['compiler'],outputs,flush=True)
        assert len(hashes)==6 and snapshot()==before
        selected=app.pick
        app._build_keil(dict(token=data['token'],index=0,check=True))
        assert selected==app.pick and hashlib.sha256(exe.read_bytes()).hexdigest()==selected['sha256']
        empty=source/'src/control.c'
        empty.write_text('#error invalid_test_case\n',encoding='utf8')
        try:
            app._build_keil(dict(token=data['token'],index=0))
        except ValueError as exc:
            assert 'invalid_test_case' in str(exc),str(exc)
        else:
            raise AssertionError('Broken application accepted')
        assert app.pick==selected and hashlib.sha256(exe.read_bytes()).hexdigest()==selected['sha256']
        print('PASS read-only sources, check-only and rollback on build failure',flush=True)
        register_cases(app,source,exe)
        board_case(app,source,exe)
        legacy_case(app,source,exe)
    finally:
        os.environ['PATH']=previous
        app.dispose()


if __name__=='__main__':
    path=Path(sys.argv[1]).resolve(strict=True)
    if path.is_dir():
        verify(path)
    else:
        with tempfile.TemporaryDirectory(prefix='Keil 验收 ', ignore_cleanup_errors=True) as tmp:
            with zipfile.ZipFile(path) as bundle:
                bundle.extractall(tmp)
            verify(next(Path(tmp).rglob('gatecar-plugin.json')).parent)
