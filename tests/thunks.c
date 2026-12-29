#include <windows.h>
int main(void) {
    FILETIME now = {0};
    GetSystemTimePreciseAsFileTime(&now);
    return now.dwHighDateTime == 0;
}
