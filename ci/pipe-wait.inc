// Real MiniBlink data pipes, executed after the Blink runner is initialized.
// Cover a read wait registered after EOF, plus a reader which is already
// waiting when a different thread appends the final bytes and closes.
#include "mojo/public/c/system/data_pipe.h"
#include "mojo/public/cpp/system/wait.h"
#include <chrono>
#include <thread>

namespace {
bool checkPipeWait() {
    for (bool delayed:{false,true}) {
        MojoHandle producer{},consumer{};
        MojoCreateDataPipeOptions options{sizeof(options),0,1,4096};
        if (MojoCreateDataPipe(&options,&producer,&consumer)!=MOJO_RESULT_OK) return false;
        auto produce=[=] {
            uint32_t length=3;
            if (delayed) std::this_thread::sleep_for(std::chrono::milliseconds(30));
            if (MojoWriteData(producer,"end",&length,nullptr)!=MOJO_RESULT_OK || length!=3)
                std::abort();
            MojoClose(producer);
        };
        std::thread writer;
        if (delayed) writer=std::thread(produce);
        else produce();
        MojoHandleSignalsState state{};
        std::printf("Waiting for pipe data, delayed writer %d\n",delayed);
        auto status=mojo::Wait(mojo::Handle(consumer),MOJO_HANDLE_SIGNAL_READABLE,&state);
        if (writer.joinable()) writer.join();
        if (status!=MOJO_RESULT_OK || !(state.satisfied_signals&MOJO_HANDLE_SIGNAL_READABLE)) return false;
        const void* bytes=nullptr;
        uint32_t n=0;
        if (MojoBeginReadData(consumer,nullptr,&bytes,&n)!=MOJO_RESULT_OK || n!=3 ||
            std::memcmp(bytes,"end",3) || MojoEndReadData(consumer,n,nullptr)!=MOJO_RESULT_OK) return false;
        std::puts("Waiting after draining a closed producer");
        status=mojo::Wait(mojo::Handle(consumer),MOJO_HANDLE_SIGNAL_READABLE,&state);
        MojoClose(consumer);
        if (status!=MOJO_RESULT_FAILED_PRECONDITION ||
            !(state.satisfied_signals&MOJO_HANDLE_SIGNAL_PEER_CLOSED) ||
            (state.satisfiable_signals&MOJO_HANDLE_SIGNAL_READABLE)) return false;
    }
    std::puts("Pipe data and EOF verified before and during wait");
    return true;
}
}
