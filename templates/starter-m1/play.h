#pragma once

#include <stdbool.h>
#include <stdint.h>

/*
 * AICookie Starter M1 玩法统一接口契约（Host 与真机同源）
 * 分辨率 320x240，无触摸，仅 8 个玩法按键（电源键与音量键由系统保留）。
 */
#define PLAY_SCREEN_W 320
#define PLAY_SCREEN_H 240

typedef enum {
    PLAY_KEY_NONE  = 0,
    PLAY_KEY_UP    = 1 << 0,
    PLAY_KEY_DOWN  = 1 << 1,
    PLAY_KEY_LEFT  = 1 << 2,
    PLAY_KEY_RIGHT = 1 << 3,
    PLAY_KEY_A     = 1 << 4,
    PLAY_KEY_B     = 1 << 5,
    PLAY_KEY_F1    = 1 << 6,
    PLAY_KEY_F2    = 1 << 7,
} play_key_mask_t;

typedef struct {
    void (*clear)(uint16_t color_rgb565);
    void (*rect)(int x, int y, int w, int h, uint16_t color_rgb565);
    void (*text)(int x, int y, const char *utf8, uint16_t color_rgb565);
} play_draw_api_t;

void play_init(void);
void play_tick(uint32_t now_ms, uint32_t pressed_mask, uint32_t down_mask);
void play_render(const play_draw_api_t *api);
