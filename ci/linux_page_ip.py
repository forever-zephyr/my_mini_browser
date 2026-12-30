"""Route the pinned Linux page loaders through one host-supplied curl policy."""
import re


def apply(patch):
    # The CLI installs the callback once, before mbInit starts any threads.
    # The standalone engine checks use the same objects with no policy.
    registration = """static void (*mmbSocketPolicy)(void*) = nullptr;
extern "C" void mmbPageSocketPolicy(void (*configure)(void*)) {
    mmbSocketPolicy = configure;
}
extern "C" void mmbConfigurePageSocket(void* handle) {
    if (mmbSocketPolicy) mmbSocketPolicy(handle);
}
"""
    declaration = 'extern "C" void mmbConfigurePageSocket(void*);\n'

    def inject(code):
        # Match actual initializations, including the synchronous path, and
        # require the independent TLS verification site for each handle.
        handles = re.findall(r'([\w>.-]+) = curl_easy_init\(\);', code)
        if len(handles) != count or code.count("curl_easy_init(") != count:
            raise ValueError(f"Review Linux page curl initializations in {name}")
        for handle in handles:
            marker = f"curl_easy_setopt({handle}, CURLOPT_SSL_VERIFYPEER, 1L);"
            if code.count(marker) != 1:
                raise ValueError(f"Review Linux page socket setup in {name} for {handle}")
            code = code.replace(marker, f"mmbConfigurePageSocket({handle});\n    " + marker)
        return (registration if count == 2 else declaration) + code

    for name, count in (("WebURLLoaderManager.cpp", 2), ("WebURLLoaderManagerUtil.cpp", 1),
                        ("websocket/SocketStreamHandleCurl.cpp", 1)):
        patch("mbnet/" + name, inject)
