/* Host primitives used by the generated C51/C251 build only. */
#ifndef NEEDLE_KEIL_PORT_H
#define NEEDLE_KEIL_PORT_H
#include <stdint.h>
#include <stddef.h>
#include "vision.h"
#ifdef __cplusplus
extern "C" {
#endif

typedef void (*nk_handler)(void);
typedef union {
    uint8_t byte;
    struct { unsigned char b0:1,b1:1,b2:1,b3:1,b4:1,b5:1,b6:1,b7:1; } bits;
} nk_byte;
extern volatile nk_byte nk_ports[16], nk_sfr[256];
extern volatile uint8_t nk_regs[256];
extern uint32_t system_clock;
extern nk_handler nk_timer[8], nk_ext[8];
extern void (*nk_uart[8])(uint8_t);
extern uint8_t uart_rx_buff[8][8];
void nk_entry(void);
void nk_debug(const char *label,double value);
void nk_irq(int vector,nk_handler handler);
int nk_cycle(void);
void nk_spin(void);
void nk_delay(uint32_t us);
void nk_set_timer(unsigned n,uint32_t us);
void nk_exti(int line,int trigger);
void nk_analog_start(void);
void nk_uart_tx(unsigned n);
extern uint8_t nk_uart_busy[9];
void nk_dma_dest(void *p,size_t bytes);
void nk_dma_start(void);
uint16_t nk_adc(unsigned channel);
void nk_adc_mode(unsigned channel,unsigned shift);
void nk_pin(int pin,int value);
int nk_readpin(int pin);
void nk_pwm(int channel,unsigned hz,int duty);
void nk_duty(int channel,int duty);
void nk_encoder(int channel);
int16_t nk_count(int channel);
void nk_clear(int channel);
uint32_t nk_millis(void);
void nk_iap_init(void);
void nk_iap_read(uint32_t address,void *dst,uint16_t length);
void nk_iap_write(uint32_t address,const void *src,uint16_t length);
void nk_iap_erase(uint32_t address);
extern float seekfree_assistant_parameter[8];
extern float imu660rc_roll,imu660rc_pitch,imu660rc_yaw,imu660rc_quarternion[4];
void nk_collect_ccd(void);
void nk_imu(int device,int part);
void nk_range(unsigned device);
extern uint16_t tsl1401_data[2][128], ccd_data[1500];
extern volatile uint8_t tsl1401_finish_flag, ccd_finish_flag;
extern uint16_t dl1a_distance_mm, dl1b_distance_mm;
extern volatile uint8_t dl1a_finsh_flag, dl1b_finsh_flag;
extern uint8_t pal_image[NK_PAL_H][NK_PAL_W], mt9v03x_image[120][188];
extern volatile uint8_t pal_finish_flag, mt9v03x_finish_flag;
extern int16_t nk_motion[5][9];
#ifdef __cplusplus
}
#endif
#endif
