"""Make synchronous data-pipe reads independent of the reader's task queue."""


def once(code, old, new):
    if code.count(old) != 1:
        raise ValueError(f"Review the pinned Mojo data pipe implementation at {old}")
    return code.replace(old, new)


def manager(code):
    code = once(code, "#include <unordered_map>", """#include <unordered_map>
#include <condition_variable>
#include <mutex>""")
    code = once(code, "    WTF::RecursiveMutex m_lock;", """    WTF::RecursiveMutex m_lock;
    std::condition_variable_any m_readable;
    size_t m_waiters = 0;""")
    code = once(code, "        handleMessageClose(handle, entry);", """        if (entry->m_type == kData && m_waiters)
            m_readable.notify_all();
        handleMessageClose(handle, entry);""")
    write = "        memcpy(entry->m_dataPipe.data() + oldSize, elements, *(numBytes));"
    code = once(code, write, write + """
        if (m_waiters)
            m_readable.notify_all();""")
    start = "    static MojoHandleMgr* GetInst()"
    code = once(code, start, """    // A producer can close between BeginReadData and Wait. A queued
    // notification may have run already, or target the blocked sequence.
    // Check the predicate under the writer's lock, including after wakeup.
    bool waitForBytes(MojoHandle handle, MojoHandleSignalsState* state, MojoResult* result)
    {
        std::unique_lock<WTF::RecursiveMutex> guard(m_lock);
        MojoHandleEntry* entry = findEntryNotLock(handle);
        if (!entry || entry->m_type != kData || entry->m_handle1 != handle)
            return false;
        for (;;) {
            if (!entry || entry->m_handle1HadClosed) {
                *result = MOJO_RESULT_CANCELLED;
                return true;
            }
            bool available = entry->m_readPos < entry->m_dataPipe.size();
            bool closed = entry->m_handle0HadClosed;
            if (available || closed) {
                if (state) {
                    state->satisfied_signals = (available ? MOJO_HANDLE_SIGNAL_READABLE : 0) |
                        (closed ? MOJO_HANDLE_SIGNAL_PEER_CLOSED : 0);
                    state->satisfiable_signals = MOJO_HANDLE_SIGNAL_PEER_CLOSED |
                        (available || !closed ? MOJO_HANDLE_SIGNAL_READABLE : 0);
                }
                *result = available ? MOJO_RESULT_OK : MOJO_RESULT_FAILED_PRECONDITION;
                return true;
            }
            ++m_waiters;
            m_readable.wait(guard);
            --m_waiters;
            entry = findEntryNotLock(handle);
        }
    }

""" + start)
    start = "MojoResult MojoInitialize(const struct MojoInitializeOptions* options)"
    return once(code, start, """bool mmbWaitForBytes(MojoHandle handle, MojoHandleSignalsState* state, MojoResult* result)
{
    return MojoHandleMgr::GetInst()->waitForBytes(handle, state, result);
}

""" + start)


def wait(code):
    code = once(code, "namespace mojo {", """extern "C" bool mmbWaitForBytes(MojoHandle, MojoHandleSignalsState*, MojoResult*);
namespace mojo {""")
    start = """MojoResult Wait(Handle handle, MojoHandleSignals signals, MojoTriggerCondition condition, MojoHandleSignalsState* signals_state)
{"""
    return once(code, start, start + """
    MojoResult data_result;
    if (signals == MOJO_HANDLE_SIGNAL_READABLE &&
        condition == MOJO_TRIGGER_CONDITION_SIGNALS_SATISFIED &&
        mmbWaitForBytes(handle.value(), signals_state, &data_result))
        return data_result;""")


def prepare(root):
    inputs = {"mojo/public/cpp/mojo_lite.cc": manager, "mojo/public/cpp/system/wait.cc": wait}
    for name, transform in inputs.items():
        path = root/name
        code = path.read_bytes().decode("latin1").replace("\r\n", "\n")
        path.write_bytes(transform(code).encode("latin1"))
    return tuple(inputs)
