#include "drive.h"
#ifndef COIL_DIVISOR
#error Set COIL_DIVISOR in the selected target
#endif

unsigned int servo_pulse(unsigned int left, unsigned int right, unsigned char brightness)
{
    int correction = ((int)left - (int)right) / COIL_DIVISOR;
    if (correction > 70) correction = 70;
    if (correction < -70) correction = -70;
    return (unsigned int)(750 + correction + (int)brightness / 16);
}
