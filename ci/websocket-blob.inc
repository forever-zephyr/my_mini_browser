// The front frame owns the handle until its complete payload is available.
// Keep the reader on Blink's file task runner and cancel it on disconnect.
class WebSocketChannelCurl::BlobLoader final : public blink::GarbageCollected<BlobLoader>,
                                               public blink::FileReaderClient {
public:
    explicit BlobLoader(WebSocketChannelCurl* channel)
        : channel_(channel)
        , reader_(blink::MakeGarbageCollected<blink::FileReaderLoader>(
              this, channel->m_executionContext->GetTaskRunner(blink::TaskType::kFileReading)))
    {
    }

    void start(scoped_refptr<blink::BlobDataHandle> blob)
    {
        expected_ = blob->size();
        reader_->Start(std::move(blob));
    }

    void cancel()
    {
        channel_ = nullptr;
        reader_->Cancel();
    }

    blink::FileErrorCode DidStartLoading(uint64_t size) override
    {
        if (!channel_ || size != expected_)
            return blink::FileErrorCode::kNotReadableErr;
        bytes_.resize(static_cast<unsigned>(size));
        return blink::FileErrorCode::kOK;
    }

    blink::FileErrorCode DidReceiveData(base::span<const uint8_t> data) override
    {
        if (!channel_ || data.size() > bytes_.size() - used_)
            return blink::FileErrorCode::kNotReadableErr;
        if (!data.empty())
            memcpy(bytes_.data() + used_, data.data(), data.size());
        used_ += data.size();
        return blink::FileErrorCode::kOK;
    }

    void DidFinishLoading() override
    {
        if (!channel_)
            return;
        if (used_ != expected_) {
            DidFail(blink::FileErrorCode::kNotReadableErr);
            return;
        }
        auto* channel = channel_.Get();
        channel_ = nullptr;
        auto* frame = channel->m_outgoingFrameQueue.front();
        frame->vectorData = std::move(bytes_);
        frame->blobData = nullptr;
        frame->frameType = QueuedFrameTypeVector;
        channel->m_blobLoader = nullptr;
        channel->processOutgoingFrameQueue();
    }

    void DidFail(blink::FileErrorCode) override
    {
        if (!channel_)
            return;
        auto* channel = channel_.Get();
        channel_ = nullptr;
        channel->m_blobLoader = nullptr;
        channel->abortOutgoingFrameQueue();
        channel->fail("Could not read the complete WebSocket Blob.");
    }

    void Trace(blink::Visitor* visitor) const override
    {
        blink::FileReaderClient::Trace(visitor);
        visitor->Trace(channel_);
        visitor->Trace(reader_);
    }

private:
    blink::Member<WebSocketChannelCurl> channel_;
    blink::Member<blink::FileReaderLoader> reader_;
    Vector<char> bytes_;
    uint64_t expected_ = 0;
    size_t used_ = 0;
};
