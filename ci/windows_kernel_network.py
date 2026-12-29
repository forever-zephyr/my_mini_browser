"""Use the network headers and archives produced by the Windows source job."""
from hashlib import sha256
from pathlib import Path
from shutil import copytree, rmtree
import re


def fingerprint(net):
    pins = dict(re.findall(r"^(\w+)=([a-f0-9]{40})$", Path("ci/elf-network.sh").read_text(), re.M))
    expected = {"openssl/openssl": pins["tls"], "curl/curl": pins["http"],
                "madler/zlib": pins["zlib"], "google/brotli": pins["brotli"]}
    if dict(line.split() for line in (net / "sources.txt").read_text().splitlines()) != expected:
        raise ValueError("The Windows network archive does not match the pinned sources")
    return sha256((net / "SHA256SUMS").read_bytes()).hexdigest()


def prepare(root):
    net = Path("net")
    identity = fingerprint(net)
    # The fork explicitly includes third_party/libcurl/include/curl/curl.h.
    # Replace that entire header tree, including multi.h and the option enums.
    curl = root / "third_party/libcurl/include/curl"
    rmtree(curl)
    copytree(net / "include/curl", curl)

    # Blink uses a small C++ compatibility layer in the fork's header tree.
    # OpenSSL 3 owns the opaque objects. Never pass stack storage sized by
    # the previous version of OpenSSL to a new library.
    headers = root / "third_party/openssl/openssl/include/openssl"
    for name, ctx in (("digest", "EVP_MD_CTX"), ("cipher", "EVP_CIPHER_CTX")):
        header = headers / (name + ".h")
        code = header.read_text(encoding="utf-8-sig")
        start = code.index("using Scoped" + ctx + " = internal::StackAllocated<")
        end = code.index("BSSL_NAMESPACE_END", start)
        owner = """class ScopedCTX {
    CTX* context = CTX_new();
public:
    ScopedCTX() { if (!context) __builtin_trap(); }
    ScopedCTX(const ScopedCTX&) = delete;
    ScopedCTX& operator=(const ScopedCTX&) = delete;
    ~ScopedCTX() { CTX_free(context); }
    CTX* get() { return context; }
    void Reset() { if (CTX_reset(context) != 1) __builtin_trap(); }
};
""".replace("CTX", ctx)
        header.write_text(code[:start] + owner + code[end:], encoding="utf-8")
    rsa = root / "components/webcrypto/algorithms/rsa.cc"
    code = rsa.read_bytes()
    for old, new in ((b"GetRSA_N(rsa)", b"RSA_get0_n(rsa)"), (b"GetRSA_E(rsa)", b"RSA_get0_e(rsa)")):
        if old not in code:
            raise ValueError("Review the fork's RSA public-key accessors")
        code = code.replace(old, new)
    rsa.write_bytes(code)
    return identity


def verify_shards(identity):
    for index in range(20):
        archive = Path("combined") / f"kernel{index}"
        if archive.with_suffix(".network").read_text().strip() != identity:
            raise ValueError(f"Network inputs changed, rebuild {archive}")
        if any(line.lower().startswith(("third_party/openssl/", "third_party/libcurl/"))
               for line in archive.with_suffix(".txt").read_text().splitlines()):
            raise ValueError(f"Legacy network implementation in {archive}")
    print("All twenty source lists exclude the old network implementations:", identity)
