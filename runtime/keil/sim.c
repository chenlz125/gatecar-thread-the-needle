/* Native source-level MCU adapter. Each request carries only the same sensor
   observations as an SDK controller. Time advances only on a Godot request. */
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <math.h>
#include <limits.h>
#include "stc.h"
#include "bindings.h"
#include "watch_hooks.h"
#define main nk_unused_sdk_entry
#include "needle.h"
#undef main

volatile nk_byte nk_ports[16], nk_sfr[256];
volatile uint8_t nk_regs[256];
uint32_t system_clock = NK_CLOCK;
nk_handler nk_timer[8], nk_ext[8];
void (*nk_uart[8])(uint8_t);
uint8_t uart_rx_buff[8][8];
uint8_t nk_uart_busy[9];
uint16_t tsl1401_data[2][128], ccd_data[1500];
uint8_t pal_image[NK_PAL_H][NK_PAL_W], mt9v03x_image[120][188];
volatile uint8_t pal_finish_flag, mt9v03x_finish_flag, tsl1401_finish_flag, ccd_finish_flag;
uint16_t dl1a_distance_mm, dl1b_distance_mm;
volatile uint8_t dl1a_finsh_flag, dl1b_finsh_flag;
int16_t nk_motion[5][9];
float seekfree_assistant_parameter[8];
float imu660rc_roll,imu660rc_pitch,imu660rc_yaw,imu660rc_quarternion[4]={1,0,0,0};
static const NeedleFrame *sensors;
static uint64_t now_us;
static void *scheduler, *application;
static int in_irq, returned, last_loop = -1, loop_budget;
static nk_handler vectors[128];
static int adc_pending;
static struct {int enabled,falling;} edges[5];
static const int timer_vectors[] = {1,3,12,19,20,21,22,23};
static struct {uint32_t period,elapsed; int enabled;} timers[8];
static struct {int active, hz, duty;} pwm[8];
static uint8_t shifts[32], *dma_buffer;
static size_t dma_bytes;
static int64_t pulses[2], cleared[8];
static int enc_side[8], encoders;
/* Optional debug points stay separate from both UART bytes and NMF1. */
static struct {char key[32];double value;} measures[32];
static unsigned used_measures;
void nk_debug(const char *label,double value){
    if(!label||!*label||!isfinite(value))return;
    unsigned n=0;
    for(;label[n];n++){
        char c=label[n];
        if(n>=31||!((c>='a'&&c<='z')||(c>='A'&&c<='Z')||
            (c>='0'&&c<='9')||c=='_'))return;
    }
    unsigned i=0;
    while(i<used_measures&&strcmp(measures[i].key,label))i++;
    if(i>=32)return;
    if(i==used_measures){memcpy(measures[i].key,label,n+1);used_measures++;}
    measures[i].value=value;
}
static void write_measures(int tick){
    static FILE *log;
    if(!used_measures)return;
    if(log&&ftell(log)>=262144){fclose(log);log=NULL;}
    if(!log)log=fopen("keil-observe.txt","wb");
    if(log){
        fprintf(log,"%d",tick);
        for(unsigned i=0;i<used_measures;i++)fprintf(log,",%s=%.9g",measures[i].key,measures[i].value);
        fputc('\n',log);fflush(log);
    }
    used_measures=0;
}

