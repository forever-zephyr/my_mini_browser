// Inserted into OffscreenWindowUpdater::Draw for the non-GTK ELF hosts.
// The compositor owns the canvas. Only an owned pixel copy crosses threads.
mini::Frames::Update update;
{
    base::AutoLock guard(*m_canvasLock);
    update = m_frames->submit(m_bitmapByte, m_pixelSize.width(), m_pixelSize.height(),
        damageRect.x(), damageRect.y(), damageRect.width(), damageRect.height());
}
if (update == mini::Frames::Update::post) {
    content::ThreadCall::callUiThreadAsync(MB_FROM_HERE, [id = m_mbwebviewId, frames = m_frames] {
        auto frame = frames->take();
        if (!frame.pixels) return;
        auto* views = common::LiveIdDetect::getMbWebviewIds();
        auto* view = static_cast<MbWebView*>(views->getPtrLocked(id));
        if (!view) return;
        const auto handle = view->getWebviewHandle();
        const auto callback = view->getClosure().m_PaintBitUpdatedCallback;
        void* param = view->getClosure().m_PaintBitUpdatedParam;
        mbRect rect(frame.left, frame.top, frame.right - frame.left, frame.bottom - frame.top);
        view->onPaintUpdatedInUiThread(nullptr, frame.left, frame.top,
                                     frame.right - frame.left, frame.bottom - frame.top);
        views->unlock(id, view);
        // The UI callback may itself resize or close the view.
        if (callback) callback(handle, param, frame.pixels.get(), &rect, frame.width, frame.height);
    });
}
