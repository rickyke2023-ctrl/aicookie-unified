#include "../play.h"

#ifdef ESP_PLATFORM
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "esp_timer.h"
#include "aicookie_board_pins.h"
#include "aicookie_display.h"
#include "aicookie_keys.h"

static uint32_t read_mask(bool (*fn)(aicookie_key_t)) {
    uint32_t mask = 0;
    if (fn(AICOOKIE_BTN_UP))    mask |= PLAY_KEY_UP;
    if (fn(AICOOKIE_BTN_DOWN))  mask |= PLAY_KEY_DOWN;
    if (fn(AICOOKIE_BTN_LEFT))  mask |= PLAY_KEY_LEFT;
    if (fn(AICOOKIE_BTN_RIGHT)) mask |= PLAY_KEY_RIGHT;
    if (fn(AICOOKIE_BTN_A))     mask |= PLAY_KEY_A;
    if (fn(AICOOKIE_BTN_B))     mask |= PLAY_KEY_B;
    if (fn(AICOOKIE_BTN_F1))    mask |= PLAY_KEY_F1;
    if (fn(AICOOKIE_BTN_F2))    mask |= PLAY_KEY_F2;
    return mask;
}

void app_main(void) {
    const play_draw_api_t api = {
        .clear = aicookie_display_clear,
        .rect = aicookie_display_rect,
        .text = aicookie_display_text,
    };
    aicookie_keys_init();
    play_init();
    for (;;) {
        aicookie_keys_poll();
        uint32_t now_ms = (uint32_t)(esp_timer_get_time() / 1000LL);
        play_tick(now_ms, read_mask(aicookie_keys_pressed), read_mask(aicookie_keys_down));
        play_render(&api);
        aicookie_display_present();
        vTaskDelay(pdMS_TO_TICKS(33));
    }
}
#endif
