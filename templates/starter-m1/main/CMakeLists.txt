idf_component_register(
    SRCS "play.c" "app_main.c" "aicookie_m1_adapter.c"
    INCLUDE_DIRS ".." "../../../firmware/bsp"
    REQUIRES game_sdk esp_driver_i2c esp_timer freertos
)
