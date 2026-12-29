// Appended to the GUI build's MbWebview.cpp. A tab change must update
// both Blink's document scheduler and the producer of compositor frames.
#include "third_party/blink/public/mojom/page/page_visibility_state.mojom-shared.h"
extern "C" void mmbPageVisible(mbWebView id, bool visible)
{
    content::ThreadCall::callBlinkThreadAsyncWithValid(MB_FROM_HERE, id,
        [visible](content::MbWebView* view) {
            auto* web = view->getWebView();
            if (!web) return;
            using State = blink::mojom::PageVisibilityState;
            const auto next = visible ? State::kVisible : State::kHidden;
            if (web->GetVisibilityState() == next) return;
            if (auto* widget = web->MainFrameWidget())
                widget->SetCompositorVisible(visible);
            // Dispatch last. The visibility handler can run page script.
            web->SetVisibilityState(next, false);
        });
}
