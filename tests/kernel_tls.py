"""Run the production ORAS client against a disposable private HTTPS registry."""
from contextlib import contextmanager
from io import BytesIO
import json
import os
from pathlib import Path
import secrets
import ssl
import subprocess
import time
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

import kernel_store


@contextmanager
def private_registry(root):
    assert not any(os.getenv(k) for k in ("GH_TOKEN", "GITHUB_TOKEN", "DOCKERHUB_TOKEN"))
    endpoint, owner, repo = kernel_store.LOCAL.split("/")
    assert endpoint == "127.0.0.1:5083"
    cert = root / "server.pem"
    password = secrets.token_hex(24)
    subprocess.run(["openssl", "req", "-x509", "-nodes", "-newkey", "rsa:2048", "-days", "1",
                    "-subj", "/CN=127.0.0.1", "-addext", "subjectAltName=IP:127.0.0.1",
                    "-keyout", root / "server.key", "-out", cert], check=True, capture_output=True)
    subprocess.run(["htpasswd", "-iBc", root / "users", owner], input=password + "\n",
                   text=True, check=True, capture_output=True)
    config = root / "registry.yml"
    config.write_text(f"""version: 0.1
log:
  level: error
storage:
  filesystem:
    rootdirectory: {root}/data
auth:
  htpasswd:
    realm: Temporary OCI
    path: {root}/users
http:
  addr: {endpoint}
  tls:
    certificate: {cert}
    key: {root}/server.key
  debug:
    addr: 127.0.0.1:5093
""")
    server = subprocess.Popen(["registry", "serve", str(config)], env=dict(os.environ, OTEL_TRACES_EXPORTER="none"))
    try:
        url = f"https://{endpoint}/v2/"
        context = ssl.create_default_context(cafile=str(cert))
        for _ in range(100):
            if server.poll() is not None:
                raise RuntimeError("Registry stopped before initialization")
            try:
                with urlopen(url, timeout=1, context=context):
                    raise AssertionError("Anonymous registry access succeeded")
            except HTTPError as error:
                assert error.code == 401 and error.headers["WWW-Authenticate"].lower().startswith("basic ")
                error.close()
                break
            except URLError as error:
                if not isinstance(error.reason, ConnectionRefusedError):
                    raise
                time.sleep(.1)
        else:
            raise TimeoutError("Registry did not start")
        print("Verified loopback TLS and HTTP 401 for anonymous registry access", flush=True)

        # Distribution has no Docker Hub management API. Supply only those
        # two metadata responses locally. Login and all layer traffic use ORAS.
        def metadata(request, timeout):
            base = "https://hub.docker.com/v2/"
            if request.full_url == base + "auth/token":
                assert request.get_method() == "POST"
                assert json.loads(request.data) == {"identifier": owner, "secret": password}
                return BytesIO(b'{"access_token":"test-response"}')
            assert request.full_url == base + f"namespaces/{owner}/repositories/{repo}"
            assert request.get_method() == "GET" and request.get_header("Authorization") == "Bearer test-response"
            return BytesIO(json.dumps(dict(namespace=owner, name=repo, is_private=True)).encode())

        run = subprocess.run
        configs = set()
        def checked_run(args, **kwargs):
            assert args[0] == "oras" and "--insecure" not in args and "--plain-http" not in args
            assert not {"GH_TOKEN", "GITHUB_TOKEN", "DOCKERHUB_TOKEN"}.intersection(kwargs["env"])
            path = Path(args[args.index("--registry-config") + 1])
            if args[1] == "login":
                assert args[-1] == endpoint and "--password-stdin" in args and not path.exists()
                assert kwargs["input"] == password.encode()
                configs.add(path)
            else:
                assert path in configs and path.is_file() and "input" not in kwargs
                assert any(str(arg).startswith(kernel_store.LOCAL + sep) for arg in args for sep in (":", "@"))
            if args[1:3] == ["manifest", "fetch"]:
                # Let the missing-tag test distinguish registry responses from
                # connection, certificate or authentication failures.
                kwargs["stderr"] = subprocess.PIPE
            return run(args, **kwargs)

        with (patch.object(kernel_store, "HUB", kernel_store.LOCAL),
              patch.object(kernel_store.urllib.request, "urlopen", metadata),
              patch.object(subprocess, "run", checked_run),
              patch.dict(os.environ, SSL_CERT_FILE=str(cert), DOCKERHUB_USERNAME=owner, DOCKERHUB_TOKEN=password)):
            yield
        assert configs and all(not path.parent.exists() for path in configs)
        print("Verified ORAS authentication and cleanup of", len(configs), "temporary configs", flush=True)
    finally:
        server.terminate()
        server.wait(timeout=15)
