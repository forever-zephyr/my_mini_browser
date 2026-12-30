"""Adapt MiniBlink's WebSocket transport in the pinned runner source copy."""
from pathlib import Path


def replace(code, before, after):
    if code.count(before) != 1:
        raise ValueError("Review WebSocket source at " + before[:80])
    return code.replace(before, after)


def posix_worker(code):
    # The fork's POSIX _beginthreadex returns a constant and its emulated
    # WaitForSingleObject returns immediately. Keep the actual pthread until
    # stopThread has joined it, before releasing the worker's reference.
    start = code.index("    m_workerThread = static_cast<uintptr_t>(_beginthreadex")
    end = code.index("void SocketStreamHandle::stopThread()", start)
    code = "#include <pthread.h>\n" + code[:start] + """    auto* worker = new pthread_t;
    int error = pthread_create(worker, nullptr, [](void* data) -> void* {
        static_cast<SocketStreamHandle*>(data)->threadFunction();
        return nullptr;
    }, this);
    if (error) {
        delete worker;
        // Allow create() to finish installing the stream before reporting it.
        content::ThreadCall::callBlinkThreadAsync(FROM_HERE, [this] { mainThreadFail(); });
        return;
    }
    m_workerThread = reinterpret_cast<uintptr_t>(worker);
}

static void waitForThreadCompletion(uintptr_t threadID)
{
    auto* worker = reinterpret_cast<pthread_t*>(threadID);
    CHECK(pthread_join(*worker, nullptr) == 0);
    delete worker;
}

""" + code[end:]
    return code


def binary_messages(path, code):
    header = path.with_suffix(".h")
    declaration = header.read_bytes().decode("latin1").replace("\r\n", "\n")
    declaration = replace(declaration, "//scoped_refptr<blink::BlobDataHandle> blobData;",
                          "scoped_refptr<blink::BlobDataHandle> blobData;")
    declaration = replace(declaration, "//     blink::Member<BlobLoader> m_blobLoader;",
                          "blink::Member<BlobLoader> m_blobLoader;")
    header.write_bytes(declaration.encode("latin1"))

    include = '#include "third_party/blink/renderer/core/fileapi/file_reader_loader.h"'
    code = replace(code, 'namespace mbnet {', include + '\n\nnamespace mbnet {')
    loader = Path(__file__).with_name("websocket-blob.inc").read_text(encoding="ascii")
    start = code.index("// class WebSocketChannelCurl::BlobLoader final")
    end = code.index("// -------------------------", start)
    code = code[:start] + loader + "\n" + code[end:]
    code = replace(code, "    visitor->Trace(m_client);", """    visitor->Trace(m_client);
    visitor->Trace(m_executionContext);
    visitor->Trace(m_blobLoader);""")
    code = replace(code, "void WebSocketChannelCurl::dispose()\n{", """void WebSocketChannelCurl::dispose()
{
    abortOutgoingFrameQueue();""")
    code = replace(code, "void WebSocketChannelCurl::Disconnect()\n{", """void WebSocketChannelCurl::Disconnect()
{
    abortOutgoingFrameQueue();""")
    code = replace(code, "void WebSocketChannelCurl::abortOutgoingFrameQueue()\n{", """void WebSocketChannelCurl::abortOutgoingFrameQueue()
{
    if (m_blobLoader) {
        m_blobLoader->cancel();
        m_blobLoader = nullptr;
    }""")
    # Pause at the queue head even if send() or close() runs again before the
    # reader completes. Its callback converts this frame in place and resumes.
    code = replace(code, "    while (!m_outgoingFrameQueue.empty()) {", """    while (!m_outgoingFrameQueue.empty()) {
        auto* next = m_outgoingFrameQueue.front();
        if (next->frameType == QueuedFrameTypeBlob) {
            if (!m_blobLoader) {
                m_blobLoader = blink::MakeGarbageCollected<BlobLoader>(this);
                m_blobLoader->start(next->blobData);
            }
            return;
        }""")
    start = code.index("        case QueuedFrameTypeBlob: {")
    end = code.index("        default:", start)
    code = code[:start] + code[end:]
    # Empty binary messages still carry an opcode, length and masking key.
    code = replace(code, "frame->vectorData.data(), frame->vectorData.size(), frame->isFromHook",
                   'frame->vectorData.empty() ? "" : frame->vectorData.data(), frame->vectorData.size(), frame->isFromHook')
    start = code.index("    size_t allByteLen = buf.ByteLength();")
    end = code.index("void WebSocketChannelCurl::Close(", start)
    if code[start:end].count("void WebSocketChannelCurl::Send(scoped_refptr<blink::BlobDataHandle>)") != 1:
        raise ValueError("Review the binary WebSocket send overloads")
    return code[:start] + """    const size_t size = buf.ByteLength();
    if (byteOffset > size || byteLength > size - byteOffset || byteLength > INT_MAX - 14) {
        fail("Invalid WebSocket buffer range.");
        return blink::WebSocketChannel::SendResult::kSentSynchronously;
    }
    const char* bytes = byteLength ? static_cast<const char*>(buf.Data()) + byteOffset : "";
    send(bytes, static_cast<int>(byteLength), false);
    return blink::WebSocketChannel::SendResult::kSentSynchronously;
}

void WebSocketChannelCurl::Send(scoped_refptr<blink::BlobDataHandle> blob)
{
    // Leave space for the maximum frame header in SocketStreamHandleBase's
    // 100 MiB send buffer, before allocating storage for a whole message.
    if (!blob || blob->size() > 100u * 1024 * 1024 - 14) {
        fail("WebSocket Blob exceeds the transport buffer.");
        return;
    }
    if (!blob->size()) {
        send("", 0, false);
        return;
    }
    auto* frame = new QueuedFrame();
    frame->opCode = WebSocketOneFrame::OpCodeBinary;
    frame->isFromHook = false;
    frame->frameType = QueuedFrameTypeBlob;
    frame->blobData = std::move(blob);
    m_outgoingFrameQueue.push_back(frame);
    processOutgoingFrameQueue();
}

""" + code[end:]


