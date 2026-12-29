#define CURL_STATICLIB
#include <curl/curl.h>
#include <openssl/crypto.h>
#include <stdio.h>
#include <string.h>

int main(void) {
    if (curl_global_init(CURL_GLOBAL_DEFAULT)) return 1;
    const curl_version_info_data* v = curl_version_info(CURLVERSION_NOW);
    const int expected = CURL_VERSION_SSL | CURL_VERSION_LIBZ | CURL_VERSION_BROTLI;
    printf("Linked %s, %s\n", curl_version(), OpenSSL_version(OPENSSL_VERSION));
    if (v->version_num != LIBCURL_VERSION_NUM || (v->features & expected) != expected ||
        strcmp(v->version, LIBCURL_VERSION) || LIBCURL_VERSION_NUM != 0x081800 ||
        !v->ssl_version || strcmp(v->ssl_version, "OpenSSL/3.5.10") ||
        !v->libz_version || strcmp(v->libz_version, "1.4") ||
        !v->brotli_version || strcmp(v->brotli_version, "brotli/1.2.1") ||
        v->brotli_ver_num != ((1U << 24) | (2U << 12) | 1U)) return 2;
    int seen = 0;
    for (const char* const* p = v->protocols; *p; ++p) {
        printf("Linked protocol: %s\n", *p);
        if (!strcmp(*p, "https")) seen |= 1;
        else if (!strcmp(*p, "http")) seen |= 2;
        else if (!strcmp(*p, "ws")) seen |= 4;
        else if (!strcmp(*p, "wss")) seen |= 8;
        else return 4;
    }
    curl_global_cleanup();
    return seen == 15 ? 0 : 3;
}
