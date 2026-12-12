/* Needle SDK 1.0. Include once in a single C11 or C++17 translation unit.
   Implement needle_step below. Input belongs to the reader until the next step. */
#ifndef NEEDLE_H
#define NEEDLE_H
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
#include <io.h>
#include <fcntl.h>
#endif
enum NeedleKind { N_MAG=1,N_CAMERA,N_PHOTO,N_TOF,N_IMU,N_SONAR,N_ENCODER };
typedef struct NeedlePort {
    int32_t kind,seq,valid,fresh,age_ms,width,height;
    double sample_s,delivery_s;
    char id[193],status[65];
    int32_t n,qn,an,image_n,tiny_n,rgb_n,wave_n;
    double data[128],aux[128];
    int32_t quality[128];
    const uint8_t *image,*tiny,*rgb,*wave;
} NeedlePort;
typedef struct NeedleFrame {
    int32_t tick,count;
    NeedlePort port[32];
} NeedleFrame;
typedef struct NeedleDrive { double speed_m_s,steer_inner_deg,fan; } NeedleDrive;
static const NeedlePort *needle_find(const NeedleFrame *f,const char *id){
    for(int i=0;i<f->count;i++) if(!strcmp(id,f->port[i].id))return &f->port[i];
    return NULL;
}
static inline int needle_accel_only(const NeedlePort *imu){
    return imu && imu->kind==N_IMU && imu->an>0 && imu->aux[0]==2;
}
static inline int32_t needle_legacy_pulses(const NeedlePort *enc){
    return enc&&enc->kind==N_ENCODER&&enc->valid&&enc->fresh&&enc->n>=2?(int32_t)enc->data[1]:0;
}
static inline double needle_legacy_gyro_z(const NeedlePort *imu){
    return imu&&imu->valid&&imu->n>=3&&!needle_accel_only(imu) ? -imu->data[2] : 0.0;
}
static inline const uint8_t *needle_legacy_gray(const NeedlePort *eye){
    return eye&&eye->valid&&eye->tiny_n==4800 ? eye->tiny : NULL; /* No CCD-to-area synthesis */
}
void needle_step(const NeedleFrame *frame,NeedleDrive *out);
#ifndef NEEDLE_NO_MAIN
static int needle_read(void* ptr,size_t length){
    return length==0||fread(ptr,1,length,stdin)==length;
}
static int needle_frame(NeedleFrame *f){
    static uint8_t arena[1200000];
    int32_t head[3];size_t used=0;
    if(!needle_read(head,sizeof head)||head[0]!=0x31464d4e||head[2]<0||head[2]>32)return 0;
    f->tick=head[1];f->count=head[2];
    for(int i=0;i<f->count;i++){
        NeedlePort *p=&f->port[i];int32_t h[8],n[7];
        if(!needle_read(h,sizeof h)||h[1]<1||h[1]>192||h[7]<0||h[7]>64)return 0;
        p->kind=h[0];p->seq=h[2];p->valid=h[3]&1;p->fresh=(h[3]>>1)&1;
        p->age_ms=h[4];p->width=h[5];p->height=h[6];
        if(!needle_read(&p->sample_s,8)||!needle_read(&p->delivery_s,8)||!needle_read(n,sizeof n))return 0;
        for(int j=0;j<7;j++)if(n[j]<0||n[j]>(j<3?128:500000))return 0;
        if(!needle_read(p->id,h[1])||!needle_read(p->status,h[7]))return 0;
        p->id[h[1]]=0;p->status[h[7]]=0;
        p->n=n[0];p->qn=n[1];p->an=n[2];p->image_n=n[3];p->tiny_n=n[4];p->rgb_n=n[5];p->wave_n=n[6];
        if(!needle_read(p->data,n[0]*8)||!needle_read(p->quality,n[1]*4)||!needle_read(p->aux,n[2]*8))return 0;
        size_t bytes=n[3]+n[4]+n[5]+n[6];
        if(used+bytes>sizeof arena||!needle_read(arena+used,bytes))return 0;
        p->image=arena+used;p->tiny=p->image+n[3];p->rgb=p->tiny+n[4];p->wave=p->rgb+n[5];
        used+=bytes;
    }
    return 1;
}
int main(void){
#ifdef _WIN32
    _setmode(_fileno(stdin),_O_BINARY);_setmode(_fileno(stdout),_O_BINARY);
#endif
    static NeedleFrame f;
    while(needle_frame(&f)){
        NeedleDrive out={0,0,0};needle_step(&f,&out);
        int32_t header[2]={0x31444d43,f.tick};
        if(fwrite(header,1,8,stdout)!=8||fwrite(&out,1,24,stdout)!=24||fflush(stdout))return 2;
    }
    return 0;
}
#endif
#endif
