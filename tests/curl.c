#include <stdio.h>
#include <curl/curl.h>
int main(void) {
    if (curl_global_init(CURL_GLOBAL_DEFAULT)) return 1;
    CURL *handle = curl_easy_init();
    if (!handle) return 2;
    printf("Source-built %s\n", curl_version());
    const curl_version_info_data *v = curl_version_info(CURLVERSION_NOW);
    int ok = (v->features & CURL_VERSION_SSL) && v->libz_version;
    curl_easy_cleanup(handle);
    curl_global_cleanup();
    return ok ? 0 : 3;
}