def prepare(root):
    folder = root / "mbnet/websocket"
    stream = folder / "SocketStreamHandleCurl.cpp"
    code = stream.read_bytes().decode("latin1").replace("\r\n", "\n")
    # One reference per scheduled read task, even when it drains several
    # packets. Deliver EOF exactly once, then let the main thread join us.
    code = replace(code, """        AddRef();

        if (0 == m_readDataTaskCount) {""", """        if (0 == m_readDataTaskCount) {
            AddRef();""")
    code = replace(code, """        return true;
    }

    delete[] data;""", """        if (!bytesRead)
            MB_InterlockedExchange(reinterpret_cast<long volatile*>(&m_stopThread), 1);
        return true;
    }

    delete[] data;""")
    # CONNECT_ONLY needs one TCP connection. The original loop also retried
    # successful handshakes. Always release the easy handle on connect failure.
    code = replace(code, "        curlCode = curl_easy_perform(curlHandle);",
                   "        curlCode = curl_easy_perform(curlHandle);\n        if (curlCode == CURLE_OK) break;")
    code = replace(code, "    if (CURLE_OK != curlCode) {\n        AddRef();",
                   "    if (CURLE_OK != curlCode) {\n        curl_easy_cleanup(curlHandle);\n        AddRef();")
    code = replace(code, "    long socket;\n    CURLcode err = curl_easy_getinfo(curlHandle, CURLINFO_LASTSOCKET, &socket);",
                   "    curl_socket_t socket = CURL_SOCKET_BAD;\n"
                   "    CURLcode err = curl_easy_getinfo(curlHandle, CURLINFO_ACTIVESOCKET, &socket);")
    code = replace(code, "    if (err != CURLE_OK) {", "    if (err != CURLE_OK || socket == CURL_SOCKET_BAD) {")
    stream.write_bytes(code.encode("latin1"))

    name = "mbnet/websocket/WebSocketChannelCurl.cpp"
    path = root / name
    code = path.read_bytes().decode("latin1").replace("\r\n", "\n")
    code = binary_messages(path, code)
    # DOMWebSocket counts the original UTF-8 or binary payload. Report only
    # messages successfully handed off to the transport, never control frames
    # or masking, compression and framing overhead.
    code = replace(code, """    if (common::LiveIdDetect::get()->getPtr((intptr_t)m_handleId))
        return m_handle->send(frameData.data(), frameData.size());
    return false;""", """    if (!common::LiveIdDetect::get()->getPtr((intptr_t)m_handleId) ||
        !m_handle->send(frameData.data(), frameData.size()))
        return false;
    if (m_client && !isFromHook && dataLength &&
        (opCode == WebSocketOneFrame::OpCodeText || opCode == WebSocketOneFrame::OpCodeBinary))
        m_client->DidConsumeBufferedAmount(dataLength);
    return true;""")
    path.write_bytes(code.encode("latin1"))
    return name
