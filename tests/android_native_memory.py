"""Measure only the NDK page processes on the Actions ARM64 Linux runner.

This is a control for the translated Android emulator, not an APK or device
measurement. Each page-check process must still return its final DOM title
and a green rendered center pixel before the test can pass.
"""
from contextlib import ExitStack
from http.server import ThreadingHTTPServer
from pathlib import Path
from queue import Queue
from subprocess import Popen
from tempfile import TemporaryDirectory
from threading import Event, Thread
import os
import platform
import re
import sys
import webapp


def snapshot(label, children):
    samples = []
    for process in children:
        assert process.poll() is None, (label, process.returncode)
        data = Path(f'/proc/{process.pid}/smaps_rollup').read_text()
        stats = dict(re.findall(r'^(Pss|SwapPss|Private_Dirty|Rss):\s+(\d+) kB$', data, re.M))
        assert len(stats) == 4 and int(stats['Pss']) > 0, stats
        samples.append({k: int(v) for k, v in stats.items()})
    assert all(p.poll() is None for p in children)
    totals = {k: sum(row[k] for row in samples) for k in samples[0]}
    print('Native ARM64 NDK KiB', label, totals, samples, flush=True)


class Handler(webapp.Basket):
    def do_GET(self):
        if self.path == '/first':
            return self.reply('text/html', '<!doctype html><title>Session-0</title>')
        if self.path in ('/ready/first', '/ready/peer'):
            group = self.path.split('/')[-1]
            self.server.ready.put(group)
            if not self.server.release[group].wait(10):
                return self.send_error(504)
            return self.reply('text/plain', 'ready')
        super().do_GET()

    def reply(self, mime, text):
        if mime == 'text/html':
            # Preserve the dynamic app's own scripts and assertions. Hold only
            # the final success title until the parent finishes sampling.
            group, title = ('first', 'Session-0') if self.path == '/first' else ('peer', 'History-branch-2')
            text += '''<style>html { background: #00ff00 }</style><script>
                const poll = setInterval(async () => {
                  if (document.title !== "TITLE") return;
                  clearInterval(poll);
                  const response = await fetch("/ready/GROUP");
                  if (response.ok) document.title = "Mini-42";
                }, 20);
            </script>'''.replace('TITLE', title).replace('GROUP', group)
        super().reply(mime, text)


def stop(child):
    if child.poll() is None:
        child.kill()
    child.wait(timeout=5)


if __name__ == '__main__':
    assert os.getenv('GITHUB_ACTIONS') == 'true' and platform.machine() == 'aarch64'
    exe = Path(sys.argv[1]).resolve()
    with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server, ExitStack() as stack:
        server.ready = Queue()
        server.release = {'first': Event(), 'peer': Event()}
        server.repeats, server.split = 1, False
        server.loaded, server.receipts = [], []
        Thread(target=server.serve_forever, daemon=True).start()
        stack.callback(server.shutdown)
        children = []

        def launch(path):
            folder = stack.enter_context(TemporaryDirectory())
            url = f'http://127.0.0.1:{server.server_port}/' + path
            child = Popen([exe, url], cwd=folder, env=dict(os.environ, HOME=folder,
                          TMPDIR=folder, MMB_STORAGE_DIR=folder))
            stack.callback(stop, child)
            children.append(child)

        launch('first')
        assert server.ready.get(timeout=9) == 'first'
        snapshot('one', children)
        for _ in range(3):
            launch('app#limit')
        for _ in range(3):
            assert server.ready.get(timeout=8) == 'peer'
        assert sorted(server.loaded) == sorted(list(webapp.assets)*3) and len(server.receipts) == 3
        snapshot('four', children)
        server.release['peer'].set()
        for peer in children[1:]:
            assert peer.wait(timeout=5) == 0
        snapshot('after-close', children[:1])
        server.release['first'].set()
        assert children[0].wait(timeout=5) == 0 and server.ready.empty()
        print('NDK four page renders, three dynamic POST receipts and clean exits verified')
