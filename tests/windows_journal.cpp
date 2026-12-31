// Publish one batch larger than the journal. Neither the GUI reader nor the
// witness can observe an intermediate state while poll() holds the mutex.
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include "../windows/storage_updates.hpp"
#include <cstdio>

int wmain(int argc,wchar_t** argv) {
    if (argc!=2) return 1;
    desktop::StorageUpdates writer,witness;
    if (!writer.open(argv[1]) || !witness.open(argv[1])) return 2;
    // Unrelated origins cannot directly match any of the test's frames.
    for (int i=0;i<40;++i)
        writer.publish("+https://example.org:"+std::to_string(9000+i)+"/unrelated");
    const auto end=GetTickCount64()+5000;
    do {
        writer.poll();
        if (witness.poll().missed) {
            std::puts("Independent reader confirmed Windows journal overrun");
            return 0;
        }
        Sleep(5);
    } while (GetTickCount64()<end);
    return 3;
}
