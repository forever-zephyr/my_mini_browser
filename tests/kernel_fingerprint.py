"""Check the production cache key on a disposable copy, without downloading any ZIPs."""
from contextlib import chdir
import os
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ci"))
import kernel_inputs
from engine_cache import fingerprint


def edit_shared_limit(target, tools):
    """Only call in a disposable checkout. Keep the size and timestamp identical."""
    header = Path("core/browser.hpp")
    original = fingerprint(target, tools)
    before = header.read_bytes()
    after = before.replace(b"max_attachment_size = 16 ", b"max_attachment_size = 15 ", 1)
    assert before != after and len(before) == len(after)
    # A new checkout can change timestamps without changing any sources.
    info = header.stat()
    os.utime(header, ns=(info.st_atime_ns, info.st_mtime_ns - 10_000_000_000))
    touched = header.stat()
    assert touched.st_mtime_ns != info.st_mtime_ns and fingerprint(target, tools) == original
    header.write_bytes(after)
    os.utime(header, ns=(touched.st_atime_ns, touched.st_mtime_ns))
    current = header.stat()
    assert (current.st_size, current.st_mtime_ns) == (touched.st_size, touched.st_mtime_ns)
    assert fingerprint(target, tools) != original
    print("Ignored touch and detected same-size shared header edit at identical mtime", target, flush=True)
    return header


