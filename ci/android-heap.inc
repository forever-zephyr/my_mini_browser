// Appended only to the Android copy of MbWebview.cpp. Each service owns
// exactly one web view and isolate. The callback only receives aggregate
// sizes and elapsed time and is null unless diagnostics were requested.
#include "v8/include/v8-isolate.h"
#include "v8/include/v8-statistics.h"
#include "base/time/time.h"

extern "C" void mmbTrimHiddenHeap(mbWebView id, bool pressure,
    void (*report)(bool, bool, size_t, size_t, size_t, size_t, int64_t))
{
    content::ThreadCall::callBlinkThreadAsyncWithValid(MB_FROM_HERE, id,
        [pressure, report](content::MbWebView* view) {
            auto* web = view->getWebView();
            if (!web || web->GetVisibilityState() != blink::mojom::PageVisibilityState::kHidden)
                return;
            auto* isolate = v8::Isolate::TryGetCurrent();
            if (!isolate || isolate->IsExecutionTerminating()) return;
            v8::HeapStatistics before;
            isolate->GetHeapStatistics(&before);
            // A full collection is expensive. Leave small idle pages to V8's
            // normal heuristics unless Android requested memory back.
            constexpr size_t threshold = 16 * 1024 * 1024;
            const bool collect = pressure || before.used_heap_size() >= threshold ||
                                 before.external_memory() >= threshold;
            const auto start = report ? base::TimeTicks::Now() : base::TimeTicks();
            if (collect) isolate->LowMemoryNotification();
            if (report) {
                const auto elapsed = base::TimeTicks::Now() - start;
                v8::HeapStatistics after;
                isolate->GetHeapStatistics(&after);
                report(pressure, collect, before.used_heap_size(), after.used_heap_size(),
                       before.total_physical_size(), after.total_physical_size(), elapsed.InMicroseconds());
            }
        });
}
