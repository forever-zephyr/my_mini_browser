#pragma once
#include <windows.h>
#include <wincrypt.h>
#include <string>
#include <string_view>
#include <vector>
#include "../core/browser.hpp"
#pragma comment(lib,"crypt32.lib")

namespace page_trust {
// Only public X.509 certificates cross the process boundary. Re-encode the
// selected PEM blocks, discarding comments and rejecting other record types.
// curl/OpenSSL still validates the remote certificate chain and hostname.
inline bool certificates(std::string_view source,std::string& out) {
    constexpr std::string_view begin="-----BEGIN CERTIFICATE-----",end="-----END CERTIFICATE-----";
    constexpr DWORD format=CRYPT_STRING_BASE64HEADER|CRYPT_STRING_NOCR;
    std::string result;
    while (true) {
        auto start=source.find("-----BEGIN ");
        if (start==source.npos) break;
        source.remove_prefix(start);
        if (!source.starts_with(begin)) return false;
        source.remove_prefix(begin.size());
        auto finish=source.find(end);
        if (!finish || finish==source.npos) return false;
        auto body=source.substr(0,finish);
        if (body.find_first_not_of("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/= \t\r\n")!=body.npos)
            return false;
        std::vector<BYTE> der(body.size());
        DWORD bytes=DWORD(der.size());
        if (!CryptStringToBinaryA(body.data(),DWORD(body.size()),CRYPT_STRING_BASE64|CRYPT_STRING_STRICT,
                                   der.data(),&bytes,nullptr,nullptr)) return false;
        auto cert=CertCreateCertificateContext(X509_ASN_ENCODING,der.data(),bytes);
        if (!cert) return false;
        CertFreeCertificateContext(cert);
        DWORD length{};
        if (!CryptBinaryToStringA(der.data(),bytes,format,nullptr,&length) || !length ||
            length-1>mini::max_attachment_size-result.size()) return false;
        auto offset=result.size();
        result.resize(offset+length);
        if (!CryptBinaryToStringA(der.data(),bytes,format,result.data()+offset,&length)) return false;
        result.resize(offset+length);
        source.remove_prefix(finish+end.size());
    }
    if (result.empty()) return false;
    out.swap(result);
    return true;
}

// Read once before any window or renderer starts, so a later tab never
// changes the trust source during a running browser session.
inline bool load(std::string& out) try {
    out.clear();
    SetLastError(ERROR_SUCCESS);
    DWORD length=GetEnvironmentVariableW(L"MMB_CA_FILE",nullptr,0);
    if (!length) return GetLastError()==ERROR_ENVVAR_NOT_FOUND || GetLastError()==ERROR_SUCCESS;
    std::wstring path(length,0);
    if (GetEnvironmentVariableW(L"MMB_CA_FILE",path.data(),length)!=length-1) return false;
    if (!path[0]) return true;
    struct File {
        HANDLE handle;
        ~File() { if (handle!=INVALID_HANDLE_VALUE) CloseHandle(handle); }
    } file{CreateFileW(path.c_str(),GENERIC_READ,FILE_SHARE_READ,nullptr,OPEN_EXISTING,0,nullptr)};
    LARGE_INTEGER size{};
    if (file.handle==INVALID_HANDLE_VALUE || GetFileType(file.handle)!=FILE_TYPE_DISK ||
        !GetFileSizeEx(file.handle,&size) || size.QuadPart<=0 || size.QuadPart>mini::max_attachment_size)
        return false;
    std::string input(size.LowPart,0);
    DWORD read{};
    return ReadFile(file.handle,input.data(),size.LowPart,&read,nullptr) && read==size.LowPart
        && certificates(input,out);
} catch (...) {
    return false;
}
}
