/* Common board utilities. All state belongs to one run. No host peripheral I/O. */
#ifndef NEEDLE_KEIL_UTILITY_H
#define NEEDLE_KEIL_UTILITY_H
#define ZF_ENABLE 1
#define ZF_DISABLE 0
#define func_abs(v) ((v)<0?-(v):(v))
#define func_limit_ab(v,l,h) ((v)<(l)?(l):((v)>(h)?(h):(v)))
#define func_limit(v,m) func_limit_ab(v,-(m),m)
static inline uint32 func_get_greatest_common_divisor(uint32 a,uint32 b){
    while(b){uint32 t=a%b;a=b;b=t;}
    return a;
}
static inline void func_uint_to_str(char *s,uint32 v){sprintf(s,"%u",(unsigned)v);}
static inline void func_int_to_str(char *s,int32 v){sprintf(s,"%d",(int)v);}
#define func_str_to_int(s) ((int32)strtol((s),NULL,10))
#define func_str_to_uint(s) ((uint32)strtoul((s),NULL,10))
#define func_str_to_float(s) strtof((s),NULL)
#define func_str_to_double(s) strtod((s),NULL)
#define func_str_to_hex(s) ((uint32)strtoul((s),NULL,16))
#define zf_sprintf sprintf

typedef enum { FIFO_SUCCESS, FIFO_RESET_UNDO, FIFO_CLEAR_UNDO, FIFO_BUFFER_NULL,
               FIFO_WRITE_UNDO, FIFO_SPACE_NO_ENOUGH, FIFO_READ_UNDO, FIFO_DATA_NO_ENOUGH } fifo_state_enum;
typedef enum { FIFO_DATA_8BIT, FIFO_DATA_16BIT, FIFO_DATA_32BIT } fifo_data_type_enum;
typedef enum { FIFO_READ_AND_CLEAN, FIFO_READ_ONLY } fifo_operation_enum;
typedef struct {
    uint8 execution;
    fifo_data_type_enum type;
    void *buffer;
    uint32 head,end,siz,max;
} fifo_struct;
static inline fifo_state_enum fifo_clear(fifo_struct *q){
    if(!q || !q->buffer)return FIFO_BUFFER_NULL;
    q->head=q->end=0;q->siz=q->max;
    return FIFO_SUCCESS;
}
static inline fifo_state_enum fifo_init(fifo_struct *q,fifo_data_type_enum t,void *buf,uint32 length){
    if(!q || !buf || !length || (unsigned)t>2)return FIFO_BUFFER_NULL;
    q->type=t;q->max=length;q->buffer=buf;q->execution=0;
    return fifo_clear(q);
}
static inline uint32 fifo_used(fifo_struct *q){return q?q->max-q->siz:0;}
static inline fifo_state_enum fifo_write_buffer(fifo_struct *q,const void *src,uint32 n){
    if(!q || !src || !q->buffer)return FIFO_BUFFER_NULL;
    if(q->siz<n)return FIFO_SPACE_NO_ENOUGH;
    size_t unit=1u<<q->type;
    for(uint32 i=0;i<n;i++){
        memcpy((uint8 *)q->buffer+q->end*unit,(const uint8 *)src+i*unit,unit);
        q->end=(q->end+1)%q->max;
    }
    q->siz-=n;
    return FIFO_SUCCESS;
}
static inline fifo_state_enum fifo_read_buffer(fifo_struct *q,void *dst,uint32 *n,fifo_operation_enum how){
    if(!q || !n || !dst || !q->buffer)return FIFO_BUFFER_NULL;
    uint32 used=fifo_used(q),pos=q->head;
    int partial=*n>used;
    if(partial)*n=used;
    size_t unit=1u<<q->type;
    for(uint32 i=0;i<*n;i++){
        memcpy((uint8 *)dst+i*unit,(uint8 *)q->buffer+pos*unit,unit);
        pos=(pos+1)%q->max;
    }
    if(how==FIFO_READ_AND_CLEAN){q->head=pos;q->siz+=*n;}
    return partial?FIFO_DATA_NO_ENOUGH:FIFO_SUCCESS;
}
#define iap_init nk_iap_init
#define iap_erase_page nk_iap_erase
#define iap_read_buff nk_iap_read
#define iap_write_buff nk_iap_write
static inline uint8 iap_read_byte(uint32 address){
    uint8 b;
    nk_iap_read(address,&b,1);
    return b;
}
static inline void iap_write_byte(uint32 address,uint8 b){nk_iap_write(address,&b,1);}

#define RGB565_WHITE 0xffff
#define RGB565_BLACK 0
#define RGB565_RED 0xf800
#define RGB565_BLUE 0x001f
#define RGB565_GREEN 0x07e0
#define RGB565_YELLOW 0xffe0
#define RGB565_CYAN 0x07ff
#define RGB565_PURPLE 0xf81f
static inline void nk_display_init(void){}
static inline void nk_display_write(int x,...){(void)x;}

#define DEBUG_UART_INDEX 0
#define DEBUG_UART_BAUDRATE 115200
#define DEBUG_UART_TX_PIN 25
#define DEBUG_UART_RX_PIN 24
typedef int uart_pin_enum;
static inline void uart_init(int port,uint32 baud,int tx,int rx){
    (void)port;(void)baud;(void)tx;(void)rx;
}
static inline void uart_rx_interrupt(int port,int enable){(void)port;(void)enable;}
static inline uint8 uart_query_byte(int port,uint8 *b){(void)port;(void)b;return 0;}
static inline uint32 nk_debug_read(uint8 *dst,uint32 n){(void)dst;(void)n;return 0;}
static inline uint32 nk_debug_send(const void *src,uint32 n){return n-(uint32)fwrite(src,1,n,stdout);}
static inline uint32 nk_debug_text(const void *s){return fputs((const char*)s,stdout)<0;}
static inline uint32 nk_debug_byte(uint8 value){return fputc(value,stdout)==EOF;}
#define debug_send_buffer nk_debug_send
#define debug_read_buffer nk_debug_read
#define wireless_uart_init() 0
#define wireless_uart_read_buffer nk_debug_read
#define wireless_uart_send_buffer nk_debug_send
#define wireless_uart_send_string nk_debug_text
#define wireless_uart_send_byte nk_debug_byte
#define ble6a20_init() 0
#define ble6a20_read_buffer nk_debug_read
#define ble6a20_send_buffer nk_debug_send
#define ble6a20_send_string nk_debug_text
#define ble6a20_send_byte nk_debug_byte
#define SEEKFREE_ASSISTANT_SET_PARAMETR_COUNT 8
static inline void seekfree_assistant_init(void){}
static inline void seekfree_assistant_data_analysis(void){}
#endif
