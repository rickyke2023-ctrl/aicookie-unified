#pragma once

#include <stdbool.h>
#include <stdint.h>

/*
 * AICookie 11 键输入契约（无旋钮）
 * 规则：玩法代码不得绑定 POWER；F1/F2 共用 GPIO3 ADC1_CH2 分压，同按 1.5s 请求返回 Launcher。
 */
typedef enum {
    AICOOKIE_BTN_VOL_UP = 0,
    AICOOKIE_BTN_VOL_DOWN,
    AICOOKIE_BTN_F1,
    AICOOKIE_BTN_F2,
    AICOOKIE_BTN_B,      /* 丝印 B / F3 */
    AICOOKIE_BTN_A,      /* 丝印 A / F4 */
    AICOOKIE_BTN_UP,
    AICOOKIE_BTN_DOWN,
    AICOOKIE_BTN_LEFT,
    AICOOKIE_BTN_RIGHT,
    AICOOKIE_BTN_POWER,  /* 系统保留，玩法禁止绑定 */
    AICOOKIE_BTN_F1F2,   /* 组合键：长按 AICOOKIE_EXIT_HOLD_MS 请求返回 Launcher */
    AICOOKIE_BTN_COUNT
} aicookie_key_t;

#define AICOOKIE_KEY_COMBO_GRACE_US 120000u
#define AICOOKIE_KEY_EXIT_HOLD_MS   1500u

static inline bool aicookie_key_is_direction(aicookie_key_t key) {
    return key >= AICOOKIE_BTN_UP && key <= AICOOKIE_BTN_RIGHT;
}

static inline bool aicookie_key_is_reserved(aicookie_key_t key) {
    return key == AICOOKIE_BTN_POWER || key == AICOOKIE_BTN_VOL_UP || key == AICOOKIE_BTN_VOL_DOWN;
}

/* Host / M1 统一接口签名（具体驱动由 Launcher Game SDK 或 Host Runner 提供） */
bool aicookie_keys_init(void);
void aicookie_keys_poll(void);
bool aicookie_keys_down(aicookie_key_t key);
bool aicookie_keys_pressed(aicookie_key_t key);
uint32_t aicookie_keys_held_ms(aicookie_key_t key);
