#pragma once

/*
 * AICookie M1 V1.1 板级引脚唯一事实源（契约头文件）
 * 权威来源：AICookie-Go/AICookie-M1-Firmware@3b46158 (game-sdk-v0.2.0, 2026-12-26)
 * 目标平台：ESP32-S3 (chip_id = 0x0009) · 16 MiB Flash · 8 MiB Octal PSRAM · 无触摸 · 无旋钮
 * 注意：禁止套用旧 ST7789 草案引脚；改动本文件须同步更新 board.json 与 kit.json。
 */

#ifdef ESP_PLATFORM
#include "driver/gpio.h"
#define AICOOKIE_GPIO(n) (GPIO_NUM_##n)
#define AICOOKIE_GPIO_NC GPIO_NUM_NC
#else
#define AICOOKIE_GPIO(n) (n)
#define AICOOKIE_GPIO_NC (-1)
#endif

/* 11 键物理输入：侧键 1/2 管音量，电源键由系统保留 */
#define AICOOKIE_KEY_VOLUME_UP    AICOOKIE_GPIO(0)
#define AICOOKIE_KEY_VOLUME_DOWN  AICOOKIE_GPIO(1)
#define AICOOKIE_CHGB_DET         AICOOKIE_GPIO(2)   /* 充电检测 */
#define AICOOKIE_KEY_F1F2         AICOOKIE_GPIO(3)   /* ADC1_CH2 分压，F1/F2 同按 1.5s 退出回 Launcher */
#define AICOOKIE_KEY_F3_B         AICOOKIE_GPIO(4)   /* B / F3 */
#define AICOOKIE_KEY_F4_A         AICOOKIE_GPIO(5)   /* A / F4 */
#define AICOOKIE_KEY_UP           AICOOKIE_GPIO(6)
#define AICOOKIE_KEY_DOWN         AICOOKIE_GPIO(7)
#define AICOOKIE_KEY_LEFT         AICOOKIE_GPIO(8)
#define AICOOKIE_KEY_RIGHT        AICOOKIE_GPIO(9)
#define AICOOKIE_BAT_SENSE        AICOOKIE_GPIO(10)  /* 750 mAh 电池电压采样 ADC1_CH9 */
#define AICOOKIE_KEY_POWER        AICOOKIE_GPIO(45)  /* 开关机电源键，玩法严禁绑定 */
#define AICOOKIE_POWER_LATCH      AICOOKIE_GPIO(46)

/* 2.8 寸级 320x240 SPI 屏（JD9853，RGB565 大端，无 MISO / 无硬复位脚） */
#define AICOOKIE_LCD_WIDTH        320
#define AICOOKIE_LCD_HEIGHT       240
#define AICOOKIE_LCD_SPI_HZ       40000000
#define AICOOKIE_LCD_CS           AICOOKIE_GPIO(11)
#define AICOOKIE_LCD_SCLK         AICOOKIE_GPIO(12)
#define AICOOKIE_LCD_DC           AICOOKIE_GPIO(13)
#define AICOOKIE_LCD_MOSI         AICOOKIE_GPIO(14)
#define AICOOKIE_LCD_MISO         AICOOKIE_GPIO_NC
#define AICOOKIE_LCD_RESET        AICOOKIE_GPIO_NC
#define AICOOKIE_LCD_BACKLIGHT    AICOOKIE_GPIO(43)

/* 音频（ES8311）与 I2C 外设（0x18 Audio / 0x50 EEPROM / 0x0F STK8321 三轴预留） */
#define AICOOKIE_I2S_DIN          AICOOKIE_GPIO(15)
#define AICOOKIE_I2S_MCLK         AICOOKIE_GPIO(16)
#define AICOOKIE_I2S_BCLK         AICOOKIE_GPIO(17)
#define AICOOKIE_I2S_WS           AICOOKIE_GPIO(18)
#define AICOOKIE_I2S_DOUT         AICOOKIE_GPIO(21)
#define AICOOKIE_I2C_SCL          AICOOKIE_GPIO(41)
#define AICOOKIE_I2C_SDA          AICOOKIE_GPIO(42)
#define AICOOKIE_PA_MUTE          AICOOKIE_GPIO(44)

#define AICOOKIE_I2C_ADDR_ES8311  0x18
#define AICOOKIE_I2C_ADDR_EEPROM  0x50
#define AICOOKIE_I2C_ADDR_IMU     0x0F  /* STK8321 三轴加速度计（预留，当前 SDK 未开放） */

/* USB / 预留 TF */
#define AICOOKIE_USB_DM           AICOOKIE_GPIO(19)
#define AICOOKIE_USB_DP           AICOOKIE_GPIO(20)
#define AICOOKIE_SD_CLK           AICOOKIE_GPIO(38)
#define AICOOKIE_SD_CMD           AICOOKIE_GPIO(39)
#define AICOOKIE_SD_D0            AICOOKIE_GPIO(40)

/* 镜像与芯片硬门禁常量 */
#define AICOOKIE_ESP32S3_CHIP_ID  0x0009u
#define AICOOKIE_MAX_APP_BYTES    2621440u  /* 平台硬上限 2.50 MB */
#define AICOOKIE_STARTER_BUDGET   2400000u  /* Starter 保守预算 2.40 MB (decimal) */
