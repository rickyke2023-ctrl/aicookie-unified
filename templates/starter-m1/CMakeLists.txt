cmake_minimum_required(VERSION 3.16)

if(NOT DEFINED AICOOKIE_PROFILE)
    set(AICOOKIE_PROFILE "m1-121-ips")
endif()

if(AICOOKIE_PROFILE STREQUAL "m1-121-ips" OR AICOOKIE_PROFILE STREQUAL "m1-120-ips")
    add_compile_definitions(AICOOKIE_LCD_JD9853_IPS=1)
elseif(AICOOKIE_PROFILE STREQUAL "m1-120-tn" OR AICOOKIE_PROFILE STREQUAL "m1-110-tn")
    add_compile_definitions(AICOOKIE_LCD_JD9853_TN=1)
else()
    message(FATAL_ERROR "Unsupported AICOOKIE_PROFILE: ${AICOOKIE_PROFILE}")
endif()

list(APPEND EXTRA_COMPONENT_DIRS "${CMAKE_CURRENT_LIST_DIR}/../../firmware/components")

include($ENV{IDF_PATH}/tools/cmake/project.cmake)
project(aicookie_starter_m1)
