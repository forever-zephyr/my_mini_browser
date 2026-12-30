"""Use a process-lifetime, read-only CA bundle for every Android page loader."""
import re


def apply(patch):
    # The input tree already has tls_defaults.py's peer and host checks.
    # Replace just its file option, including the synchronous loader and WSS.
    registration = """#include <cstddef>
extern "C" {
const void* mmbTrustData = nullptr;
size_t mmbTrustSize = 0;
void mmbPageTrust(const void* data, size_t size) {
    mmbTrustData = data;
    mmbTrustSize = size;
}
}
"""
    declaration = """#include <cstddef>
extern "C" const void* mmbTrustData;
extern "C" size_t mmbTrustSize;
"""
    old = re.compile(r'if \(const char\* bundle = std::getenv\("MMB_CA_FILE"\); bundle && \*bundle\) '
                     r'curl_easy_setopt\(([^,\n]+), CURLOPT_CAINFO, bundle\);')
    new = r"""if (mmbTrustSize) {
        curl_blob bundle{const_cast<void*>(mmbTrustData), mmbTrustSize, CURL_BLOB_NOCOPY};
        if (curl_easy_setopt(\1, CURLOPT_CAPATH, static_cast<const char*>(nullptr)) != CURLE_OK ||
            curl_easy_setopt(\1, CURLOPT_CAINFO_BLOB, &bundle) != CURLE_OK) std::abort();
    }"""

    def update(code):
        result, matches = old.subn(new, code)
        if (matches != count or "MMB_CA_FILE" in result or
                result.count("CURLOPT_SSL_VERIFYPEER, 1L") < count or
                result.count("CURLOPT_SSL_VERIFYHOST, 2L") < count):
            raise ValueError(f"Review Android trust inputs in {name}: {matches} file options")
        return (registration if count == 2 else declaration) + result

    for name, count in (("WebURLLoaderManager.cpp", 2), ("WebURLLoaderManagerUtil.cpp", 1),
                        ("websocket/SocketStreamHandleCurl.cpp", 1)):
        patch("mbnet/" + name, update)
