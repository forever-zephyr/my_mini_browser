// Runs on the Blink sequence, one top-level view per page process. Only
// the request number and destination origin are visible to the host UI.
namespace {
struct FormDecision {
    blink::LocalFrameToken frame;
    std::unique_ptr<blink::WebNavigationInfo> info;
    blink::WebHistoryItem history;
};
struct FormPrompt {
    std::mutex lock;
    int serial = 0;
    std::string origin;
    std::unique_ptr<FormDecision> pending;
};
FormPrompt& formPrompt()
{
    static auto* prompt = new FormPrompt;
    return *prompt;
}

// A top-level navigation replaces the whole page. Sibling frames may
// navigate independently while a native confirmation is open.
void invalidateForm(blink::WebLocalFrame* frame)
{
    auto& state = formPrompt();
    std::unique_ptr<FormDecision> old;
    {
        std::lock_guard guard(state.lock);
        if (!state.pending || (!frame->IsOutermostMainFrame() &&
                state.pending->frame != frame->GetLocalFrameToken())) return;
        old = std::move(state.pending);
        state.origin.clear();
    }
}

// Keep a bounded record of first-party POST entries. Unknown history entries
// never get a first-party exception. No URL or form body is stored here.
std::deque<int64_t>& firstPartyForms()
{
    static auto* entries = new std::deque<int64_t>;
    return *entries;
}

void formCommitted(blink::WebLocalFrame* frame)
{
    invalidateForm(frame);
    if (!frame->IsOutermostMainFrame()) return;
    auto item = frame->GetCurrentHistoryItem();
    if (item.IsNull()) return;
    auto& entries = firstPartyForms();
    const auto key = item.ItemSequenceNumber();
    std::erase(entries, key);
    auto* loader = frame->GetDocumentLoader();
    if (loader && !loader->GetExtraData() && !item.HttpBody().IsNull()) {
        entries.push_back(key);
        if (entries.size() > blink::kMaxSessionHistoryEntries) entries.pop_front();
    }
}

void deferForm(blink::WebLocalFrame* frame, std::unique_ptr<blink::WebNavigationInfo> info,
               const blink::WebHistoryItem& item = {})
{
    const GURL url = (GURL)(blink::KURL)info->url_request.Url();
    if (!url.SchemeIsHTTPOrHTTPS() || !url.is_valid() || info->url_request.HttpBody().IsNull())
        return;
    auto origin = ::url::Origin::Create(url).Serialize();
    if (origin.size() >= 512 || origin == "null") return;
    auto& state = formPrompt();
    auto decision = std::make_unique<FormDecision>(FormDecision{frame->GetLocalFrameToken(), std::move(info), item});
    std::lock_guard guard(state.lock);
    // Never replace another frame's unanswered prompt.
    if (state.pending) return;
    state.serial = state.serial == INT_MAX ? 1 : state.serial + 1;
    state.origin = std::move(origin);
    state.pending = std::move(decision);
}
} // namespace

extern "C" int mmbPendingForm(char* destination, size_t capacity)
{
    auto& state = formPrompt();
    std::lock_guard guard(state.lock);
    if (!state.pending || capacity <= state.origin.size()) return 0;
    std::memcpy(destination, state.origin.c_str(), state.origin.size() + 1);
    return state.serial;
}

extern "C" void mmbAnswerForm(int number, bool accept)
{
    ThreadCall::callBlinkThreadAsync(FROM_HERE, [number, accept] {
        auto& state = formPrompt();
        std::unique_ptr<FormDecision> next;
        {
            std::lock_guard guard(state.lock);
            if (!state.pending || state.serial != number) return;
            next = std::move(state.pending);
            state.origin.clear();
        }
        if (!accept) return;
        auto* frame = blink::WebLocalFrame::FromFrameToken(next->frame);
        if (!frame) return;
        auto* client = static_cast<WebLocalFrameClientImpl*>(frame->Client());
        if (!client || !client->getNavigationControl()) return;
        beginNavigation(std::move(next->info), client->getNavigationControl(), client->getMbwebviewId(),
                        0, frame, nullptr, next->history);
    });
}
