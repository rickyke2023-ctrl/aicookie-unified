#include "../play.h"
#include <stdio.h>

/* 极简 Starter M1 玩法基线（全部显示字符须在字库表内） */
static int s_x = 120;
static int s_y = 100;
static int s_hits = 0;

void play_init(void) {
    s_x = 120;
    s_y = 100;
    s_hits = 0;
}

void play_tick(uint32_t now_ms, uint32_t pressed_mask, uint32_t down_mask) {
    (void)now_ms;
    (void)down_mask;
    if (pressed_mask & PLAY_KEY_LEFT)  s_x -= 8;
    if (pressed_mask & PLAY_KEY_RIGHT) s_x += 8;
    if (pressed_mask & PLAY_KEY_UP)    s_y -= 8;
    if (pressed_mask & PLAY_KEY_DOWN)  s_y += 8;
    if (pressed_mask & PLAY_KEY_A)     s_hits++;
    if (pressed_mask & PLAY_KEY_B)     play_init();

    if (s_x < 0) s_x = 0;
    if (s_x > PLAY_SCREEN_W - 24) s_x = PLAY_SCREEN_W - 24;
    if (s_y < 24) s_y = 24;
    if (s_y > PLAY_SCREEN_H - 24) s_y = PLAY_SCREEN_H - 24;
}

void play_render(const play_draw_api_t *api) {
    char buf[32];
    api->clear(0x1082u);
    api->text(12, 8, "AICookie Starter", 0xFFFFu);
    api->rect(s_x, s_y, 24, 24, 0x07E0u);
    snprintf(buf, sizeof(buf), "COUNT %d", s_hits);
    api->text(12, 214, buf, 0xFFE0u);
}
