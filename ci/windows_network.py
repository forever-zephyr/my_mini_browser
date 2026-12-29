"""Build the same pinned network releases as the ELF hosts with static MSVC CRT."""
from hashlib import sha256
from pathlib import Path
from shutil import copyfile, copytree
import re
import subprocess as sp


def run(*args, cwd=None):
    print("+", *args)
    sp.run(args, cwd=cwd, check=True)


def output(*args):
    return sp.check_output(args, text=True, errors="replace")


net = Path("net").resolve()
for folder in ("licenses", "lib", "include"):
    (net / folder).mkdir(parents=True, exist_ok=True)
pins = dict(re.findall(r"^(\w+)=([a-f0-9]{40})$", Path("ci/elf-network.sh").read_text(), re.M))
for key, repo, license_file in (("tls", "openssl/openssl", "LICENSE.txt"),
                                ("http", "curl/curl", "COPYING"),
                                ("zlib", "madler/zlib", "LICENSE"),
                                ("brotli", "google/brotli", "LICENSE")):
    name = repo.split("/")[1]
    revision = pins[key]
    Path(name).mkdir()
    run("curl.exe", "-fsSL", "--retry", "3", "--retry-all-errors", "--max-time", "180",
        "-o", "src.tar.gz", f"https://codeload.github.com/{repo}/tar.gz/{revision}")
    run("tar.exe", "-xzf", "src.tar.gz", "-C", name, "--strip-components=1",
        *("--exclude=*." + suffix for suffix in ("obj", "lib", "dll", "exe", "a", "o")))
    copyfile(Path(name) / license_file, net / "licenses" / (name + ".txt"))
    with (net / "sources.txt").open("a", encoding="ascii", newline="\n") as sources:
        print(repo, revision, file=sources)


def build(name, targets, *flags, prefix=False):
    folder = name + ("-private" if prefix else "-build")
    opts = ["-G", "Ninja", "-DCMAKE_BUILD_TYPE=MinSizeRel", "-DCMAKE_MSVC_RUNTIME_LIBRARY=MultiThreaded",
            "-DCMAKE_POLICY_DEFAULT_CMP0091=NEW", "-DBUILD_SHARED_LIBS=OFF",
            "-DCMAKE_INSTALL_PREFIX=" + net.as_posix(), "-DCMAKE_INSTALL_LIBDIR=lib"]
    if prefix:
        opts.append("-DCMAKE_C_FLAGS=/FI" + Path("private.h").resolve().as_posix())
    run("cmake", "-S", name, "-B", folder, *opts, *flags)
    run("cmake", "--build", folder, "--parallel", "4", "--target", *targets)
    return Path(folder)


def codec_build(prefix):
    zlib = build("zlib", ["zlibstatic"], "-DZLIB_BUILD_SHARED=OFF", "-DZLIB_BUILD_TESTING=OFF", prefix=prefix)
    brotli = build("brotli", ["brotlidec", "brotlicommon"], "-DBROTLI_BUILD_TOOLS=OFF", prefix=prefix)
    zlib_lib, = zlib.glob("*.lib")
    return [zlib_lib, brotli / "brotlidec.lib", brotli / "brotlicommon.lib"]


def exported(archives):
    symbols = output("llvm-nm", "--defined-only", "--extern-only", "--format=posix", *archives)
    return set(re.findall(r"^([a-zA-Z_]\w*) [A-Z] ", symbols, re.M))


# The kernel and V8 have their own codec symbols. Generate an exact list from
# the MSVC archives, then compile both providers and libcurl with private names.
original = exported(codec_build(False))
# MSVC also emits inline UCRT wrappers (e.g. vsnprintf) in the archives.
# Limit renaming to codec APIs and internal symbols owned by their sources.
zlib_names = set(re.findall(r"^#\s*define\s+(\w+)\s+z_\w+", Path("zlib/zconf.h").read_text(), re.M))
symbols = {s for s in original if s in zlib_names or "Brotli" in s or s in {"z_errmsg", "kCmdLut"}}
print("Other COFF symbols:", sorted(original - symbols))
if original - symbols - {"__local_stdio_printf_options", "snprintf", "vsnprintf"}:
    raise ValueError("Review new public decoder names before changing the prefix list")
assert {"inflate", "BrotliDecoderDecompressStream"} <= symbols, sorted(symbols)
Path("private.h").write_text("".join(f"#define {sym} mmb_net_{sym}\n" for sym in sorted(symbols)))
# gzread.c deliberately undefines the gzgetc fast-path macro immediately
# before defining the exported function. Restore its private function name.
gzread = Path("zlib/gzread.c")
code = gzread.read_bytes()
anchor = b"#  undef gzgetc\n#endif\nint ZEXPORT gzgetc("
assert code.count(anchor) == 1
gzread.write_bytes(code.replace(anchor, b"#  undef gzgetc\n#  define gzgetc mmb_net_gzgetc\n#endif\nint ZEXPORT gzgetc("))
private_libs = codec_build(True)
remaining = symbols & exported(private_libs)
if remaining:
    raise ValueError(f"Unprefixed codec definitions in network archives: {remaining}")
