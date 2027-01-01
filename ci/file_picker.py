"""Route file input activation to the native host on the pinned GUI builds."""
from pathlib import Path


def prepare(root):
    name = "third_party/blink/renderer/core/html/forms/file_input_type.cc"
    path = root / name
    src = path.read_text(encoding="utf-8")
    start = src.index("    if (ChromeClient* chrome_client = GetChromeClient()) {",
                      src.index("void FileInputType::OpenPopupView()"))
    end = src.index("\n}", start)
    if src[start:end].count("chrome_client->OpenFileChooser(") != 1:
        raise ValueError("Review upstream chooser dispatch")
    # Both DOM activation and showPicker() already require a user gesture.
    # showPicker() consumes it just before OpenPopupView, DOM activation does not.
    src = src[:start] + """    if (!input.isConnected() || !document.IsActive() || !document.GetFrame() ||
            !document.GetFrame()->IsOutermostMainFrame() || !document.Url().ProtocolIsInHTTPFamily() ||
            input.FastHasAttribute(html_names::kWebkitdirectoryAttr) || input.IsDisabledFormControl())
        return;
    LocalFrame::ConsumeTransientUserActivation(document.GetFrame());
    auto* origin = input.GetExecutionContext()->GetSecurityOrigin();
    if (origin->IsOpaque()) return;
    auto& picker = hostPicker();
    std::lock_guard guard(picker.mutex);
    if (!picker.origin.empty()) return;
    std::string site = origin->ToString().Utf8();
    if (site.empty() || site.size() >= 512) return;
    picker.request = picker.request == INT_MAX ? 1 : picker.request + 1;
    picker.origin = std::move(site);
    picker.multiple = input.Multiple();
    picker.control = this;
    picker.document = &document;
    picker.original = file_list_.Get();
    picker.complete = [](FileInputType* control, FileList* files) {
        if (control->will_be_destroyed_) return;
        if (files) control->SetFilesAndDispatchEvents(files);
        else control->GetElement().DispatchCancelEvent();
    };""" + src[end:]
    helper = Path(__file__).with_name("file-picker.inc").read_text(encoding="ascii")
    includes = """#include <climits>
#include <mutex>
#include "content/common/ThreadCall.h"
#include "third_party/blink/renderer/core/frame/local_frame.h"
#include "third_party/blink/renderer/platform/blob/blob_data.h"
#include "third_party/blink/renderer/platform/heap/persistent.h"
#include "third_party/blink/renderer/platform/network/mime/mime_type_registry.h"
#include "third_party/blink/renderer/platform/weborigin/security_origin.h"
#include "../core/picked_files.hpp"
"""
    anchor = "namespace blink {"
    if src.count(anchor) != 1:
        raise ValueError("Review file input namespace")
    path.write_text(src.replace(anchor, includes + "\n" + anchor + "\n" + helper), encoding="utf-8")

    frame = root / "content/renderer/WebLocalFrameClientImpl.cpp"
    text = frame.read_bytes()
    anchor = b"void invalidateForm(blink::WebLocalFrame* frame)\n{"
    if text.count(anchor) != 1:
        raise ValueError("Review top-level navigation invalidation")
    frame.write_bytes(b'extern "C" void mmbInvalidateFiles();\n' +
                      text.replace(anchor, anchor + b"\n    if (frame->IsOutermostMainFrame()) mmbInvalidateFiles();"))
    return name
