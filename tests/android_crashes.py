"""Select this APK's native tombstone lines from Android threadtime output."""
import re


def native_reports(log, package):
    # debuggerd writes the backtrace under its own PID. A page can die before
    # the first UI check ever sees its PID, including a successful auto-retry.
    names = {package, *(f'{package}:page{i}' for i in range(4))}
    reporters = set()
    for line in log.splitlines():
        match = re.match(r'^\S+\s+\S+\s+(\d+)\s+\d+\s+F\s+DEBUG\s*:\s*(.*)$', line)
        if not match:
            continue
        reporter, detail = match.groups()
        if detail.startswith(('*** ***', 'Cmdline:')):
            reporters.discard(reporter)
            if detail.removeprefix('Cmdline: ').strip() in names:
                reporters.add(reporter)
        if reporter in reporters and detail.startswith(('Cmdline:', 'pid:', 'signal ', 'Cause:', '#')):
            yield line


def fault_region(address, marker):
    """Classify debuggerd's marked region without printing paths or absolute addresses."""
    if marker.startswith('--->Fault address falls at '):
        return 'outside mapped regions'
    # Android 14 uses an apostrophe between the high and low 32 bits. The
    # text format prints an inclusive end, followed by file offset and size.
    match = re.fullmatch(r"--->([0-9a-f']+)-([0-9a-f']+) ([r-][w-][x-]) +([0-9a-f]+) +([0-9a-f]+)(?: +(.*))?", marker)
    if not match:
        return None
    low, high, access, offset, size, path = match.groups()
    start, end = (int(value.replace("'", ''), 16) for value in (low, high))
    if not start <= address <= end or end-start+1 != int(size, 16):
        return None
    name = (path or '').split(' (', 1)[0]
    if name.endswith('/libmmb.so'):
        kind = 'browser library'
    elif '/org.minibrowser.mmb.dev-' in name and name.endswith('/base.apk'):
        kind = 'browser APK'
    elif name.endswith('/libndk_translation.so'):
        kind = 'Android translator'
    elif name.startswith(('/system/', '/apex/', '/vendor/')):
        kind = 'Android system'
    elif not name or name.startswith('[anon:'):
        kind = 'anonymous'
    else:
        kind = 'other'
    description = f'{kind}, permissions {access}, region offset {address-start:#x}'
    if kind in ('browser library', 'browser APK'):
        description += f', file offset {int(offset,16)+address-start:#x}'
    return description


def matched_regions(report, summaries):
    # A tombstone slot may already have been recycled. Require the exact
    # process, signal and fault location from the selected logcat record.
    for block in summaries.split('Cmdline: ')[1:]:
        lines = block.strip().splitlines()
        if len(lines) != 4:
            continue
        name, process, signal, marker = lines
        if not re.fullmatch(r'org\.minibrowser\.mmb\.dev(?::page[0-3])?', name):
            continue
        pid = re.match(r'pid: (\d+), tid: \d+,', process)
        fault = re.fullmatch(r'signal (?:11|7) .*fault addr 0x([0-9a-f]+)', signal)
        if not pid or not fault:
            continue
        reporters = [{line.split()[2] for line in report if line.endswith(': '+detail)}
                     for detail in ('Cmdline: '+name, process, signal)]
        if not set.intersection(*reporters):
            continue
        region = fault_region(int(fault[1],16), marker)
        if region:
            yield f'Android browser fault region for PID {pid[1]}: {region}'


# Keep the tombstones on-device. Fetch only these four metadata lines for
# this package, never register contents, memory dumps or full maps.
SUMMARY_FILTER = r'''
        for file in tombstone_[0-9][0-9]; do
            [ -f "$file" ] || continue
            name=$(grep -m1 '^Cmdline: ' "$file")
            case "$name" in
                'Cmdline: org.minibrowser.mmb.dev'|'Cmdline: org.minibrowser.mmb.dev:page'[0-3]) ;;
                *) continue ;;
            esac
            echo "$name"
            grep -m1 '^pid: ' "$file"
            grep -m1 '^signal ' "$file"
            grep -m1 '^--->' "$file"
        done
        exit 0'''


