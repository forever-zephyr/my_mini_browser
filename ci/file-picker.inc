// One top-level view per process. Only the Blink sequence may touch the
// weak references. The UI sees an origin, selection mode and request ID.
namespace {
struct HostPicker {
    std::mutex mutex;
    int request = 0;
    std::string origin;
    bool multiple = false;
    WeakPersistent<FileInputType> control;
    WeakPersistent<Document> document;
    WeakPersistent<FileList> original;
    void (*complete)(FileInputType*, FileList*) = nullptr;
};

HostPicker& hostPicker()
{
    static auto* picker = new HostPicker;
    return *picker;
}
} // namespace

extern "C" void mmbInvalidateFiles()
{
    auto& picker = hostPicker();
    std::lock_guard guard(picker.mutex);
    picker.origin.clear();
}

extern "C" int mmbPendingFiles(char* origin, size_t capacity, bool* multiple)
{
    auto& picker = hostPicker();
    std::lock_guard guard(picker.mutex);
    if (picker.origin.empty() || capacity <= picker.origin.size()) return 0;
    std::memcpy(origin, picker.origin.c_str(), picker.origin.size() + 1);
    *multiple = picker.multiple;
    return picker.request;
}

extern "C" void mmbAnswerFiles(int number, const void* bytes, size_t length)
{
    std::string packet;
    if (bytes && length <= mini::picked::packetLimit)
        packet.assign(static_cast<const char*>(bytes), length);
    ::content::ThreadCall::callBlinkThreadAsync(FROM_HERE, [number, packet = std::move(packet)] {
        auto& picker = hostPicker();
        {
            std::lock_guard guard(picker.mutex);
            if (picker.origin.empty() || picker.request != number) return;
            picker.origin.clear();
        }
        auto* control = picker.control.Get();
        auto* doc = picker.document.Get();
        if (!control || !doc || !doc->IsActive() || !doc->GetFrame() ||
                !doc->GetFrame()->IsOutermostMainFrame()) return;
        auto& input = control->GetElement();
        if (&input.GetDocument() != doc || !input.isConnected() || input.IsDisabledFormControl() ||
                !picker.original || input.files() != picker.original.Get() ||
                input.Multiple() != picker.multiple || input.FastHasAttribute(html_names::kWebkitdirectoryAttr))
            return;
        auto* files = MakeGarbageCollected<FileList>();
        bool ok = mini::picked::decode(packet, picker.multiple, [files](std::string_view name, std::string_view data) {
            auto filename = String::FromUTF8(name);
            if (filename.IsNull()) return false;
            auto blob = std::make_unique<BlobData>();
            auto dot = filename.ReverseFind('.');
            if (dot != WTF::kNotFound)
                blob->SetContentType(MIMETypeRegistry::GetWellKnownMIMETypeForExtension(filename.Substring(dot + 1)));
            if (!data.empty()) blob->AppendBytes(base::as_byte_span(data));
            auto handle = BlobDataHandle::Create(std::move(blob), data.size());
            files->Append(File::CreateFromIndexedSerialization(filename, data.size(), base::Time::Now(), std::move(handle)));
            return true;
        });
        picker.complete(control, ok ? files : nullptr);
    });
}