static double limit(double v,double lo,double hi){return v<lo?lo:(v>hi?hi:v);}
static void stop(const char *why){
    fprintf(stderr,"Keil: %s\n",why);fflush(stderr);exit(10);
}
/* Blank per-process parameter memory. Page writes can only clear bits. */
static uint8_t eeprom[65536];
static int iap_ready;
void nk_iap_init(void){
    if(!iap_ready){memset(eeprom,255,sizeof(eeprom));iap_ready=1;}
}
static void iap_check(uint32_t address,uint16_t length){
    nk_iap_init();
    if(address>=sizeof(eeprom) || length>sizeof(eeprom)-address)stop("IAP address out of range");
}
void nk_iap_read(uint32_t address,void *dst,uint16_t length){
    iap_check(address,length);
    memcpy(dst,eeprom+address,length);
}
void nk_iap_write(uint32_t address,const void *src,uint16_t length){
    iap_check(address,length);
    for(unsigned i=0;i<length;i++)eeprom[address+i]&=((const uint8_t *)src)[i];
}
void nk_iap_erase(uint32_t address){
    iap_check(address,1);
    memset(eeprom+(address&~511u),255,512);
}
static const NeedlePort *sample(const char *id) {
    const NeedlePort *p=needle_find(sensors,id);
    return p && p->valid ? p : NULL;
}
void nk_pin(int pin,int value){
    if((unsigned)pin>=128)return;
    unsigned mask=1u<<(pin&7);
    if(value)nk_ports[pin>>3].byte|=mask;
    else nk_ports[pin>>3].byte&=~mask;
}
int nk_readpin(int pin){
    return (unsigned)pin<128 ? (nk_ports[pin>>3].byte>>(pin&7))&1 : 0;
}
void nk_adc_mode(unsigned ch,unsigned shift){
    if(ch<32)shifts[ch]=shift<=4?shift:(shift<=12?12-shift:0);
}
void nk_uart_tx(unsigned n){
    if(n==1){fputc(SBUF,stdout);TI=1;}
    else if(n>=2 && n<=4){
        unsigned idx=192+2*(n-2);
        fputc(nk_regs[idx+1],stdout);
        nk_regs[idx]|=2;
    }else return;
    nk_uart_busy[n]=0;
}
uint16_t nk_adc(unsigned ch){
    if(ch>=32 || !adc_map[ch][0])return 0;
    const NeedlePort *p=sample(adc_map[ch]);
    if(!p || p->n<1)return 0;
    return (uint16_t)limit(p->data[0],0,4095)>>shifts[ch];
}
void nk_analog_start(void){
    if(!(ADC_CONTR&0x40))return;
    uint16_t value=nk_adc(ADC_CONTR&0x0f);
    if(ADCCFG&0x20){ADC_RES=value>>8;ADC_RESL=value&255;}
    else {ADC_RES=value>>4;ADC_RESL=value&15;}
    ADC_CONTR=(ADC_CONTR&~0x40)|0x20;
    adc_pending=1;
}
void nk_dma_dest(void *dest,size_t bytes){dma_buffer=dest;dma_bytes=bytes;}
void nk_dma_start(void){
    if(!(DMA_ADC_CR&0x40))return;
    if(!dma_buffer || !dma_bytes)stop("unsupported DMA buffer");
    unsigned mask=DMA_ADC_CHSW0|(DMA_ADC_CHSW1<<8);
    unsigned count=1u<<(1+(DMA_ADC_CFG&7));
    size_t stride=2*count+4,off=0;
    for(int ch=0;ch<16;ch++)if(mask&(1u<<ch)){
        if(off+stride>dma_bytes)stop("DMA length greater than destination");
        const NeedlePort *p=sample(adc_map[ch]);
        uint32_t sum=0;
        for(unsigned i=0;i<count;i++){
            /* Repeat a delivered waveform for a longer block. Without raw samples,
               provide the actual held ADC level, never a made-up carrier. */
            uint16_t v=p && p->an>=72?(uint16_t)limit(p->aux[8+i%64],0,4095):nk_adc(ch);
            memcpy(dma_buffer+off+i*2,&v,2);sum+=v;
        }
        uint16_t avg=(uint16_t)(sum/count);
        dma_buffer[off+2*count]=0;
        dma_buffer[off+2*count+1]=(uint8_t)((sum%count)*256/count);
        memcpy(dma_buffer+off+2*count+2,&avg,2);
        off+=stride;
    }
    DMA_ADC_CR&=~0x40;DMA_ADC_STA=1;
}

