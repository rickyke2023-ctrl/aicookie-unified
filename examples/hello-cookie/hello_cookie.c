#include "../../templates/starter-m1/play.h"
#include <stdio.h>

/*
 * Hello Cookie（像素时钟）：
 * 纯 C11 实现，遵循 M1 play.h 契约；所有界面显示字符均已在 aicookie_font_ascii.h 收录。
 */
typedef struct {
    int running;
    int speed_idx;   /* 0->1x, 1->2x, 2->4x */
    int theme_idx;   /* 0->绿底液晶, 1->深空灰, 2->琥珀 */
    uint32_t last_ms;
    uint32_t elapsed_ms;
} cookie_clock_state_t;

static cookie_clock_state_t s_state;
static const uint32_t k_speeds[3] = {1u, 2u, 4u};
static const uint16_t k_bg[3] = {0xB6A6u, 0x1082u, 0x28A0u};
static const uint16_t k_fg[3] = {0x11C2u, 0xFFFFu, 0xFD60u};
static const char *k_theme_names[3] = {"绿底液晶", "深空灰", "琥珀色"};

void play_init(void) {
    s_state.running = 0;
    s_state.speed_idx = 0;
    s_state.theme_idx = 0;
    s_state.last_ms = 0;
    s_state.elapsed_ms = 0;
}

void play_tick(uint32_t now_ms, uint32_t pressed_mask, uint32_t down_mask) {
    (void)down_mask;
    if (s_state.running && now_ms > s_state.last_ms) {
        s_state.elapsed_ms += (now_ms - s_state.last_ms) * k_speeds[s_state.speed_idx];
    }
    s_state.last_ms = now_ms;

    if (pressed_mask & PLAY_KEY_A) {
        s_state.running = !s_state.running;
    }
    if (pressed_mask & PLAY_KEY_B) {
        s_state.running = 0;
        s_state.elapsed_ms = 0;
    }
    if ((pressed_mask & PLAY_KEY_UP) && s_state.speed_idx < 2) {
        s_state.speed_idx++;
    }
    if ((pressed_mask & PLAY_KEY_DOWN) && s_state.speed_idx > 0) {
        s_state.speed_idx--;
    }
    if (pressed_mask & PLAY_KEY_RIGHT) {
        s_state.theme_idx = (s_state.theme_idx + 1) % 3;
    }
    if (pressed_mask & PLAY_KEY_LEFT) {
        s_state.theme_idx = (s_state.theme_idx + 2) % 3;
    }
}

void play_render(const play_draw_api_t *api) {
    char clock_buf[32];
    char meta_buf[48];
    uint32_t total_sec = s_state.elapsed_ms / 1000u;
    uint32_t mins = (total_sec / 60u) % 100u;
    uint32_t secs = total_sec % 60u;
    uint16_t bg = k_bg[s_state.theme_idx];
    uint16_t fg = k_fg[s_state.theme_idx];

    api->clear(bg);
    api->rect(14, 14, 292, 212, fg);
    api->rect(18, 18, 284, 204, bg);

    api->text(28, 30, "像素时钟", fg);
    api->text(220, 30, s_state.running ? "运行中" : "已暂停", fg);

    snprintf(clock_buf, sizeof(clock_buf), "%02u:%02u", (unsigned)mins, (unsigned)secs);
    api->text(96, 102, clock_buf, fg);

    snprintf(meta_buf, sizeof(meta_buf), "倍速 %ux · 主题 %s", (unsigned)k_speeds[s_state.speed_idx], k_theme_names[s_state.theme_idx]);
    api->text(28, 168, meta_buf, fg);
    api->text(28, 194, "A 开始/暂停  B 重置", fg);
}
