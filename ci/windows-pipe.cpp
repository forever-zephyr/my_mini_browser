#include <cstdio>
#include <cstdlib>
#include <cstring>
#include "pipe-wait.inc"

extern "C" bool verifyPipeWait() {
    return checkPipeWait();
}
