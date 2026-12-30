"""Verify real Actions downloads with Docker Hub unconfigured and with OCI offline."""
from contextlib import chdir, redirect_stdout
from io import StringIO
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ci"))
import engine_cache
import kernel_store
from kernel_inputs import verify_all
from kernel_store import transfer
from oci.receipts import kit_reference, read_pin


def exercise(target):
    pin = read_pin(target)
    assert pin
    tag = pin["tag"]
    reference = kit_reference(tag, pin["sha256"])
    refused = []

    # Exercise the default path before any private repository has been set up.
    # Leave the Actions API and ZIP verification intact, including extraction.
    with (tempfile.TemporaryDirectory() as tmp, chdir(tmp),
          patch.dict(os.environ, DOCKERHUB_TOKEN=""),
          patch.object(engine_cache, "transfer", side_effect=AssertionError("Unexpected OCI request"))):
        assert engine_cache.load_kit(target, tag, "auto")
        assert list(engine_cache.files(target))
        print("Auto restored verified Actions link inputs without Docker Hub credentials", target, flush=True)

    def unavailable(name, folder, expected, publish=False, local=False):
        # Use the normal ORAS manifest request, with no registry or GitHub credentials.
        assert not publish and not local
        with patch.dict(os.environ):
            os.environ.pop("GH_TOKEN", None)
            os.environ.pop("DOCKERHUB_TOKEN", None)
            try:
                transfer(name, folder, expected, local=True)
            except subprocess.CalledProcessError as error:
                assert error.cmd[:3] == ["oras", "manifest", "fetch"]
                refused.append(name)
                raise
            raise AssertionError("Unexpected response from the reserved port")

    def strict(operation, name):
        refused.clear()
        try:
            operation()
        except subprocess.CalledProcessError:
            assert refused == [name]
            assert not list(Path.cwd().iterdir())
        else:
            raise AssertionError("Hub-only requests must stop on registry failure")

    # Reserve a local port without listening. A different process cannot take it.
    with socket.socket() as port, tempfile.TemporaryDirectory() as tmp, chdir(tmp):
        port.bind(("127.0.0.1", 0))
        endpoint = f"127.0.0.1:{port.getsockname()[1]}/ci/unavailable"
        with (patch.object(kernel_store, "LOCAL", endpoint),
              patch.object(engine_cache, "transfer", unavailable),
              patch.object(kernel_store, "transfer", unavailable),
              patch.dict(os.environ, DOCKERHUB_TOKEN="loopback-only")):
            with (patch.object(engine_cache, "api", side_effect=AssertionError("Unexpected Actions lookup")),
                  patch.object(kernel_store, "api", side_effect=AssertionError("Unexpected Actions lookup"))):
                strict(lambda: engine_cache.load_kit(target, tag, "hub"), reference)
                strict(lambda: kernel_store.restore(target, "hub"), pin["baseline"])
            print("Hub-only mode stopped before any Actions request", target, flush=True)

            refused.clear()
            # Avoid warning annotations for the intentional connection failures.
            with redirect_stdout(StringIO()) as log:
                assert engine_cache.load_kit(target, tag, "auto")
                with patch.object(kernel_store, "fetch", side_effect=AssertionError("Expected a retained archive")):
                    kernel_store.restore(target, "auto")
            assert refused[0] == reference and refused[-1] == pin["baseline"], refused
            for line in log.getvalue().splitlines():
                if not line.startswith("::warning::"):
                    print(line)
            assert list(engine_cache.files(target))
            verify_all(target)
            print("Recovered link inputs and baseline from Actions after OCI connection refusal", target)


if __name__ == "__main__":
    exercise(sys.argv[1])
