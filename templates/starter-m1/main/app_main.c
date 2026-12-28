#include "../play.h"

#ifdef ESP_PLATFORM
#include <stdint.h>
#include "driver/i2c_master.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "aicookie_board_pins.h"
#include "aicookie_display.h"
#include "aicookie_keys.h"
#include "board_pins.h"
#include "game_display.h"
#include "game_keys.h"
#include "launcher_battery.h"
#include "launcher_boot.h"
#include "launcher_config.h"
#include "launcher_eeprom.h"
#include "launcher_lcd.h"

_Static_assert(BOARD_LCD_BACKLIGHT == 43 && BOARD_KEY_POWER == 45 &&
               BOARD_KEY_F1F2 == 3 && BOARD_KEY_F4 == 5, "M1 V1.1 only");
_Static_assert(PLAY_SCREEN_W == GAME_LCD_WIDTH && PLAY_SCREEN_H == GAME_LCD_HEIGHT, "LCD geometry");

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

static void run_play(void) {
    uint8_t boot_index = 0;
    uint8_t failures = 0;
    if (launcher_eeprom_boot_get(&boot_index, &failures) && boot_index) {
        if (failures >= LAUNCHER_BOOT_MAX_FAIL ||
            launcher_eeprom_boot_fail_inc() == UINT8_MAX) {
            return;
        }
    }
    if (!launcher_lcd_init()) return;
    launcher_battery_init();
    if (!aicookie_keys_init()) return;
    aicookie_keys_poll();
    if (!game_keys_adc_ready() || game_display_init() != 0) return;

    const play_draw_api_t api = {
        .clear = aicookie_display_clear,
        .rect = aicookie_display_rect,
        .text = aicookie_display_text,
    };

    play_init();
    play_render(&api);
    aicookie_display_present();
    if (!launcher_lcd_display_on()) return;
    launcher_boot_confirm_running();

    for (;;) {
        aicookie_keys_poll();
        if (aicookie_keys_held_ms(AICOOKIE_BTN_F1F2) >= AICOOKIE_KEY_EXIT_HOLD_MS) {
            return;
        }
        uint32_t now_ms = (uint32_t)(esp_timer_get_time() / 1000LL);
        play_tick(now_ms, read_mask(aicookie_keys_pressed), read_mask(aicookie_keys_down));
        play_render(&api);
        aicookie_display_present();
        vTaskDelay(pdMS_TO_TICKS(33));
    }
}

void app_main(void) {
    const i2c_master_bus_config_t cfg = {
        .i2c_port = I2C_NUM_0,
        .sda_io_num = BOARD_I2C_SDA,
        .scl_io_num = BOARD_I2C_SCL,
        .clk_source = I2C_CLK_SRC_DEFAULT,
        .glitch_ignore_cnt = 7,
    };
    i2c_master_bus_handle_t bus = NULL;
    if (i2c_new_master_bus(&cfg, &bus) == ESP_OK && launcher_eeprom_init(bus)) {
        run_play();
    }
    launcher_boot_exit_to_launcher();
}
#endif
