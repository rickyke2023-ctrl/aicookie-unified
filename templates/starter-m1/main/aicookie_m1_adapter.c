#ifdef ESP_PLATFORM
#include "aicookie_display.h"
#include "aicookie_keys.h"
#include "game_display.h"
#include "game_keys.h"

static bool map_key(aicookie_key_t key, game_key_t *out) {
    if (!out) return false;
    switch (key) {
        case AICOOKIE_BTN_A:     *out = GAME_KEY_F4;    return true;
        case AICOOKIE_BTN_B:     *out = GAME_KEY_F3;    return true;
        case AICOOKIE_BTN_UP:    *out = GAME_KEY_UP;    return true;
        case AICOOKIE_BTN_DOWN:  *out = GAME_KEY_DOWN;  return true;
        case AICOOKIE_BTN_LEFT:  *out = GAME_KEY_LEFT;  return true;
        case AICOOKIE_BTN_RIGHT: *out = GAME_KEY_RIGHT; return true;
        case AICOOKIE_BTN_F1:    *out = GAME_KEY_F1;    return true;
        case AICOOKIE_BTN_F2:    *out = GAME_KEY_F2;    return true;
        case AICOOKIE_BTN_F1F2:  *out = GAME_KEY_F1F2;  return true;
        case AICOOKIE_BTN_POWER:
        case AICOOKIE_BTN_VOL_UP:
        case AICOOKIE_BTN_VOL_DOWN:
        default:
            return false;
    }
}

void aicookie_display_clear(uint16_t rgb565) {
    game_display_clear(rgb565);
}

void aicookie_display_rect(int x, int y, int w, int h, uint16_t rgb565) {
    game_display_fill_rect(x, y, w, h, rgb565);
}

void aicookie_display_text(int x, int y, const char *utf8_text, uint16_t fg_rgb565) {
    if (!utf8_text) return;
    game_display_text(x, y, utf8_text, fg_rgb565, fg_rgb565);
}

void aicookie_display_present(void) {
    game_display_flush();
}

bool aicookie_keys_init(void) {
    return game_keys_init();
}

void aicookie_keys_poll(void) {
    game_keys_poll();
}

bool aicookie_keys_down(aicookie_key_t key) {
    game_key_t mapped;
    if (!map_key(key, &mapped)) return false;
    return game_keys_down(mapped);
}

bool aicookie_keys_pressed(aicookie_key_t key) {
    game_key_t mapped;
    if (!map_key(key, &mapped)) return false;
    return game_keys_pressed(mapped);
}

uint32_t aicookie_keys_held_ms(aicookie_key_t key) {
    game_key_t mapped;
    if (!map_key(key, &mapped)) return 0u;
    return game_keys_held_ms(mapped);
}
#endif