copyfile("private.h", net / "codec-symbols.h")
for lib, name in zip(private_libs, ("zlib", "brotlidec", "brotlicommon"), strict=True):
    copyfile(lib, net / "lib" / (name + ".lib"))
copytree("brotli/c/include/brotli", net / "include/brotli")
copyfile("zlib/zlib.h", net / "include/zlib.h")
copyfile("zlib-private/zconf.h", net / "include/zconf.h")

# VC-WIN64A selects the native static CRT for a no-shared build. Never let
# CMake discover the runner's preinstalled TLS libraries.
run(r"C:\Strawberry\perl\bin\perl.exe", "Configure", "VC-WIN64A", "no-shared", "no-asm",
    "no-tests", "no-module", "no-apps", "no-legacy", "no-autoload-config", "no-dso", "no-engine",
    "--prefix=" + str(net), "--libdir=lib", cwd="openssl")
run("nmake", "/nologo", "/s", "build_libs", cwd="openssl")
for lib in ("libssl.lib", "libcrypto.lib"):
    copyfile(Path("openssl") / lib, net / "lib" / lib)
copytree("openssl/include/openssl", net / "include/openssl", ignore=lambda d, names: [n for n in names if not n.endswith(".h")])
inc = (net / "include").as_posix()
lib = (net / "lib").as_posix()
curl = build("curl", ["libcurl_static"], "-DBUILD_STATIC_LIBS=ON", "-DCURL_STATIC_CRT=ON",
             "-DBUILD_CURL_EXE=OFF", "-DBUILD_EXAMPLES=OFF", "-DBUILD_TESTING=OFF", "-DBUILD_LIBCURL_DOCS=OFF",
             "-DBUILD_MISC_DOCS=OFF", "-DENABLE_CURL_MANUAL=OFF", "-DCURL_USE_PKGCONFIG=OFF",
             *("-DCURL_DISABLE_" + name + "=ON" for name in
               "DICT FILE FTP GOPHER IMAP IPFS LDAP LDAPS MQTT POP3 RTSP SMTP TELNET TFTP".split()),
             "-DCURL_USE_OPENSSL=ON", "-DCURL_USE_SCHANNEL=OFF", "-DOPENSSL_USE_STATIC_LIBS=TRUE",
             f"-DOPENSSL_ROOT_DIR={net.as_posix()}", f"-DOPENSSL_INCLUDE_DIR={inc}",
             f"-DOPENSSL_SSL_LIBRARY={lib}/libssl.lib", f"-DOPENSSL_CRYPTO_LIBRARY={lib}/libcrypto.lib",
             "-DCURL_USE_LIBPSL=OFF", "-DUSE_LIBIDN2=OFF", "-DCURL_USE_LIBSSH2=OFF", "-DUSE_NGHTTP2=OFF",
             "-DCURL_ZLIB=ON", "-DCURL_BROTLI=ON", "-DCURL_ZSTD=OFF", "-DCURL_DISABLE_NTLM=ON",
             f"-DZLIB_INCLUDE_DIR={inc}", f"-DZLIB_LIBRARY={lib}/zlib.lib", f"-DBROTLI_INCLUDE_DIR={inc}",
             f"-DBROTLIDEC_LIBRARY={lib}/brotlidec.lib", f"-DBROTLICOMMON_LIBRARY={lib}/brotlicommon.lib",
             "-DBROTLI_USE_STATIC_LIBS=ON", "-DCURL_CA_BUNDLE=none", "-DCURL_CA_PATH=none", prefix=True)
curl_lib, = (curl / "lib").glob("*.lib")
copyfile(curl_lib, net / "lib/libcurl.lib")
copytree("curl/include/curl", net / "include/curl")
refs = output("llvm-nm", "--undefined-only", curl_lib)
assert "mmb_net_inflate" in refs and "mmb_net_BrotliDecoderDecompressStream" in refs
run("clang-cl", "/nologo", "/MT", "/O1", "/Inet/include", "tests/windows_network.c", "/Fenetwork-check.exe",
    *sorted((net / "lib").glob("*.lib")), "ws2_32.lib", "crypt32.lib", "gdi32.lib", "user32.lib",
    "advapi32.lib", "bcrypt.lib", "normaliz.lib", "iphlpapi.lib")
run("dumpbin", "/dependents", "network-check.exe")
run(str(Path("network-check.exe").resolve()))
with (net / "SHA256SUMS").open("w", encoding="ascii", newline="\n") as sums:
    for path in sorted(net.rglob("*")):
        if path.is_file() and path.name != "SHA256SUMS":
            print(sha256(path.read_bytes()).hexdigest(), " " + path.relative_to(net).as_posix(), file=sums)
