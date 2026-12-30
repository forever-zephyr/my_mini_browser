"""Apply the same network verification rules on every source platform."""
import re


def secure_sources(root, windows):
    for file, count in (("WebURLLoaderManager.cpp", 2), ("WebURLLoaderManagerUtil.cpp", 1),
                        ("websocket/SocketStreamHandleCurl.cpp", 1)):
        source = root / "mbnet" / file
        code = source.read_bytes()
        trust = rb'    if (const char* bundle = std::getenv("MMB_CA_FILE"); bundle && *bundle) curl_easy_setopt(\1, CURLOPT_CAINFO, bundle);'
        code = b"#include <cstdlib>\n" + code.removeprefix(b"\xef\xbb\xbf")
        if windows:
            # All three clients use the same immutable copy. Do not replace a
            # requested bundle with the system trust store on a setup error.
            if file == "WebURLLoaderManager.cpp":
                code = b'''#include <cstddef>
extern "C" {
const void* mmbTrustData = nullptr;
size_t mmbTrustSize = 0;
void mmbPageTrust(const void* data, size_t size) {
    mmbTrustData = data;
    mmbTrustSize = size;
}
}
''' + code
            else:
                code = b'''#include <cstddef>
extern "C" const void* mmbTrustData;
extern "C" size_t mmbTrustSize;
''' + code
            trust = rb'''    if (mmbTrustSize) {
        curl_blob bundle{const_cast<void*>(mmbTrustData), mmbTrustSize, CURL_BLOB_NOCOPY};
        if (curl_easy_setopt(\1, CURLOPT_CAINFO_BLOB, &bundle) != CURLE_OK) std::abort();
    } else curl_easy_setopt(\1, CURLOPT_SSL_OPTIONS, (long)CURLSSLOPT_NATIVE_CA);'''
        code, peers = re.subn(rb"curl_easy_setopt\(([^,\n]+), CURLOPT_SSL_VERIFYPEER, false\);[^\n]*",
                              rb"curl_easy_setopt(\1, CURLOPT_SSL_VERIFYPEER, 1L);\n" + trust, code)
        if peers != count or code.count(b"CURLOPT_SSL_VERIFYHOST, FALSE") != count:
            raise ValueError(f"Unexpected TLS defaults in {file}")
        code = code.replace(b"CURLOPT_SSL_VERIFYHOST, FALSE", b"CURLOPT_SSL_VERIFYHOST, 2L")
        code = code.replace(b"CURLOPT_VERBOSE, 1)", b"CURLOPT_VERBOSE, 0L)")
        code = code.replace(b"CURLOPT_REDIR_PROTOCOLS, kAllowedProtocols",
                            b"CURLOPT_REDIR_PROTOCOLS, (long)(CURLPROTO_HTTP | CURLPROTO_HTTPS)")
        source.write_bytes(code)
    # The original has an intentional invalid write in place of Abseil's handler.
    # Use throw_delegate.cc from the V8 build and keep the rest of the parser.
    parser = root / "third_party/liburlpattern/url_parse.cc"
    data = parser.read_bytes().replace(b"\r\n", b"\n")
    stub = b"void absl::base_internal::ThrowStdOutOfRange(char const*)\n{\n    *(int*)1 = 1;\n}"
    if data.count(stub) != 1:
        raise ValueError("Unexpected Abseil fallback")
    parser.write_bytes(data.replace(stub, b""))
