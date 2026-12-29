CONTIKI_PROJECT = mqtt-client
all: $(CONTIKI_PROJECT)

CONTIKI = ../../..

include $(CONTIKI)/Makefile.dir-variables
MODULES += $(CONTIKI_NG_APP_LAYER_DIR)/mqtt

include $(CONTIKI)/Makefile.identify-target

MODULES_REL += arch/platform/$(TARGET)

PLATFORMS_ONLY = cc26x0-cc13x0 cc2538dk openmote zoul native simplelink cooja

# Legacy nRF52840 platform (TARGET=nrf52840 BOARD=dongle)
PLATFORMS_ONLY += nrf52840

# Cooja motes: link the math library so that the synthetic temperature
# sensor (arch/platform/cooja/mqtt-client-extensions.c) may use sin()
ifeq ($(TARGET),cooja)
  TARGET_LIBFILES += -lm
endif

include $(CONTIKI)/Makefile.include
