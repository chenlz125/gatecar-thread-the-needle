/* Independent software-in-the-loop bindings for common STC driver calls.
   No vendor object code, MCU startup files or proprietary headers are linked. */
#ifndef NEEDLE_SEEKFREE_H
#define NEEDLE_SEEKFREE_H
#include "stc.h"
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include <math.h>

typedef uint8_t uint8;
typedef int8_t int8;
typedef uint16_t uint16;
typedef int16_t int16;
typedef uint32_t uint32;
typedef int32_t int32;
typedef uint64_t uint64;
typedef int64_t int64;
typedef volatile uint8 vuint8;
typedef volatile uint16 vuint16;
typedef volatile uint32 vuint32;
typedef volatile int8 vint8;
typedef volatile int16 vint16;
typedef volatile int32 vint32;
typedef int adc_channel_enum, adc_resolution_enum, adc_speed_enum, gpio_pin_enum;
typedef int gpio_dir_enum, gpio_level_enum, gpio_mode_enum, pwm_channel_enum;
typedef int pit_index_enum, encoder_channel_enum, encoder_index_enum, uart_index_enum;
typedef int system_clock_enum, interrupt_index_enum, interrupt_priority_enum;
typedef int gpio_pin, PWMCH_enum, ADCCH_enum, TIM_enum;
#include "utility.h"
#define ZF_TRUE 1
#define ZF_FALSE 0
#define ENABLE 1
#define DISABLE 0
#define PWM_DUTY_MAX 10000
#define GPIO_HIGH 1
#define GPIO_LOW 0
#define GPO 1
#define GPI 0
#define GPO_PUSH_PULL 1
#define GPO_OPEN_DTAIN 2
#define GPO_OPEN_DRAIN 2
#define GPI_IMPEDANCE 0
#define GPI_PULL_UP 1
#define GPI_PULL_DOWN 2
#define GPI_FLOATING_IN 0
#define ADC_12BIT 0
#define ADC_11BIT 1
#define ADC_10BIT 2
#define ADC_9BIT 3
#define ADC_8BIT 4
#define ADC_12bit ADC_12BIT
#define ADC_10bit ADC_10BIT
#define ADC_8bit ADC_8BIT
static inline void clock_init(uint32 hz){if(hz)system_clock=hz;}
static inline void board_init(void){EA=1;}
static inline void debug_init(void){}
static inline void gpio_init(int pin,int dir,int level,int mode){(void)dir;(void)mode;nk_pin(pin,level);}
#ifdef NK_LEGACY_ZF
static inline int nk_legacy_pin(int pin){return (pin>>4)*8+(pin&7);}
#ifndef NK_APP_GPIO_SET_LEVEL
#define gpio_set_level(p,v) nk_pin(nk_legacy_pin(p),v)
#endif
#ifndef NK_APP_GPIO_GET_LEVEL
#define gpio_get_level(p) nk_readpin(nk_legacy_pin(p))
#endif
#define wireless_module_uart_handler nk_uart[4]
#else
#define gpio_set_level nk_pin
#define gpio_get_level nk_readpin
#endif
#define gpio_set gpio_set_level
#define gpio_get gpio_get_level
#define gpio_high(p) nk_pin((p),1)
#define gpio_low(p) nk_pin((p),0)
static inline void gpio_toggle_level(int pin){nk_pin(pin,!nk_readpin(pin));}
#define gpio_toggle gpio_toggle_level
#define system_delay_ms(ms) nk_delay((uint32)(ms)*1000u)
#define system_delay_us(us) nk_delay((uint32)(us))
#define delay_ms(ms) system_delay_ms(ms)
#define delay_us(us) system_delay_us(us)
#define system_get_ms nk_millis
#define systick_ms nk_millis
#ifdef NK_LEGACY_ZF
typedef int ADCN_enum,ADCRES_enum,ADC_SPEED_enum,TIMN_enum,CTIMN_enum,PIN_enum,GPIOMODE_enum,PULL_enum;
enum {NOPULL,PULLUP};
enum {GPIO,GPO_PP,GPI_OD=3};
#define ADC_POWR 15
#define sys_clk system_clock
#define busy nk_uart_busy
#define UART1_GET_TX_FLAG TI
#define UART1_GET_RX_FLAG RI
#define UART1_CLEAR_RX_FLAG (RI=0)
#define UART1_CLEAR_TX_FLAG (TI=0)
#define EnableGlobalIRQ() (EA=1)
#define DisableGlobalIRQ() (EA=0)
#define NVIC_SetPriority interrupt_set_priority
#define pwm_freq nk_pwm
#define ctimer_count_init nk_encoder
#define ctimer_count_read nk_count
#define ctimer_count_clean nk_clear
#define pit_timer_ms(n,ms) pit_ms_init(n,ms)
static inline void gpio_mode(int pin,int mode){(void)pin;(void)mode;}
static inline void gpio_pull_set(int pin,int pull){nk_pin(nk_legacy_pin(pin),pull);}
static inline void delay_init(void){}
static inline void adc_init(int ch,int speed){(void)speed;nk_adc_mode(ch,0);}
static inline uint16 adc_once(int ch,int resolution){
    nk_adc_mode(ch,resolution);
    return nk_adc(ch);
}
#else
#define adc_init(ch,res) nk_adc_mode((ch),(res))
#define adc_once(ch,...) nk_adc(ch)
#endif
#define adc_convert nk_adc
static inline uint16 adc_mean_filter_convert(int ch,int count){
    return count>0?nk_adc(ch):0; /* One held observation per acquisition step. */
}
#define adc_mean_filter(ch,n,...) adc_mean_filter_convert(ch,n)
#define pwm_init nk_pwm
#define pwm_set_freq nk_pwm
#define pwm_set_duty nk_duty
#define pwm_duty nk_duty
#define pit_ms_init(n,ms) nk_set_timer((n),(uint32)((ms)*1000.0))
#define pit_us_init(n,us) nk_set_timer((n),(uint32)(us))
#define pit_init(n,ticks) nk_set_timer((n),(uint32)((ticks)*(1000000.0/system_clock)))
#define pit_enable(n) nk_set_timer((n),UINT32_MAX)
#define pit_disable(n) nk_set_timer((n),0)
#define pit_ms(n,ms) pit_ms_init(n,ms)
#define pit_us(n,us) pit_us_init(n,us)
#define interrupt_global_enable(...) (EA=1)
#define interrupt_global_disable(...) (EA=0)
#define enable_irq() (EA=1)
#define disable_irq() (EA=0)
static inline void interrupt_set_priority(int channel,int level){(void)channel;(void)level;}
typedef int exti_pin_enum,exti_trigger_enum;
enum { INT0_P32, INT1_P33, INT2_P36, INT3_P37, INT4_P30 };
enum { EXTI_TRIGGER_BOTH, EXTI_TRIGGER_FALLING };
#define exti_init nk_exti
static inline void exti_enable(int n){nk_exti(n,2);}
static inline void exti_disable(int n){nk_exti(n,-1);}
static inline void exti_all_close(void){for(int i=0;i<5;i++)exti_disable(i);}
static inline void encoder_dir_init(int ch,int dir,int pulse){(void)dir;(void)pulse;nk_encoder(ch);}
#define encoder_quad_init encoder_dir_init
#define encoder_get_count nk_count
#define encoder_clear_count nk_clear
#define TSL1401_AD_RESOLUTION ADC_8BIT
#define TSL1401_DATA_LEN 128
#define tsl1401_init() ((void)0)
#define tsl1401_collect_pit_handler nk_collect_ccd
#define tsl1401_collect nk_collect_ccd
#define ccd_init() ((void)0)
#define ccd_collect nk_collect_ccd
#define dl1a_init() 0
#define dl1b_init() 0
#define dl1a_get_distance() nk_range(0)
#define dl1b_get_distance() nk_range(1)
#define dl1a_finish_flag dl1a_finsh_flag
#define dl1b_finish_flag dl1b_finsh_flag
#define MT9V03X_W 188
#define MT9V03X_H 120
#define mt9v03x_init(...) 0
#ifndef PAL_WIDTH
#define PAL_WIDTH NK_PAL_W
#endif
#ifndef PAL_HEIGHT
#define PAL_HEIGHT NK_PAL_H
#endif
#ifndef PAL_W
#define PAL_W PAL_WIDTH
#endif
#ifndef PAL_H
#define PAL_H PAL_HEIGHT
#endif
#define pal_init(...) 0
#define camera_init(...) 0
#define PAL_Image pal_image
#define camera_image pal_image
#define camera_finish_flag pal_finish_flag
#define PAL_Finish_Flag pal_finish_flag
#define IMU660RC_QUARTERNION_120HZ 120
#define IMU660RC_QUARTERNION_60HZ 60
#define IMU660RC_QUARTERNION_30HZ 30
#define IMU660RC_QUARTERNION_15HZ 15
#define IMU660RC_QUARTERNION_240HZ 240
#define IMU660RC_QUARTERNION_480HZ 480
/* Refreshed at the sensor delivery boundary. */
static inline void imu660rc_get_quarternion(void){}
static inline void imu660rc_callback(void){nk_imu(4,0);nk_imu(4,1);}
#define SOFT_SPI_PIN_NULL (-1)
typedef struct { unsigned char gain; } soft_spi_info_struct;
static inline void soft_spi_init(soft_spi_info_struct *s,int m,int t,int ck,int mo,int mi,int cs){
    (void)m;(void)t;(void)ck;(void)mo;(void)mi;(void)cs;s->gain=0;
}
static inline void soft_spi_write_8bit_register(soft_spi_info_struct *s,int addr,int value){
    if(addr==0x40)s->gain=(uint8)value;
}
/* Output-only debug peripherals have no connection to the control transport. */
static inline void uart_rx_start_buff(int n){(void)n;}
static inline void uart_write_byte(int n,uint8 b){(void)n;fputc(b,stdout);}
static inline void uart_write_buffer(int n,const void *buf,uint32 len){(void)n;fwrite(buf,1,len,stdout);}
static inline void uart_write_string(int n,const char *s){(void)n;fputs(s,stdout);}
#define seekfree_assistant_interface_init(...) ((void)0)
#define seekfree_assistant_camera_information_config(...) ((void)0)
#define seekfree_assistant_camera_boundary_config(...) ((void)0)
#define seekfree_assistant_camera_send(...) ((void)0)
#define seekfree_assistant_oscilloscope_send(...) ((void)0)
#endif
