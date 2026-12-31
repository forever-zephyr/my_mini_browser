"""Four tabs save disjoint notes from the same revision before the next round."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import re
from threading import Condition, Thread
from time import monotonic

from android_cookie_store import observe

rounds = 128
page = r'''<!doctype html><meta charset=utf-8><script>
const owner = OWNER, rounds = ROUNDS, notes = localStorage, session = sessionStorage;
const authors = [0,1,2,3], seen = [0,0,0,0];
const key = n => '笔记-'+n;
const entry = (n,r) => r ? '第 '+r+' 稿 📖 '+n : null;
let failed = false, pending = false, completed = 0;
function check(ok, why) { if (!ok) throw Error(why); }
function fail(error) {
  if (failed) return;
  failed = true;
  document.title = 'Notes-error-'+owner+'-'+error.message;
  fetch('/failed/'+owner+'/'+completed);
}
function verify(r) {
  check(notes.length === (r ? 4 : 0), 'size');
  for (const n of authors) check(notes.getItem(key(n)) === entry(n,r), 'value-'+n);
}
async function advance() {
  if (failed || pending || !seen.every(r => r === completed)) return;
  pending = true;
  verify(completed);
  check(session.getItem('owner') === String(owner), 'session');
  // The listener, not the server, verifies all three peer edits. The server
  // only releases a round when every page has reached the same revision.
  if (completed === rounds) document.title = 'Notes-done-'+owner;
  for (;;) {
    const result = await fetch('/ready/'+owner+'/'+completed, {cache:'no-store'});
    if (result.status === 202) continue;
    check(result.status === 204, 'gate');
    break;
  }
  if (completed === rounds || failed) return;
  completed++;
  notes.setItem(key(owner),entry(owner,completed));
  seen[owner] = completed;
  pending = false;
  advance().catch(fail);
}
try {
  check(session.length === 0, 'initial-session');
  if (owner < 0) {
    verify(rounds);
    document.title = 'Notes-recovered';
  } else {
    verify(0);
    session.setItem('owner', String(owner));
    addEventListener('storage', e => {
      try {
        const n = authors.find(i => e.key === key(i));
        check(n !== undefined && n !== owner && e.storageArea === notes, 'key');
        check(e.url === location.href, 'source');
        check(e.oldValue === entry(n,seen[n]) && e.newValue === entry(n,seen[n]+1), 'sequence-'+n);
        check(notes.getItem(e.key) === e.newValue, 'cache-'+n);
        seen[n]++;
        advance().catch(fail);
      } catch (error) { fail(error); }
    });
    document.title = 'Notes-ready-'+owner;
    advance().catch(fail);
  }
} catch (error) { fail(error); }
</script>'''


class Notes(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        server = self.server
        match = re.fullmatch(r'/(ready|failed)/([0-3])/(\d+)', self.path)
        body = b''
        with server.lock:
            if self.path in ('/notes', '/recover'):
                owner = server.visits.count('/notes') if self.path == '/notes' else -1
                server.visits.append(self.path)
                body = page.replace('OWNER', str(owner)).replace('ROUNDS', str(rounds)).encode()
                status = 200
            elif match:
                role, step = map(int, match.groups()[1:])
                if match[1] == 'failed' or step not in (server.steps[role], server.steps[role]+1) or step > rounds:
                    server.failure = (role, step)
                server.steps[role] = step
                server.lock.notify_all()
                # Opening the remaining tabs may take longer than one fetch.
                ready = server.lock.wait_for(
                    lambda: server.failure or (server.started and min(server.steps) >= step), 3)
                status = 409 if server.failure else 204 if ready else 202
            else:
                status = 404
        self.send_response(status)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        if body:
            self.wfile.write(body)


def exercise(ui):
    origin = 'http://127.0.0.1:8767'
    adb, tap, find = ui.adb, ui.tap, ui.find
    with ThreadingHTTPServer(('127.0.0.1', 0), Notes) as server:
        server.lock, server.started, server.failure = Condition(), False, None
        server.visits, server.steps = [], [-1]*4
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            adb('reverse', 'tcp:8767', f'tcp:{server.server_port}')

            def load():
                index = len(server.visits)
                ui.visit(origin+'/notes')
                find('·  Notes-ready-'+str(index), 45, stop='Notes-error-')

            load()
            ui.fill_tabs(load)
            current = ui.processes()
            ui.memory('four-editors-ready')
            with observe(ui, 'storage') as writers:
                start = monotonic()
                with server.lock:
                    server.started = True
                    server.lock.notify_all()
                    step = 0
                    while step < rounds:
                        progressed = server.lock.wait_for(lambda: server.failure or min(server.steps) > step, 60)
                        if not progressed or server.failure:
                            break
                        step = min(server.steps)
                        if step % 16 == 0:
                            print('Android parallel edits', step, 'seconds', round(monotonic()-start, 1), flush=True)
                tap(find('标签页'))
                titles = [find(f'{n+1}  ·  ').get('text') for n in range(4)]
                print('Android editor states', titles, 'rounds', server.steps, flush=True)
                assert not server.failure and server.steps == [rounds]*4
                assert all(title == f'{n+1}  ·  Notes-done-{n}' for n, title in enumerate(titles))
                assert ui.processes() == current
            assert len(writers) == 4*rounds and set(writers) == {current['host']}
            ui.memory('four-editors-done')
            adb('shell', 'am', 'force-stop', ui.package)
            assert not ui.processes()
            ui.start()
            find('·  Mini Browser', 100)
            ui.visit(origin+'/recover')
            find('·  Notes-recovered', 45, stop='Notes-error-')
            assert server.visits == ['/notes']*4+['/recover']
            print('Four tabs verified', len(writers), 'host writes and', 12*rounds,
                  'peer changes. All notes survived a cold restart.', flush=True)
        finally:
            server.shutdown()
