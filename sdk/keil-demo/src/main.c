/* Demonstration of a portable application built against common board library calls.
   Select a target, then use the studio's sensor panel to change the input. */
#include "zf_common_headfile.h"
#include "drive.h"

#define COIL_LEFT   ADC_CH0_P10
#define COIL_RIGHT  ADC_CH1_P11
#define MOTOR_PWM   PWMA_CH1P_P60
#define FAN_PWM     PWMB_CH3_P33
#define SERVO_PWM   PWMB_CH1_P74

static volatile uint8 pending;
static uint8 xdata light_level;
/* Optional simulator parameter. The initial duty still comes from the target. */
static volatile uint16 cruise_duty = CRUISE_DUTY;

static void control_tick(void)
{
    pending = 1;
}

void main(void)
{
    uint16 left, right;
    clock_init(SYSTEM_CLOCK_30M);
    adc_init(COIL_LEFT, ADC_12BIT);
    adc_init(COIL_RIGHT, ADC_12BIT);
    pwm_init(MOTOR_PWM, 17000, 0);
    pwm_init(SERVO_PWM, 50, 750);
    pwm_init(FAN_PWM, 17000, 0);
    tim0_irq_handler = control_tick;
    pit_ms_init(TIM0_PIT, 5);
    while (1) {
        if (!pending) continue;
        pending = 0;
        left = adc_convert(COIL_LEFT);
        right = adc_mean_filter_convert(COIL_RIGHT, 4);
        if (pal_finish_flag) {
            light_level = pal_image[PAL_H/2][PAL_W/2];
            pal_finish_flag = 0;
        } else if (tsl1401_finish_flag) {
            light_level = (uint8)tsl1401_data[0][64];
            tsl1401_finish_flag = 0;
        }
        pwm_set_duty(SERVO_PWM, servo_pulse(left, right, light_level));
        pwm_set_duty(FAN_PWM, 1000 + light_level);
        pwm_set_duty(MOTOR_PWM, cruise_duty + left / 16);
        printf("ADC=%u,%u light=%u\n",left,right,light_level);
    }
}
