#include "needle.h"
static int clip_i(int x,int a,int b){return x<a?a:x>b?b:x;}
static int get_i(const NeedleFrame *f,const char *key,int i,int other){
    const NeedlePort *z=needle_find(f,key);
    return z&&z->valid&&z->age_ms<250&&i<z->n&&!needle_accel_only(z)?(int)z->data[i]:other;
}
void needle_step(const NeedleFrame *f,NeedleDrive *out){
    if(f->tick<16){out->fan=.25;return;}
    const NeedlePort *eye=needle_find(f,"eye");
    int speed=eye&&eye->valid?340:165,steer=0;
    if(eye&&eye->valid&&eye->image_n>0){
        int w=eye->width,origin=(eye->height/2)*w+w/2,span=w/14,a=0,b=0;
        for(int i=0;i<span;i++){
            a+=eye->image[origin-span+i]>=160;
            b+=eye->image[origin+i]>=160;
        }
        if((a+b)*4>span){steer=b>a?21000:-21000;speed=190;}
    }
    steer+=clip_i(2*(get_i(f,"coilL",0,0)-get_i(f,"coilR",0,0)),-1700,1700)-43*get_i(f,"imu",2,0);
    const NeedlePort *tof=needle_find(f,"tof");
    int nearest=9999;
    if(tof&&tof->valid&&tof->width>0){
        int n=tof->width;
        for(int i=0;i<tof->qn;i++)if(!tof->quality[i]&&(i/n)*2<n&&abs(2*(i%n)+1-n)<=1&&(int)tof->data[i]<nearest)nearest=(int)tof->data[i];
    }
    if(nearest<210)speed-=50;
    if(get_i(f,"echoL",0,9999)<205||get_i(f,"echoR",0,9999)<205)speed-=37;
    char key[4]="ir1";
    for(int j=1;j<=6;j++){key[2]=(char)('0'+j);if(get_i(f,key,0,0)>750){speed-=60;break;}}
    if(get_i(f,"rearL",3,0)+get_i(f,"rearR",3,0)>48)speed-=30;
    out->speed_m_s=(speed>0?speed:0)/1000.0;out->steer_inner_deg=clip_i(steer,-30000,30000)/1000.0;out->fan=.50;
}
