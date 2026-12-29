"""Use library-owned EVP contexts in the pinned fork's Blink C++ wrappers."""


def prepare_openssl(root):
    # Keep the enclosing Blink objects' layout while handing only opaque
    # pointers allocated by the linked OpenSSL version to its public API.
    headers = root / "third_party/openssl/openssl/include/openssl"
    for name, ctx in (("digest", "EVP_MD_CTX"), ("cipher", "EVP_CIPHER_CTX")):
        header = headers / (name + ".h")
        code = header.read_text(encoding="utf-8-sig")
        start = code.index("using Scoped" + ctx + " = internal::StackAllocated<")
        end = code.index("BSSL_NAMESPACE_END", start)
        owner = """class alignas(CTX) ScopedCTX {
    CTX* context = CTX_new();
    unsigned char reserved[sizeof(CTX) - sizeof(CTX*)];
public:
    ScopedCTX() { if (!context) __builtin_trap(); }
    ScopedCTX(const ScopedCTX&) = delete;
    ScopedCTX& operator=(const ScopedCTX&) = delete;
    ~ScopedCTX() { CTX_free(context); }
    CTX* get() { return context; }
    void Reset() { if (CTX_reset(context) != 1) __builtin_trap(); }
};
static_assert(sizeof(ScopedCTX) == sizeof(CTX));
""".replace("CTX", ctx)
        header.write_text(code[:start] + owner + code[end:], encoding="utf-8")
    rsa = root / "components/webcrypto/algorithms/rsa.cc"
    code = rsa.read_bytes()
    for old, new in ((b"GetRSA_N(rsa)", b"RSA_get0_n(rsa)"), (b"GetRSA_E(rsa)", b"RSA_get0_e(rsa)")):
        if old not in code:
            raise ValueError("Review the fork's RSA public-key accessors")
        code = code.replace(old, new)
    rsa.write_bytes(code)