def describe_faults(adb, report):
    summaries = adb('shell', 'cd /data/tombstones || exit 1\n'+SUMMARY_FILTER)
    regions = list(matched_regions(report, summaries))
    for line in regions:
        print(line, flush=True)
    if not regions:
        print('No corresponding browser fault region retained', flush=True)


if __name__ == '__main__':
    # Interleave two reports, then reuse a crash reporter PID. The previous
    # tombstone may be truncated at either end of the bounded crash buffer.
    def entry(pid, text):
        return f'12-30 18:43:07.183  {pid}  {pid} F DEBUG   : {text}'

    sample = [
        entry(34, 'signal 11 (SIGSEGV)'),
        entry(34, 'Cmdline: org.minibrowser.mmb.dev:page0'),
        entry(35, 'Cmdline: org.minibrowser.mmb.dev.other'),
        entry(34, 'pid: 3085, tid: 3330, name: RenderThreadImp'),
        entry(35, 'signal 6 (SIGABRT)'),
        entry(34, 'signal 11 (SIGSEGV)'),
        entry(34, '      #01 pc 0000000000208e30  /system/lib64/libndk_translation.so'),
        entry(34, '*** *** ***'),
        entry(34, 'signal 6 (SIGABRT)'),
        entry(35, 'Cmdline: org.minibrowser.mmb.dev'),
        entry(35, 'signal 11 (SIGSEGV)'),
        entry(35, 'Cmdline: org.minibrowser.mmb.dev:page30'),
        entry(35, '      #02 pc 00000000 other.so'),
    ]
    selected = list(native_reports('\n'.join(sample), 'org.minibrowser.mmb.dev'))
    assert selected == [sample[i] for i in (1, 3, 5, 6, 9, 10)], selected
    print('Verified native crash selection for incomplete, concurrent and reused reporter PIDs')

    pid = 'pid: 7511, tid: 7534, name: Mb132UiThread  >>> org.minibrowser.mmb.dev:page0 <<<'
    sig = 'signal 11 (SIGSEGV), code 2 (SEGV_ACCERR), fault addr 0x00000001234568ac'
    name = 'Cmdline: org.minibrowser.mmb.dev:page0'
    marker = "--->00000001'23456000-00000001'23456fff r--     10000     1000  /data/app/org.minibrowser.mmb.dev-demo/base.apk"
    summary = '\n'.join([name, pid, sig, marker])+'\n'
    report = [entry(34, detail) for detail in (name, pid, sig)]
    wrong = summary.replace('7511','7512')+summary.replace('page0','page2')+summary.replace('568ac','568ad')
    assert list(matched_regions(report, wrong+summary)) == [
        'Android browser fault region for PID 7511: browser APK, permissions r--, region offset 0x8ac, file offset 0x108ac']
    assert not list(matched_regions(report[:-1]+[entry(35,sig)], summary))
    assert fault_region(0x12345999, marker) is None
    assert fault_region(0x23456fff, '--->23456000-23456fff rw- 0 1000').startswith('anonymous,')
    assert fault_region(0x23456fff, '--->23456000-23456fff r-x 0 1000 /system/lib64/libndk_translation.so').startswith('Android translator,')
    assert fault_region(42, '--->Fault address falls at 0000002a before any mapped regions') == 'outside mapped regions'
    import subprocess
    import tempfile
    from pathlib import Path
    with tempfile.TemporaryDirectory() as work:
        path = Path(work)
        (path/'tombstone_00').write_text(summary.replace('page0', 'page01'))
        (path/'tombstone_01.pb').write_text(summary)
        (path/'tombstone_02').write_text('header\n'+summary+'memory contents\n'+pid+'\n')
        assert subprocess.check_output(['sh', '-c', SUMMARY_FILTER], cwd=work, text=True) == summary
    print('Verified marked Android fault mappings, bounds and report identity')
