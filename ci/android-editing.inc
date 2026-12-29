// Included only in the NDK copy of mb.cpp. Dispatch like the public mb* calls:
// resolve the live view on the Blink thread and never hold a frame across tasks.
#include "third_party/blink/public/platform/web_vector.h"
#include "third_party/blink/public/web/web_input_method_controller.h"
#include "third_party/blink/public/web/web_document.h"
#include "third_party/blink/public/web/web_input_element.h"

// The offscreen widget has no platform caret. A mouse focus change may leave
// Blink's selection outside the input's inner editor. Restore only a missing
// selection, using the focused control's own cached start and end.
static void restoreEditor(blink::WebLocalFrame* frame)
{
    auto* ime = frame ? frame->GetInputMethodController() : nullptr;
    if (!ime || ime->TextInputType() != blink::kWebTextInputTypeNone) return;
    auto element = frame->GetDocument().FocusedElement();
    auto control = element.DynamicTo<blink::WebFormControlElement>();
    if (control.IsNull() || !control.IsEnabled() || control.IsReadOnly()) return;
    auto input = element.DynamicTo<blink::WebInputElement>();
    if (!(input.IsNull() ? element.HasHTMLTagName("textarea") : input.IsTextField())) return;
    control.SetSelectionRange(control.SelectionStart(), control.SelectionEnd());
    if (getenv("MMB_CHECK_INPUT")) fprintf(stderr, "Restored field selection, input type=%d\n", int(ime->TextInputType()));
}

extern "C" void mmbRestoreInput(mbWebView id)
{
    content::ThreadCall::callBlinkThreadAsyncWithValid(MB_FROM_HERE, id, [](content::MbWebView* view) {
        if (auto* web = view->getWebView()) restoreEditor(web->FocusedFrame());
    });
}

extern "C" void mmbEdit(mbWebView id, int action, int before, int after, const char* utf8)
{
    content::ThreadCall::callBlinkThreadAsyncWithValid(MB_FROM_HERE, id,
        [action, before, after, text = std::string(utf8)](content::MbWebView* view) {
            auto* web = view->getWebView();
            auto* frame = web ? web->FocusedFrame() : nullptr;
            restoreEditor(frame);
            auto* ime = frame ? frame->GetInputMethodController() : nullptr;
            if (!ime || ime->TextInputType() == blink::kWebTextInputTypeNone) {
                if (getenv("MMB_CHECK_INPUT")) fprintf(stderr, "No editable focus (frame=%d ime=%d)\n", !!frame, !!ime);
                return;
            }
            if (action == 12) {
                ime->FinishComposingText(blink::WebInputMethodController::kKeepSelection);
            } else if (action == 13) {
                frame->DeleteSurroundingText(before, after);
            } else if (action == 8) {
                frame->ExecuteCommand(blink::WebString::FromUTF8(before == 8 ? "DeleteBackward" : "DeleteForward"));
            } else {
                auto string = blink::WebString::FromUTF8(text);
                blink::WebVector<ui::ImeTextSpan> spans;
                int length = static_cast<int>(string.length());
                int cursor = before > 0 ? length + before - 1 : before;
                if (action == 11) {
                    cursor = std::clamp(cursor, 0, length);
                    ime->SetComposition(string, spans, blink::WebRange(), cursor, cursor);
                } else {
                    if (getenv("MMB_CHECK_INPUT"))
                        fprintf(stderr, "IME offsets available=%d\n", !ime->GetSelectionOffsets().IsNull());
                    bool accepted = ime->CommitText(string, spans, blink::WebRange(), cursor - length);
                    if (getenv("MMB_CHECK_INPUT")) fprintf(stderr, "IME commit accepted=%d\n", accepted);
                }
            }
        });
}
