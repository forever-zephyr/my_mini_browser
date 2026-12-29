#include <stdio.h>
#include <hb.h>
int main(void) {
    hb_buffer_t *buf = hb_buffer_create();
    hb_buffer_add_utf8(buf, "Hello", -1, 0, -1);
    printf("HarfBuzz %s\n", hb_version_string());
    int ok = hb_buffer_get_length(buf) == 5;
    hb_buffer_destroy(buf);
    return ok ? 0 : 1;
}
