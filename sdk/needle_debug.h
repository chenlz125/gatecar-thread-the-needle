/* Optional watch points. On the physical board these do not touch a port or evaluate arguments. */
#ifndef NEEDLE_DEBUG_API_H
#define NEEDLE_DEBUG_API_H
#ifdef NEEDLE_KEIL_PORT_H
#define NEEDLE_VALUE(label, value) nk_debug(#label, (double)(value))
#define NEEDLE_TARGET(x, y) do { \
    nk_debug("targetX",(double)(x)); nk_debug("targetY",(double)(y)); \
    nk_debug("targetW",NK_PAL_W); nk_debug("targetH",NK_PAL_H); \
} while (0)
#else
#define NEEDLE_VALUE(label, value) ((void)0)
#define NEEDLE_TARGET(x, y) ((void)0)
#endif
#endif