void nk_encoder(int ch){
    if((unsigned)ch>=8)return;
    if(!enc_side[ch])enc_side[ch]=1+(encoders++&1);
    nk_clear(ch);
}
int16_t nk_count(int ch){
    if((unsigned)ch>=8)return 0;
    int side=enc_side[ch]?enc_side[ch]-1:(ch&1);
    return (int16_t)(pulses[side]-cleared[ch]);
}
void nk_clear(int ch){
    if((unsigned)ch<8)cleared[ch]=pulses[enc_side[ch]?enc_side[ch]-1:(ch&1)];
}
void nk_range(unsigned device){
    const NeedlePort *p=sample("tof");
    uint16_t mm=0;
    if(p)for(int i=0;i<p->n;i++){
        if(i<p->qn && p->quality[i])continue;
        if(p->data[i]>0 && (!mm || mm>p->data[i]))mm=(uint16_t)limit(p->data[i],0,65535);
    }
    if(!device){dl1a_distance_mm=mm;dl1a_finsh_flag=mm!=0;}
    else {dl1b_distance_mm=mm;dl1b_finsh_flag=mm!=0;}
}
void nk_imu(int device,int part){
    if((unsigned)device>=5 || (unsigned)part>=3)return;
    const NeedlePort *p=sample("imu");
    int accel_only=p&&needle_accel_only(p);
    for(int i=0;i<3;i++){
        int slot=part*3+i,index=accel_only?slot-3:slot;
        double value=p && index>=0 && index<p->n?p->data[index]:0;
        /* Default ±2000 dps, ±8 g and 0.3 µT/LSB. */
        double ratio=part==0?16.4:(part==1?4096.0:1.0/0.3);
        nk_motion[device][slot]=(int16_t)lround(limit(value*ratio,-32768,32767));
    }
}
static void resize_gray(const NeedlePort *p,uint8_t *dst,int w,int h){
    for(int y=0;y<h;y++)for(int x=0;x<w;x++)
        dst[y*w+x]=p->image[((2*y+1)*p->height/(2*h))*p->width+(2*x+1)*p->width/(2*w)];
}
static void attitude(void){
    const NeedlePort *p=sample("imu");
    if(!p || p->n<3)return;
    const double radians=0.017453292519943295;
    int k=needle_accel_only(p)?0:3;
    if(k && sensors->tick>0){
        imu660rc_roll+=(float)(p->data[0]*.005);
        imu660rc_pitch+=(float)(p->data[1]*.005);
        imu660rc_yaw=(float)remainder(imu660rc_yaw+p->data[2]*.005,360);
    }
    if(p->n>=k+3){
        double x=p->data[k],y=p->data[k+1],z=p->data[k+2],norm=hypot(x,hypot(y,z));
        if(norm>.8 && norm<1.2){
            double correction=k && sensors->tick>0?.02:1.;
            imu660rc_roll+=(float)(correction*remainder(atan2(y,z)/radians-imu660rc_roll,360));
            imu660rc_pitch+=(float)(correction*(atan2(-x,hypot(y,z))/radians-imu660rc_pitch));
        }
    }
    double r=imu660rc_roll*radians*.5,t=imu660rc_pitch*radians*.5,a=imu660rc_yaw*radians*.5;
    double cr=cos(r),sr=sin(r),ct=cos(t),st=sin(t),ca=cos(a),sa=sin(a);
    imu660rc_quarternion[0]=(float)(cr*ct*ca+sr*st*sa);
    imu660rc_quarternion[1]=(float)(sr*ct*ca-cr*st*sa);
    imu660rc_quarternion[2]=(float)(cr*st*ca+sr*ct*sa);
    imu660rc_quarternion[3]=(float)(cr*ct*sa-sr*st*ca);
}
void nk_collect_ccd(void){
    const NeedlePort *p=sample("eye");
    if(!p || p->height!=1 || p->width<=0 || p->image_n<p->width)return;
    for(int i=0;i<1500;i++)ccd_data[i]=p->image[i*p->width/1500];
    for(int i=0;i<128;i++)tsl1401_data[0][i]=tsl1401_data[1][i]=p->image[i*p->width/128];
    tsl1401_finish_flag=ccd_finish_flag=1;
}
static void receive(void){
    const NeedlePort *p=sample("eye");
    if(!p){pal_finish_flag=mt9v03x_finish_flag=ccd_finish_flag=tsl1401_finish_flag=0;}
    else if(p->fresh && p->width>0 && p->height>0 && (int64_t)p->height*p->width<=p->image_n){
        if(p->height==1)nk_collect_ccd();
        else{
            resize_gray(p,&pal_image[0][0],NK_PAL_W,NK_PAL_H);
            resize_gray(p,&mt9v03x_image[0][0],188,120);
            pal_finish_flag=mt9v03x_finish_flag=1;
        }
    }
    for(int side=0;side<2;side++){
        p=sample(side?"rearR":"rearL");
        if(p && p->fresh && p->n>=2)pulses[side]+=(int32_t)p->data[1];
    }
    for(int part=0;part<3;part++)nk_imu(4,part);
    attitude();
}
void nk_pwm(int ch,unsigned hz,int duty){
    if((unsigned)ch>=8)return;
    pwm[ch].active=1;pwm[ch].hz=hz;pwm[ch].duty=duty;
}
void nk_duty(int ch,int duty){
    if((unsigned)ch<8)nk_pwm(ch,pwm[ch].hz,duty);
}
static void drive(NeedleDrive *out){
    double motor[3]={0};int used[3]={0};
    for(int i=0;i<8;i++){
        int hz=pwm[i].hz,role=pwm_map[i],duty=pwm[i].duty,top=NK_FULL;
        if(!pwm[i].active){
            if(!(NK_RAW_PWM&(1u<<i)))continue;
            int a=32+(i/4)*2;
            top=(nk_regs[a]*256+nk_regs[a+1])+1;
            if(top<=1)top=NK_FULL;
            int div=nk_regs[a+12]*256+nk_regs[a+13]+1;
            hz=(int)round((double)system_clock/div/top);
            if(hz>0 && div==1 && (role==3 || role==9) && hz>500)hz=50;
            duty=nk_regs[48+2*i]*256+nk_regs[49+2*i];
        }
        if(!role)role=(hz>=40 && hz<=350)?3:(i==6?4:(i&1?2:1));
        double v=limit((double)duty/top,-1,1);
        if(role==3){
            double us=1e6*v/(hz>0?hz:50);
            out->steer_inner_deg=duty?limit((us-NK_CENTER)*NK_GAIN,-60,60):0;
        }else if(role==4)out->fan=limit(v,0,1);
        else if(role==9)out->fan=limit((1e6*v/(hz>0?hz:50)-1000)/1000,0,1);
        else if(role==1||role==2||role==5||role==6||role==8){
            int side=role==8?2:(role-1)%2;
            int pin=dir_map[i];
            if(pin>=0 && nk_readpin(pin)!=dir_high[i])v=-v;
            if(role==5||role==6)v=-v;
            if(NK_DEAD_PCT>0){
                double dead=NK_DEAD_PCT*.01;
                v=copysign(fmax(0.,fabs(v)-dead)/(1.-dead),v);
            }
            used[side]=1;motor[side]+=v;
        }
    }
    int n=used[0]+used[1]+used[2];
    out->speed_m_s=n?NK_MAX_SPEED*limit((motor[0]+motor[1]+motor[2])/n,-1,1):0;
}

