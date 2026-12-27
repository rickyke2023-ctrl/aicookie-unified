#pragma once

#include <stdint.h>
#include "aicookie_board_pins.h"

/*
 * AICookie 320×240 横屏显示接口契约（JD9853 IPS / TN，RGB565 大端）
 * 原生编译须显式二选一：AICOOKIE_LCD_JD9853_IPS=1 或 AICOOKIE_LCD_JD9853_TN=1
 */
#if defined(AICOOKIE_LCD_JD9853_IPS) && defined(AICOOKIE_LCD_JD9853_TN)
#error "AICOOKIE_LCD_JD9853_IPS and AICOOKIE_LCD_JD9853_TN are mutually exclusive"
#endif

typedef struct {
    uint16_t width;
    uint16_t height;
    const char *panel_id;
    uint8_t init_steps;
} aicookie_display_info_t;

void aicookie_display_clear(uint16_t rgb565);
void aicookie_display_rect(int x, int y, int w, int h, uint16_t rgb565);
void aicookie_display_text(int x, int y, const char *utf8_text, uint16_t fg_rgb565);
void aicookie_display_present(void);
