.PHONY: all check
all: rdk-lcd35f rdk-touch35f

rdk-lcd35f: rdk-lcd35f.c
	$(CC) -Wall -Wextra -O2 -o $@ $< $$(pkg-config --cflags --libs libgpiod pixman-1 x11) -l:libXdamage.so.1 -l:libXfixes.so.3

rdk-touch35f: rdk-touch35f.c
	$(CC) -Wall -Wextra -O2 -o $@ $< -lX11 -l:libXtst.so.6

test-touch: test-touch.c rdk-touch35f.c
	$(CC) -Wall -Wextra -O2 -o $@ $< -lX11 -l:libXtst.so.6

check: test-touch
	./test-touch
