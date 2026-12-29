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

    from openssl_compat import prepare_openssl
    prepare_openssl(root)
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
