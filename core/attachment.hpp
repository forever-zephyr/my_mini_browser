#pragma once
// Include the pinned mb.h before this file.
#include "browser.hpp"
#include <mutex>
#include <utility>

namespace mini {
struct Attachment {
    mbWebView source{};
    std::string url, data;
    const char* error = nullptr;
};

// One bounded, in-memory transfer per host. Never trust a remote filename as
// a path. Only the host can select a destination after the response finishes.
class Attachments {
    std::mutex lock_;
    Attachment file_;
    mbNetJob active_ = nullptr;
    bool pending_ = false;
    void (*on_ready_)(Attachment, void*) = nullptr;
    void* context_ = nullptr;

    static void MB_CALL_TYPE deliver(void* owner, void*) {
        auto& self = *static_cast<Attachments*>(owner);
        Attachment result;
        {
            std::lock_guard guard(self.lock_);
            if (!self.pending_) return;
            result = std::exchange(self.file_, Attachment{});
            self.pending_ = false;
        }
        self.on_ready_(std::move(result),self.context_);
    }
    void complete(const char* error) {
        if (error) file_.error=error;
        if (file_.error) file_.data.clear();
        active_=nullptr;
        pending_=true;
        mbCallUiThreadAsync(deliver,this,nullptr);
    }
    static void MB_CALL_TYPE receive(void* owner,mbNetJob job,const char* data,int length) {
        auto& self=*static_cast<Attachments*>(owner);
        std::lock_guard guard(self.lock_);
        if (!job || self.active_!=job || self.file_.error || !length) return;
        if (!data || length<0 || size_t(length)>max_attachment_size-self.file_.data.size()) {
            self.file_.error="附件过大或数据异常，文件上限为 16 MiB";
            return;
        }
        try { self.file_.data.append(data,size_t(length)); }
        catch (...) { self.file_.error="内存不足，无法接收附件"; }
    }
    static void MB_CALL_TYPE finish(void* owner,mbNetJob job,mbLoadingResult result) {
        auto& self=*static_cast<Attachments*>(owner);
        std::lock_guard guard(self.lock_);
        if (job && self.active_==job)
            self.complete(result==MB_LOADING_SUCCEEDED ? nullptr : "附件传输中断，未保存文件");
    }
    static mbDownloadOpt MB_CALL_TYPE start(mbWebView source,void* owner,size_t expected,const char* url,
            const char*,const char*,mbNetJob job,mbNetJobDataBind* bind) {
        auto& self=*static_cast<Attachments*>(owner);
        std::lock_guard guard(self.lock_);
        if (!bind || !job || self.active_ || self.pending_) return kMbDownloadOptCancel;
        self.file_.source=source;
        self.file_.url=address(url ? url : "");
        if (self.file_.url.empty() || (expected!=size_t(-1) && expected>max_attachment_size)) {
            self.complete("无法下载此附件，仅支持不超过 16 MiB 的 HTTP(S) 文件");
            return kMbDownloadOptCancel;
        }
        self.active_=job;
        *bind={owner,receive,finish};
        return kMbDownloadOptCacheData;
    }
public:
    void listen(mbWebView view,void (*callback)(Attachment,void*),void* context=nullptr) {
        on_ready_=callback;
        context_=context;
        mbOnDownloadInBlinkThread(view,start,this);
    }
};
}