def check_inputs(target):
    compiler = {"cc": "first"}
    original = fingerprint(target, compiler)
    assert original != fingerprint(target, {"cc": "next"})
    windows = target == "windows"
    cases = {
        "README.md": False, "features.md": False, "tests/form_history.py": False, "tests/uploads.py": False,
        ".github/workflows/compatibility.yml": False, ".github/workflows/android-ui.yml": False,
        ".github/workflows/linux-kernels.yml": False, "tests/page_files.cpp": False,
        "tests/linux_guest/boot.sh": False, "tests/linux_guest/check.py": False,
        "tests/linux_guest/init.c": False, "tests/linux_guest/fetch.py": False,
        "windows/main.cpp": False, "linux/main.cpp": False, "android/Browser.java": False,
        "windows/page_access.hpp": False, "core/site_files.cpp": False,
        "windows/renderer.inc": False, "windows/channel.hpp": False, "tests/windows_keyboard.py": False,
        "tests/windows_accounts.cpp": False, "tests/windows_accounts.ps1": False,
        "tests/windows_accounts.py": False,
        "tests/site_data.py": False, "tests/windows_ui.py": False, "tests/windows_storage.py": False,
        "android/AndroidManifest.xml": False, "core/webdav.cpp": False,
        "android/host.cpp": False, "android/PageService.java": False,
        "android/page_probe.hpp": False,
        "ci/android_page_trust.py": target == "android", "ci/android_shared_memory.py": target == "android",
        "ci/android_teardown.py": target == "android",
        "ci/android-heap.inc": target == "android", "ci/elf_revision.py": not windows,
        "ci/elf_system.py": not windows, "ci/elf-page.cpp": not windows,
        "ci/ime/TestKeyboard.java": False,
        "ci/android-editing.inc": target == "android", "ci/android-scroll.inc": target == "android",
        "ci/key_modifiers.py": target in ("windows", "android"),
        "ci/auxiliary_links.py": target in ("windows", "android"),
        "ci/document_stop.py": target in ("windows", "android"),
        "tests/pending_document.py": False, "tests/windows_stop.py": False,
        "ci/tab-link.inc": target in ("windows", "android"), "tests/tab_links.py": False,
        "ci/windows_keyboard.py": windows, "ci/windows_menu.py": windows, "ci/windows-pipe.cpp": windows,
        "ci/windows_kernel_network.py": windows, "ci/bridge.py": windows, "ci/kernel.py": windows,
        "tests/todomvc.py": False, "ci/ime/TestSwipe.java": False,
        "ci/notices.py": False, "ci/upgrade/apk.py": False, "ci/kernel_store.py": False,
        "ci/engine_cache.py": True, "ci/oci/receipts.py": False, "tests/kernel_readiness.py": False,
        "ci/install-oci.sh": False, "ci/oci/verify_backup.py": False, "ci/oci/readiness.py": False,
        "ci/oci/verified_kit.py": False,
        ".github/workflows/verify-kernel-hub.yml": False, ".github/workflows/kernel-readiness.yml": False,
        "windows/v8-memory.cpp": windows, ".github/workflows/kernel.yml": windows,
        ".github/workflows/snapshot.yml": windows, ".github/workflows/relink.yml": not windows,
        ".github/workflows/ports.yml": not windows, ".github/workflows/elf-v8.yml": not windows,
        "ci/site-data.inc": True, "ci/form_navigation.py": True, "ci/form-navigation.inc": True,
        "ci/form_upload.py": True, "ci/view_defaults.py": True,
        "ci/file_picker.py": True, "ci/file-picker.inc": True, "core/picked_files.hpp": True,
        "windows/upload.inc": False, "android/UploadSelection.java": False, "tests/file_picker.py": False,
        "android/Pages.java": False, "tests/android_documents.py": False, "tests/upload_reads.py": False,
        "android/cookie-channel.inc": False, ".github/workflows/android-host.yml": False,
        "android/channel-io.inc": False, "android/storage-channel.inc": False,
        "tests/android_storage_channel.cpp": False, "core/storage_records.hpp": True,
        "tests/android_storage.py": False, "tests/android_parallel_storage.py": False,
        "tests/storage_burst.py": False, "core/site_updates.hpp": True,
        "tests/storage_topics.cpp": False, "tests/windows_process.cpp": False,
        "windows/storage_updates.hpp": False, "windows/tabs.inc": False,
        "tests/android_cookie_channel.cpp": False, "tests/android_cookie_writer.c": False,
        "tests/android_cookie_store.py": False,
        "android/AttachmentTransfer.java": False, "android/DavCertificate.java": False,
        "tests/android_ui.py": False, "tests/android_stop.py": False, "tests/android_settings_read.py": False,
        "tests/android_document_write.py": False, "ci/documents/TestSinks.java": False,
        "tests/android_upgrade.py": False, "tests/notices.py": False,
        "tests/kernel_downloads.py": False, "tests/kernel_fingerprint.py": False,
        "tests/kernel_store.py": False, "tests/kernel_oci_edits.py": False,
        "tests/kernel_tls.py": False, "tests/kernel_fallback.py": False,
        "ci/documents/AndroidManifest.xml": False, "ci/documents/TestDocuments.java": False,
        "ci/documents/build.sh": False,
        "ci/elf-network.sh": True, "core/attachment.hpp": True, "core/cookie_store.inc": True,
    }
    pin = f"ci/inputs/link-{target}.json"
    if Path(pin).exists():
        cases[pin] = False

    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        for directory in ("ci", "core", ".github/workflows"):
            shutil.copytree(directory, root/directory, ignore=shutil.ignore_patterns("__pycache__"))
        for name in cases:
            if not (root/name).exists():
                (root/name).parent.mkdir(exist_ok=True, parents=True)
                shutil.copyfile(name, root/name)
        with chdir(root), patch.object(kernel_inputs, "ROOT", root/"ci"):
            assert original == fingerprint(target, compiler), "Incomplete test checkout"
            header = Path("core/browser.hpp")
            saved = header.read_bytes()
            edit_shared_limit(target, compiler)
            header.write_bytes(saved)
            assert original == fingerprint(target, compiler)
            for name, invalidate in cases.items():
                path = Path(name)
                saved = path.read_bytes()
                path.write_bytes(saved + b"\n")
                assert (original != fingerprint(target, compiler)) == invalidate, name
                path.write_bytes(saved)
            # A new module must invalidate even before it appears in a file list.
            new_patch = Path("ci/extra_patch_for_test.py")
            assert not new_patch.exists()
            new_patch.write_text("# extra patch\n", encoding="ascii")
            added = fingerprint(target, compiler)
            assert added != original
            # A rename changes the source path even if the bytes stay the
            # same. Removal must recover the exact pre-addition cache key.
            moved = new_patch.rename("ci/renamed_patch_for_test.py")
            assert fingerprint(target, compiler) not in (added, original)
            moved.rename(new_patch)
            assert fingerprint(target, compiler) == added
            new_patch.unlink()
            assert fingerprint(target, compiler) == original
            for platform in kernel_inputs.TARGETS:
                path = Path(f"ci/inputs/{platform}.tsv")
                saved = path.read_bytes()
                # Preserve the inventory format and change only one input digest.
                row = next(iter(kernel_inputs.read_lock(platform).values()))
                old = row["sha256"].encode("ascii")
                new = (b"1" if old.startswith(b"0") else b"0") + old[1:]
                path.write_bytes(saved.replace(old, new, 1))
                assert (original != fingerprint(target, compiler)) == (platform == target), platform
                path.write_bytes(saved)
            assert original == fingerprint(target, compiler)
    print(f"Verified {target} cache decisions for {len(cases)} edits, patch creation, rename and removal, "
          "three independent baselines and a compiler change", flush=True)


if __name__ == "__main__":
    check_inputs(sys.argv[1])
