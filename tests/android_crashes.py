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
