"""Exercise toolbar navigation, script reload and explicit tab recovery on two sites."""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from threading import Thread


class Page(BaseHTTPRequestHandler):
    def do_GET(self):
        route = 'http://' + self.headers['Host'] + self.path
        if route not in self.server.pages:
            return self.send_error(404)
        visit = len(self.server.seen)
        plan = self.server.plan
        if visit >= len(plan) or plan[visit][0] != route:
            self.server.seen.append((route, False))
            return self.send_error(409, 'Unexpected history visit')
        _, label, expected, visible, changes, link, redirect, reload = plan[visit]
        actual = sorted(pair.strip() for header in self.headers.get_all('Cookie', [])
                        for pair in header.split(';') if pair.strip().startswith('book_'))
        ok = actual == sorted(expected)
        self.server.seen.append((route, ok))
        print('Reader history', label, 'expected', len(expected), 'received', len(actual),
              'matched', ok, flush=True)
        # Continue after a request mismatch so a regression shows the complete
        # sequence. Check the exact ordered list of requests at the end.
        action = f'document.title="Read-{label}"'
        if link:
            action = f'const a=document.createElement("a"); a.href={json.dumps(link)}; a.click()'
        elif reload:
            action = 'window.addEventListener("load",()=>location.reload())'
        data = f"""<!doctype html><script>
          const prefs=document.cookie.split(';').map(x=>x.trim()).filter(x=>x.startsWith('book_')).sort();
          if (JSON.stringify(prefs) !== JSON.stringify({json.dumps(sorted(visible))}))
            document.title='Read-error-{label}';
          else {{ {action} }}
        </script>""".encode() if not redirect else b''
        self.send_response(302 if redirect else 200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Content-Length', str(len(data)))
        for cookie in changes:
            self.send_header('Set-Cookie', cookie)
        if redirect:
            self.send_header('Location', redirect)
        self.end_headers()
        self.wfile.write(data)


@contextmanager
def scenario(reverse=None, *, command_line=False):
    with ThreadingHTTPServer(('127.0.0.1', 0), Page) as server:
        port = server.server_port
        if reverse:
            reverse('reverse', 'tcp:8767', f'tcp:{port}')
            port = 8767
        reader, index = f'http://127.0.0.1:{port}', f'http://localhost:{port}'
        kept = ['book_font=serif', 'book_size=large']
        all_rows = kept + ['book_chapter=two']
        lax, other = [kept[1]], ['book_cover=blue']
        server.plan, server.seen = [], []
        steps = []

        def page(url, label, expected, *, visible=None, changes=(), link=None, redirect=None,
                 reload=False, action='visit', start=None):
            if visible is None:
                visible = all_rows if url.startswith(reader+'/') else other
            server.plan.append((url, label, expected, visible, changes, link, redirect, reload))
            if not (link or redirect or reload):
                steps.append((action, start or url, 'Read-'+label, url, len(server.plan)))

        def setting(row, mode='Strict', persistent=True):
            return row+'; Path=/; SameSite='+mode+('; Max-Age=3600' if persistent else '')

        if command_line:
            # A CLI invocation opens one document and has no native toolbar.
            # Exercise the real script path and a second process on the same profile.
            page(reader+'/start', 'start', [], changes=[
                setting(kept[0]), setting(kept[1], 'Lax'), setting(all_rows[2], persistent=False)],
                link=index+'/list')
            page(index+'/list', 'list', [], changes=[setting(other[0])], link=reader+'/script')
            page(reader+'/script', 'arrive-script', lax, reload=True)
            page(reader+'/script', 'script', all_rows, start=reader+'/start')
            page(reader+'/begin', 'begin', kept, visible=kept, redirect=index+'/pass')
            page(index+'/pass', 'pass', [], redirect=reader+'/end')
            page(reader+'/end', 'bounce', lax, visible=kept, reload=True)
            page(reader+'/end', 'script-after-redirect', kept, visible=kept, start=reader+'/begin')
            page(reader+'/end', 'recovered', kept, visible=kept)
        else:
            page(reader+'/start', 'start', [], changes=[setting(kept[0]), setting(kept[1], 'Lax'),
                                                        setting(all_rows[2], persistent=False)])
            page(reader+'/start', 'direct', all_rows, action='refresh')
            page(index+'/list', 'list', [], changes=[setting(other[0])])
            page(reader+'/start', 'back', all_rows, action='back')
            page(index+'/list', 'forward', other, action='forward')
            page(index+'/script', 'open-script', other, link=reader+'/script')
            page(reader+'/script', 'arrive-script', lax, reload=True)
            page(reader+'/script', 'script', all_rows, start=index+'/script')
            page(index+'/link', 'open', other, link=reader+'/read')
            page(reader+'/read', 'linked', lax, start=index+'/link')
            page(reader+'/read', 'toolbar', lax, action='refresh')
            page(reader+'/read', 'repeat', lax, action='refresh')
            page(reader+'/begin', 'begin', all_rows, redirect=index+'/pass')
            page(index+'/pass', 'pass', [], redirect=reader+'/end')
            page(reader+'/end', 'bounce', lax, start=reader+'/begin')
            page(reader+'/end', 'bounce-refresh', lax, action='refresh')
            # A separate address-bar visit to the very same URL is first-party.
            page(reader+'/end', 'typed', all_rows)
            page(reader+'/end', 'typed-refresh', all_rows, action='refresh')
            page(reader+'/end', 'recovered', kept, visible=kept, action='recover')
        server.pages = {item[0] for item in server.plan}
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            yield steps, server.seen
            assert server.seen == [(item[0], True) for item in server.plan], server.seen
        finally:
            server.shutdown()
            print('Reader history requests', len(server.seen), 'of', len(server.plan), flush=True)


if __name__ == '__main__':
    import os
    from pathlib import Path
    import subprocess
    import sys
    from tempfile import TemporaryDirectory

    binary = Path(sys.argv[1]).resolve()
    with TemporaryDirectory() as folder, scenario(command_line=True) as (steps, seen):
        for action, url, title, _, count in steps:
            assert action == 'visit'
            completed = subprocess.run(
                [binary, '--config', Path(folder)/'settings.mmb', '--title', '--require-landlock',
                 '--allow-ip', '127.0.0.1', '--timeout', '18', '--wait-ms', '1700', url],
                cwd=folder, env=dict(os.environ, HOME=folder, LANG='C.UTF-8'), check=True,
                stdout=subprocess.PIPE, text=True, timeout=30)
            print('Linux reader history', completed.stdout.strip(), len(seen), flush=True)
            assert completed.stdout.strip() == title and len(seen) == count, (title, count)
