"""Keep empty multipart items and replay the original bytes on HTTP redirects."""


def prepare(root):
    def change(before, after):
        nonlocal code
        if code.count(before) != 1:
            raise ValueError("Review multipart upload at " + before[:80])
        code = code.replace(before, after)

    # Only WebURLLoaderManager.cpp includes this private stream implementation.
    stream = root / "mbnet/FlattenHTTPBodyElement.h"
    code = stream.read_bytes().decode("latin1").replace("\r\n", "\n")
    change("        m_elementIndex = 0;", """        m_elementIndex = 0;
        m_allReadLength = 0;""")
    # A zero-length file still has a MIME header. It is followed by another
    # boundary, so returning zero to curl here would signal premature EOF.
    change("""    bool hasMoreElements() const
    {
        bool b = m_elementIndex < m_elements.size();""", """    bool hasMoreElements()
    {
        while (m_elementIndex < m_elements.size()) {
            const auto* element = m_elements[m_elementIndex];
            if (element->type != FlattenHTTPBodyElement::TypeData || !element->data.empty())
                break;
            ++m_elementIndex;
        }
        bool b = m_elementIndex < m_elements.size();""")
    stream.write_bytes(code.encode("latin1"))

    manager = root / "mbnet/WebURLLoaderManager.cpp"
    code = manager.read_bytes().decode("latin1").replace("\r\n", "\n")
    # The job owns the stream until completion. curl may rewind it after
    # reading EOF, even when the response to the first POST has no body.
    change("""    if (!job->m_formDataStream->hasMoreElements()) {
        delete job->m_formDataStream;
        job->m_formDataStream = nullptr;
        return 0;
    }""", """    if (!job->m_formDataStream->hasMoreElements())
        return 0;""")
    begin = code.index("static curlioerr ioctlCallbackOnIoThread(")
    end = code.index("\n}", begin)
    change(code[begin:end], """static int seekUploadOnIoThread(void* data, curl_off_t offset, int origin)
{
    if (origin != SEEK_SET || offset != 0)
        return CURL_SEEKFUNC_CANTSEEK;
    int jobId = (int)(intptr_t)data;
    AutoLockJob lock(WebURLLoaderManager::sharedInstance(), jobId);
    WebURLLoaderInternal* job = lock.lock();
    if (!job || job->isCancelled() || !job->m_formDataStream)
        return CURL_SEEKFUNC_FAIL;
    job->m_formDataStream->reset();
    return CURL_SEEKFUNC_OK;""")
    change("CURLOPT_IOCTLFUNCTION, ioctlCallbackOnIoThread", "CURLOPT_SEEKFUNCTION, seekUploadOnIoThread")
    change("CURLOPT_IOCTLDATA, job->m_id", "CURLOPT_SEEKDATA, (void*)(intptr_t)job->m_id")
    change("CURLOPT_READDATA, job->m_id", "CURLOPT_READDATA, (void*)(intptr_t)job->m_id")
    manager.write_bytes(code.encode("latin1"))
