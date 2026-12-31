// Included only in the NDK copy of mb.cpp. Dispatch like the public mb* calls:
// resolve the live view on the Blink thread and never hold a frame across tasks.
#include "third_party/blink/public/platform/web_vector.h"
#include "third_party/blink/public/web/web_input_method_controller.h"
#include "third_party/blink/renderer/core/clipboard/data_object.h"
#include "third_party/blink/renderer/core/clipboard/data_transfer.h"
#include "third_party/blink/renderer/core/clipboard/data_transfer_access_policy.h"
#include "third_party/blink/renderer/core/editing/editing_utilities.h"
#include "third_party/blink/renderer/core/editing/editor.h"
#include "third_party/blink/renderer/core/editing/frame_selection.h"
#include "third_party/blink/renderer/core/event_type_names.h"
#include "third_party/blink/renderer/core/events/clipboard_event.h"
#include "third_party/blink/renderer/core/events/text_event.h"
#include "third_party/blink/renderer/core/frame/local_dom_window.h"
#include "third_party/blink/renderer/core/html/forms/text_control_element.h"

// There is no ClipboardHost in this port. Exchange one bounded plain-text
// value per explicit action. No document can ask the OS for clipboard data.
extern "C" void mmbClipboardText(int, int, const char*, size_t) __attribute__((weak));

namespace blink {
static void mmbClipboardEdit(WebLocalFrame* web, int action, int node, int number, const std::string& text)
{
    auto* frame = static_cast<WebLocalFrameImpl*>(web)->GetFrame();
    auto* doc = frame ? frame->GetDocument() : nullptr;
    auto* field = doc ? ToTextControlOrNull(doc->FocusedElement()) : nullptr;
    if (!field || node <= 0 || field->GetDomNodeId() != node)
        return;
    const bool paste = action == 34;
    auto current = [&]() {
        if (frame->GetDocument() != doc || doc->GetFrame() != frame || doc->hidden() ||
            doc->FocusedElement() != field || !field->IsTextControl() || field->IsDisabledOrReadOnly())
            return false;
        doc->UpdateStyleAndLayout(DocumentUpdateReason::kEditing);
        auto* ime = web->GetInputMethodController();
        return ime && frame->Selection().SelectionHasFocus() &&
            (paste || (ime->TextInputType() != kWebTextInputTypePassword && frame->GetEditor().CanCopy()));
    };
    if (!current()) return;
    const unsigned start = field->selectionStart(), end = field->selectionEnd();
    const auto unchanged = [&]() {
        return current() && field->selectionStart() == start && field->selectionEnd() == end;
    };
    if (!paste && (end <= start || end-start > 65536)) return;
    if (action == 35) {
        // The host accepted the copy. The selection may have moved or been
        // replaced while the system clipboard transaction was in flight.
        auto matches = [&]() {
            return unchanged() && frame->GetEditor().CanCut() &&
                   field->Value().Substring(start, end-start).Utf8() == text;
        };
        if (number < 0 || start != static_cast<unsigned>(number) || !matches()) return;
        if (DispatchBeforeInputDataTransfer(field, InputEvent::InputType::kDeleteByCut, nullptr) ==
                DispatchEventResult::kNotCanceled && matches())
            frame->GetEditor().DeleteSelectionWithSmartDelete(DeleteMode::kSimple, InputEvent::InputType::kDeleteByCut);
        return;
    }

    const auto& type = paste ? event_type_names::kPaste :
                       action == 33 ? event_type_names::kCut : event_type_names::kCopy;
    auto* data = DataObject::Create();
    if (paste) data->SetData("text/plain", String::FromUTF8(text));
    auto* transfer = DataTransfer::Create(DataTransfer::kCopyAndPaste,
        paste ? DataTransferAccessPolicy::kReadable : DataTransferAccessPolicy::kWritable, data);
    auto* event = ClipboardEvent::Create(type, transfer);
    field->DispatchEvent(*event);
    transfer->SetAccessPolicy(DataTransferAccessPolicy::kNumb);
    if (event->defaultPrevented() || !unchanged()) return;
    if (paste) {
        auto* input = DataTransfer::Create(DataTransfer::kCopyAndPaste, DataTransferAccessPolicy::kReadable, data);
        auto result = DispatchBeforeInputDataTransfer(field, InputEvent::InputType::kInsertFromPaste, input);
        input->SetAccessPolicy(DataTransferAccessPolicy::kNumb);
        if (result == DispatchEventResult::kNotCanceled && unchanged() && frame->GetEditor().CanPaste())
            field->DispatchEvent(*TextEvent::CreateForPlainTextPaste(frame->DomWindow(), String::FromUTF8(text), false));
    } else if (mmbClipboardText && number > 0 && (action == 32 || frame->GetEditor().CanCut())) {
        const auto selected = field->Value().Substring(start, end-start).Utf8();
        if (!selected.empty() && selected.size() <= 65536 && selected.find('\0') == std::string::npos)
            mmbClipboardText(number, start, selected.data(), selected.size());
    }
}
} // namespace blink

extern "C" void mmbEdit(mbWebView id, int action, int before, int after, const char* utf8)
{
    content::ThreadCall::callBlinkThreadAsyncWithValid(MB_FROM_HERE, id,
        [action, before, after, text = std::string(utf8)](content::MbWebView* view) {
            auto* web = view->getWebView();
            auto* frame = web ? web->FocusedFrame() : nullptr;
            auto* ime = frame ? frame->GetInputMethodController() : nullptr;
            if (!ime || ime->TextInputType() == blink::kWebTextInputTypeNone) {
                if (getenv("MMB_CHECK_INPUT")) fprintf(stderr, "No editable focus (frame=%d ime=%d)\n", !!frame, !!ime);
                return;
            }
            if (action >= 32 && action <= 35) {
                blink::mmbClipboardEdit(frame, action, before, after, text);
            } else if (action == 12) {
                ime->FinishComposingText(blink::WebInputMethodController::kKeepSelection);
            } else if (action == 13) {
                frame->DeleteSurroundingText(before, after);
            } else if (action == 18) {
                frame->DeleteSurroundingTextInCodePoints(before, after);
            } else if (action == 30) {
                if (before >= 0 && after >= before) frame->SetEditableSelectionOffsets(before, after);
            } else if (action == 31) {
                frame->ExecuteCommand(blink::WebString::FromUTF8("SelectAll"));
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
                    bool accepted = ime->CommitText(string, spans, blink::WebRange(), cursor - length);
                    if (getenv("MMB_CHECK_INPUT")) fprintf(stderr, "IME commit accepted=%d\n", accepted);
                }
            }
        });
}
