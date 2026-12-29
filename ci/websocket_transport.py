"""Adapt MiniBlink's WebSocket transport in the pinned runner source copy."""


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