void nk_irq(int vector,nk_handler handler){
    if((unsigned)vector>=128)stop("unsupported interrupt number");
    if(vectors[vector] && vectors[vector]!=handler)stop("duplicate interrupt handler");
    vectors[vector]=handler;
}
void nk_set_timer(unsigned n,uint32_t us){
    if(n>=8)return;
    if(us!=UINT32_MAX && us){timers[n].period=us;timers[n].elapsed=0;}
    timers[n].enabled=us!=0;
}
void nk_exti(int line,int trigger){
    if((unsigned)line>=5)return;
    if(trigger==0 || trigger==1)edges[line].falling=trigger;
    edges[line].enabled=trigger>=0;
    if(line==0)EX0=trigger>=0;
    if(line==1)EX1=trigger>=0;
}
static void invoke(nk_handler handler){
    if(!handler || !EA)return;
    in_irq=1;
    handler();
    in_irq=0;
}
static uint32_t raw_period(unsigned i){
    unsigned reload,fast;
    switch(i){
        case 0: if(!TR0 || !ET0 || (TMOD&4))return 0;
                reload=TH0*256+TL0;fast=T0x12;break;
        case 1: if(!TR1 || !ET1 || (TMOD&64))return 0;
                reload=TH1*256+TL1;fast=T1x12;break;
        case 2: if(!T2R || !ET2 || T2_CT)return 0;
                reload=T2H*256+T2L;fast=T2x12;break;
        case 3: if(!T3R || !ET3 || T3_CT)return 0;
                reload=T3H*256+T3L;fast=T3x12;break;
        case 4: if(!T4R || !ET4 || T4_CT)return 0;
                reload=T4H*256+T4L;fast=T4x12;break;
        default:return 0;
    }
    if(!system_clock)stop("system clock cannot be zero");
    double div=(fast?1.:12.)*(nk_regs[25+i]+1);
    unsigned cycles=(i<2 && ((TMOD>>(4*i))&3)==2)?256-(reload>>8):65536-reload;
    return (uint32_t)fmax(1,round(cycles*div*1e6/system_clock));
}
static void dispatch(uint32_t delta){
    if(adc_pending && EADC && EA){
        adc_pending=0;
        if(ADC_FLAG)invoke(vectors[ADC_VECTOR]);
    }
    for(int i=0;i<8;i++){
        uint32_t period=timers[i].period;
        if(!period)period=raw_period(i);
        else if(!timers[i].enabled)continue;
        if(!period)continue;
        timers[i].elapsed+=delta;
        while(timers[i].elapsed>=period){
            timers[i].elapsed-=period;
            if(!EA)continue;
            nk_handler h=vectors[timer_vectors[i]];
            if(!h)h=nk_timer[i];
            invoke(h);
            if(timers[i].period && (!timers[i].enabled||timers[i].period!=period))break;
            if(!timers[i].period && raw_period(i)!=period)break;
        }
    }
}
uint32_t nk_millis(void){return (uint32_t)(now_us/1000);}
static void start_button(void){
    if(NK_START_PIN<0)return;
    uint32_t t=nk_millis();
    int held=t>=NK_PRESS_MS && t<NK_PRESS_MS+NK_HOLD_MS;
    int level=held?NK_START_LEVEL:!NK_START_LEVEL;
    int previous=nk_readpin(NK_START_PIN);
    nk_pin(NK_START_PIN,level);
    if(!t || level==previous)return;
    const int pins[]={26,27,30,31,24},ids[]={0,2,10,11,16};
    for(int i=0;i<5;i++)if(NK_START_PIN==pins[i]){
        int enabled=i==0?EX0:i==1?EX1:edges[i].enabled;
        int falling=edges[i].enabled?edges[i].falling:1;
        if(enabled && (!level || !falling))invoke(vectors[ids[i]]?vectors[ids[i]]:nk_ext[i]);
    }
}
int nk_cycle(void){
    if(in_irq)stop("blocking loop in interrupt");
    if(last_loop==sensors->tick)SwitchToFiber(scheduler);
    last_loop=sensors->tick;
    return 1;
}
void nk_spin(void){
    /* Busy-wait code may poll a button and update a display in the same loop.
       Let short arithmetic loops finish, but deliver the next sample to long polls. */
    if(!in_irq && --loop_budget<=0)SwitchToFiber(scheduler);
}
void nk_delay(uint32_t us){
    if(in_irq)return;
    uint64_t until=now_us+us;
    while(now_us<until)SwitchToFiber(scheduler);
}
static void WINAPI firmware(void *unused){
    (void)unused;
    nk_entry();
    returned=1;
    SwitchToFiber(scheduler);
}
void needle_step(const NeedleFrame *frame,NeedleDrive *out){
    sensors=frame;
    loop_budget=2048;
    if(!scheduler){
        scheduler=ConvertThreadToFiber(NULL);
        application=CreateFiber(2<<20,firmware,NULL);
        if(!scheduler||!application)stop("cannot start control task");
        EA=1;
    }
    receive();
    if(frame->tick>0){
        for(int i=0;i<5;i++){now_us+=1000;start_button();dispatch(1000);}
    }else start_button();
    if(!returned)SwitchToFiber(application);
    drive(out);
}
int main(void){
    /* Keep legacy printf/putchar out of the binary controller protocol. */
    _setmode(_fileno(stdin),_O_BINARY);
    FILE *tx=_fdopen(_dup(_fileno(stdout)),"wb");
    if(!tx || !freopen("keil-serial.txt","wb",stdout))return 1;
    _setmode(_fileno(tx),_O_BINARY);
    static NeedleFrame f;
    while(needle_frame(&f)){
        if(ftell(stdout)>=32768 && !freopen("keil-serial.txt","wb",stdout))return 1;
        /* Only the PC adapter consumes an explicitly configured RAM edit.
           Strip the private record before dispatching any application code. */
        if(f.count>0){
            NeedlePort *edit=&f.port[f.count-1];
            if(edit->kind==8 && !strcmp(edit->id,"__nt")){
                --f.count;
                if(edit->n!=2 || !isfinite(edit->data[0]) || edit->data[0]<0 || edit->data[0]>7)return 3;
                nk_debug("_nt_ack",nk_parameter((int)edit->data[0],edit->data[1]));
            }
        }
        NeedleDrive out={0,0,0};needle_step(&f,&out);
        nk_read_watches();write_measures(f.tick);
        fflush(stdout);
        int32_t header[2]={0x31444d43,f.tick};
        if(fwrite(header,1,8,tx)!=8||fwrite(&out,1,24,tx)!=24||fflush(tx))return 2;
    }
    if(application)DeleteFiber(application);
    if(scheduler)ConvertFiberToThread();
    return 0;
}
