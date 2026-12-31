"""Run a disposable TLS mod_dav_fs endpoint for the CLI and Android UI."""
from contextlib import contextmanager
from pathlib import Path
from subprocess import Popen, run
from tempfile import TemporaryDirectory
import os
import secrets
import socket
import sys
import time

@contextmanager
def apache(root, *, address="127.0.0.1"):
    # The only non-loopback test uses a private, two-interface namespace.
    if address != "127.0.0.1" and (address != "192.0.2.1" or
            {name for _, name in socket.if_nameindex()} != {"lo", "mmbtap"}):
        raise ValueError("WebDAV test must run on loopback or the isolated VM link")
    share = root / "share"
    share.mkdir()
    with socket.socket() as sock:
        sock.bind((address, 0))
        port = sock.getsockname()[1]
    # Export only the disposable CA's public certificate to clients. The
    # server's end-entity certificate covers the IPv4 address, not localhost.
    def openssl(*args):
        run(["openssl", *args], cwd=root, check=True, capture_output=True)
    openssl("req", "-x509", "-nodes", "-newkey", "rsa:2048", "-keyout", "ca-key.pem",
            "-out", "root.pem", "-days", "1", "-subj", "/CN=Temporary WebDAV CA",
            "-addext", "basicConstraints=critical,CA:TRUE",
            "-addext", "keyUsage=critical,keyCertSign,cRLSign")
    openssl("req", "-new", "-nodes", "-newkey", "rsa:2048", "-keyout", "key.pem",
            "-out", "server.csr", "-subj", "/CN=" + address)
    (root / "extensions").write_text("basicConstraints=critical,CA:FALSE\nextendedKeyUsage=serverAuth\n"
                                     f"subjectAltName=IP:{address}\n")
    openssl("x509", "-req", "-in", "server.csr", "-CA", "root.pem", "-CAkey", "ca-key.pem",
            "-set_serial", "42", "-days", "1", "-extfile", "extensions", "-out", "server.pem")
    password = secrets.token_hex(20)
    digest = run(["openssl", "passwd", "-apr1", "-stdin"], input=password + "\n",
                 text=True, capture_output=True, check=True).stdout.strip()
    (root / "users").write_text("browser:" + digest + "\n")
    modules = "mpm_event authn_core authn_file authz_core authz_user auth_basic dav dav_fs ssl"
    loads = "\n".join(f"LoadModule {m}_module /usr/lib/apache2/modules/mod_{m}.so" for m in modules.split())
    config = root / "httpd.conf"
    config.write_text(f"""ServerRoot "{root}"
ServerName {address}
Listen {address}:{port}
PidFile httpd.pid
ErrorLog errors.log
CustomLog requests.log "%m %U %>s"
CustomLog clients.log "%a %m %U %>s"
{loads}
DavLockDB "{root}/dav"
DocumentRoot "{share}"
SSLEngine on
SSLCertificateFile "{root}/server.pem"
SSLCertificateKeyFile "{root}/key.pem"
<Directory "{share}">
    Dav On
    AuthType Basic
    AuthName "Isolated test"
    AuthBasicProvider file
    AuthUserFile "{root}/users"
    Require valid-user
</Directory>
""")
    env = dict(os.environ, MMB_DAV_URL=f"https://{address}:{port}/settings.mmb",
               MMB_DAV_USER="browser", MMB_DAV_PASSWORD=password, MMB_CA_FILE=str(root / "root.pem"))

    server = Popen(["/usr/sbin/apache2", "-f", str(config), "-DFOREGROUND"], cwd=root, start_new_session=True)
    try:
        for i in range(100):
            if server.poll() is not None:
                raise RuntimeError("Apache exited during startup")
            try:
                with socket.create_connection((address, port), timeout=1):
                    break
            except OSError:
                time.sleep(.1)
        else:
            raise TimeoutError("Apache did not listen")
        yield env, share / "settings.mmb", port
    except Exception:
        if (root / "errors.log").exists():
            print((root / "errors.log").read_text()[-1500:])
        raise
    finally:
        if server.poll() is None:
            server.terminate()
            server.wait(timeout=10)


if __name__ == "__main__":
    import site_data
    app = Path(sys.argv[1]).resolve()
    with TemporaryDirectory() as temp, apache(Path(temp)) as (env, remote, dav_port):
        root = Path(temp)

        def cli(profile, *args, conflict=False):
            result = run([app, "--config", profile, *args], env=env, cwd=root,
                         text=True, capture_output=True, timeout=40)
            if conflict:
                assert result.returncode == 2 and "conflict" in result.stderr.lower(), result
            else:
                assert result.returncode == 0, result
            return result.stdout

        a, b = root / "a", root / "b"
        cli(a, "--bookmark", "example.org/中文", "--push")
        assert a.read_bytes() == remote.read_bytes()
        assert cli(b, "--pull", "--list") == "https://example.org/中文\n"
        old = b.read_bytes()
        cli(a, "--home", "example.org/docs", "--zoom", "125", "--push")
        assert remote.read_bytes() == a.read_bytes() != old
        cli(b, "--push", conflict=True)
        assert b.read_bytes() == old and remote.read_bytes() == a.read_bytes()
        cli(b, "--pull")
        assert a.read_bytes() == b.read_bytes() == remote.read_bytes()
        print("Apache mod_dav_fs HTTPS create, read, update, stale conflict and refresh passed")
        with site_data.site() as page:
            # Only the new page process gets the TCP port selection. The host
            # must be able to fetch a fresh profile from the separate DAV port.
            assert dav_port != page.server_port
            fresh = root / "fresh" / "settings.mmb"
            url = f"http://127.0.0.1:{page.server_port}/empty"
            assert cli(fresh, "--pull", "--allow-tcp-port", str(page.server_port),
                       "--title", url) == "Storage-empty\n"
            assert fresh.read_bytes() == remote.read_bytes() and page.visits == ["empty"]
            print("Host DAV pull and page-only TCP restriction verified on separate ports")
            tcp = root / "tcp" / "settings.mmb"
            assert cli(tcp, "--pull", "--tcp-only", "--allow-tcp-port", str(page.server_port),
                       "--title", url) == "Storage-empty\n"
            assert tcp.read_bytes() == remote.read_bytes() and page.visits == ["empty", "empty"]
            print("Host DAV pull verified alongside TCP-only page sockets and a separate allowed port")
        with site_data.site("127.0.0.2") as page:
            isolated = root / "ip" / "settings.mmb"
            url = f"http://127.0.0.2:{page.server_port}/empty"
            assert cli(isolated, "--pull", "--tcp-only", "--allow-ip", "127.0.0.2",
                       "--allow-tcp-port", str(page.server_port), "--title", url) == "Storage-empty\n"
            assert isolated.read_bytes() == remote.read_bytes() and page.visits == ["empty"]
            print("Host DAV pull used 127.0.0.1 with page IP restricted to 127.0.0.2")
