"""Synchronize shutdown of the in-process Android compositor on the CI copy."""


def replace_once(code, old, new):
    if code.count(old) != 1:
        raise RuntimeError("Review Android teardown at " + old.splitlines()[0])
    return code.replace(old, new)


def view(code):
    # VizHost and VizService finish on different runners. The last completion
    # schedules deletion on Blink. Both callbacks own the completion counter.
    return "#include <atomic>\n#include <memory>\n" + replace_once(code, """    int* aysnCount = (int*)malloc(sizeof(int));
    *aysnCount = 2;
    auto destroyCb = [self, aysnCount] {
        *aysnCount -= 1;
        if (0 != *aysnCount)
            return;
        ThreadCall::delayDestroySelf(self, RenderThreadImpl::get()->getTaskRunner(), 2000);
        free(aysnCount);
    };""", """    auto pending = std::make_shared<std::atomic<int>>(2);
    auto destroyCb = [self, pending] {
        if (pending->fetch_sub(1) == 1)
            ThreadCall::delayDestroySelf(self, RenderThreadImpl::get()->getTaskRunner(), 2000);
    };""")


# The server's member lock cannot protect the interval between reading its
# address on another thread and acquiring that lock. Use one process-lifetime
# lock for registration and detach only. SetServer and OnServerDestroy merely
# update the client's back pointer and are called with this lock already held.
guard = """#include "base/no_destructor.h"
#include "base/synchronization/lock.h"
namespace viz {
inline base::Lock& MiniBrowserSinkLinks() {
    static base::NoDestructor<base::Lock> links;
    return *links;
}
}
"""


def server(code):
    code = replace_once(code, """    if (client_) // for single process viz
        need_notif_client_destroy_ = client_->SetServer(this);""", """    if (client_) {
        base::AutoLock links(MiniBrowserSinkLinks());
        need_notif_client_destroy_ = client_->SetServer(this);
    }""")
    return guard + replace_once(code, """    base::AutoLock locker(client_lock_);
    if (need_notif_client_destroy_ && client_)
        client_->OnServerDestroy();""", """    {
        base::AutoLock links(MiniBrowserSinkLinks());
        base::AutoLock locker(client_lock_);
        if (need_notif_client_destroy_ && client_) {
            client_->OnServerDestroy();
            client_ = nullptr;
        }
    }""")


def client(code, pointer):
    detach = f"""    viz::CompositorFrameSinkSupport* sink = (viz::CompositorFrameSinkSupport*){pointer};
    {pointer} = nullptr;
    if (sink)
        sink->OnClientDestroy();"""
    return guard + replace_once(code, detach, f"""    {{
        base::AutoLock links(viz::MiniBrowserSinkLinks());
        auto* sink = static_cast<viz::CompositorFrameSinkSupport*>({pointer});
        {pointer} = nullptr;
        if (sink)
            sink->OnClientDestroy();
    }}""")


def apply(patch):
    patch("content/browser/MbWebview.cpp", view)
    patch("components/viz/service/frame_sinks/compositor_frame_sink_support.cc", server)
    patch("content/viz/VizClient.cpp", lambda s: client(s, "m_vizServer"))
    patch("cc/mojo_embedder/async_layer_tree_frame_sink.cc", lambda s: client(s, "viz_server_"))
