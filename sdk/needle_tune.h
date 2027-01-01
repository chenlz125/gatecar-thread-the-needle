/* NT1 reference codec. Integrate on an isolated bench with propulsion disabled.
 * The application owns a RAM parameter, a physical interlock and a fresh epoch.
 * No I/O, motors, persistent storage, allocation or background actions here.
 * Use the main loop, an exclusive RX buffer and a 161-byte TX buffer.
 * Copyright (C) 2027 GateCar Thread the Needle contributors. GPL-3.0-only.
 */
#ifndef NEEDLE_NT1_H
#define NEEDLE_NT1_H
#include <string.h>
#define NT1_CAPACITY 161
typedef struct nt1_parameter {
    const char *board;
    const char *key;
    unsigned long epoch;
    long min_raw, max_raw, step, scale;
    long value;
} nt1_parameter;

static int nt1_identifier(const char *p){
    int i=0;
    if(!p||!*p)return 0;
    for(;*p;++p,++i){
        if(i>=16)return 0;
        if((*p>='A'&&*p<='Z')||(*p>='a'&&*p<='z'))continue;
        if(i>0&&(*p=='_'||(*p>='0'&&*p<='9')))continue;
        return 0;
    }
    return 1;
}
static int nt1_valid(const nt1_parameter *p){
    if(!p||!nt1_identifier(p->board)||!nt1_identifier(p->key))return 0;
    if(p->min_raw< -1000000L||p->max_raw>1000000L||p->min_raw>=p->max_raw||
       p->step<1||p->step>1000000L||p->step>p->max_raw-p->min_raw)return 0;
    if(p->scale!=1&&p->scale!=10&&p->scale!=100&&p->scale!=1000&&p->scale!=10000)return 0;
    return p->value>=p->min_raw&&p->value<=p->max_raw&&(p->value-p->min_raw)%p->step==0;
}
static unsigned int nt1_crc(const char *text){
    unsigned int c=65535u;
    int i;
    while(*text){
        c^=(unsigned int)(unsigned char)*text++<<8;
        for(i=0;i<8;++i)c=((c<<1)^((c&0x8000u)?0x1021u:0u))&0xffffu;
    }
    return c;
}
static char *nt1_hex(char *s,unsigned long x,int width){
    const char *h="0123456789ABCDEF";
    while(width>0){--width;*s++=h[(x>>(4*width))&15u];}
    *s=0;
    return s;
}
static char *nt1_num(char *s,long v){
    long d=1000000L;
    *s++=',';
    if(v<0){*s++='-';v=-v;}
    while(v<d&&d>1)d/=10;
    while(d){*s++=(char)('0'+v/d);v%=d;d/=10;}
    *s=0;
    return s;
}
static char *nt1_head(const nt1_parameter *p,char *out,const char *kind){
    strcpy(out,"NT1,");strcat(out,kind);strcat(out,",");strcat(out,p->board);strcat(out,",");
    nt1_hex(out+strlen(out),p->epoch,8);
    strcat(out,",");strcat(out,p->key);
    return out+strlen(out);
}
static int nt1_end(char *out,char *s){
    unsigned int c=nt1_crc(out);
    *s++='*';
    s=nt1_hex(s,c,4);
    *s++='\n';*s=0;
    return (int)(s-out);
}
/* Only advertise when the board's local interlock is active. */
static int nt1_ready(const nt1_parameter *p,char out[NT1_CAPACITY]){
    char *s;
    if(!nt1_valid(p)||!out)return 0;
    s=nt1_head(p,out,"READY");
    s=nt1_num(s,p->min_raw);s=nt1_num(s,p->max_raw);
    s=nt1_num(s,p->step);s=nt1_num(s,p->scale);s=nt1_num(s,p->value);
    return nt1_end(out,s);
}
static int nt1_decimal(const char *s,long *v){
    int negative=0;
    long r=0;
    if(*s=='-'){negative=1;++s;}
    if(!*s||(*s=='0'&&(negative||s[1])))return 0;
    while(*s){
        if(*s<'0'||*s>'9')return 0;
        r=r*10+(*s++-'0');
        if(r>1000000L)return 0;
    }
    *v=negative?-r:r;
    return 1;
}
/* Consumes one complete line IN PLACE. Return 0 on every rejected request.
 * On success send the ACK, then generate a separate READY from the actual RAM
 * value. Never call this from an interrupt or map it to an actuator register. */
static int nt1_receive(nt1_parameter *p,int bench_enabled,char *rx,unsigned int n,char out[NT1_CAPACITY]){
    char check[9],*token,*value,*s;
    unsigned int i,len;
    long next;
    if(!bench_enabled||!nt1_valid(p)||!rx||!out||n<8||n>=NT1_CAPACITY)return 0;
    if(rx[n-1]=='\n')--n;
    if(rx[n-1]=='\r')--n;
    if(n<6||rx[n-5]!='*')return 0;
    for(i=0;i<n;++i)if(rx[i]<' '||rx[i]>'~')return 0;
    rx[n-5]=0;
    nt1_hex(check,nt1_crc(rx),4);
    if(memcmp(rx+n-4,check,4)!=0)return 0;
    s=nt1_head(p,out,"SET");
    len=(unsigned int)(s-out);
    if(strlen(rx)<=len+10u||memcmp(rx,out,len)!=0||rx[len]!=',')return 0;
    token=rx+len+1;
    for(i=0;i<8;++i)if(!((token[i]>='0'&&token[i]<='9')||(token[i]>='A'&&token[i]<='F')))return 0;
    if(token[8]!=',')return 0;
    token[8]=0;
    nt1_num(out,p->value);
    len=(unsigned int)strlen(out+1);
    if(strncmp(token+9,out+1,len)!=0||token[9+len]!=',')return 0;
    value=token+10+len;
    if(!nt1_decimal(value,&next)||next==p->value||next<p->min_raw||next>p->max_raw||
       (next-p->min_raw)%p->step!=0)return 0;
    nt1_head(p,out,"ACK");strcat(out,",");strcat(out,token);
    p->value=next;
    p->epoch=(p->epoch+1UL)&0xffffffffUL;
    s=nt1_num(out+strlen(out),p->value);
    return nt1_end(out,s);
}
#endif
