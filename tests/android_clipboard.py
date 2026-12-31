"""Real Android clipboard, IME actions, page events and native editing controls."""

page = '''<!doctype html><meta charset=utf-8><title>Form-ready</title>
<form action="/submit"><input name="q" id="a" autocomplete="off"
  style="position:fixed;left:5vw;top:20vh;width:90vw;height:55vh"></form>
<input id="b" value="untouched">
<script>
  const field=document.querySelector('#a'), other=document.querySelector('#b');
  const original='a🚀中b', part='🚀中', doubled='a🚀中🚀中b';
  let copies=0, pastes=0, cuts=0, before=0, changes=0, failed=false, last;
  function report(name, ok) {
    if (failed) return;
    failed=!ok;
    document.title=(failed?'Clip-error-':'Clip-')+name+'-end';
  }
  function selected() {
    return field.selectionStart===1 && field.selectionEnd===4;
  }
  field.onfocus=()=>{ if(!changes) document.title='Field-focused'; };
  field.oncopy=e=>{
    if(++copies===1) {
      e.clipboardData.setData('text/plain','ignored');
      e.preventDefault();
      report('cancel-copy',e.isTrusted && selected() && field.value===original);
      return;
    }
    last=e.clipboardData;
    report('copy', copies===2 && e.isTrusted && !last.getData('text/plain') &&
      selected() && field.value===original);
  };
  field.onpaste=e=>{
    ++pastes;
    if (!e.isTrusted || last?.getData('text/plain') ||
        e.clipboardData.getData('text/plain')!==(pastes<=3?part:'测试42'))
      report('data',false);
    last=e.clipboardData;
    if (pastes===2) {
      e.preventDefault();
      report('cancel-paste', before===1 && field.value===doubled);
    }
    if (pastes===4) {
      other.focus();
      setTimeout(()=>{
        report('refocused',other.value==='untouched' && field.value===original && before===5);
        field.focus();
      },100);
    }
  };
  field.oncut=e=>{
    if(!e.isTrusted || !selected() || field.value!==doubled) report('cut',false);
    if(++cuts===1) { e.preventDefault(); report('cancel-cut',before===2); }
  };
  field.onbeforeinput=e=>{
    if(!changes) return;
    if(!e.isTrusted) report('untrusted',false);
    ++before;
    if(before===2) {
      e.preventDefault();
      report('cancel-before',e.inputType==='insertFromPaste' && e.data===part && field.value===doubled);
    } else if(before>=3 && before<=5) {
      if (e.inputType!=='deleteByCut') report('cut-type',false);
      if (before===3) { e.preventDefault(); report('keep-cut',field.value===doubled); }
      if (before===4) {
        // Same text at another offset. A content-only check would delete
        // the wrong occurrence when this handler returns.
        field.setSelectionRange(4,7);
        report('moved',field.value===doubled);
      }
    } else if(e.inputType!=='insertFromPaste' || e.data!==(before===1?part:'测试42')) {
      report('paste-type',false);
    }
  };
  other.onbeforeinput=other.oninput=()=>report('wrong-field',false);
  field.oninput=e=>{
    ++changes;
    if(changes===1) report('ready',field.value===original);
    else if(changes===2) report('pasted',before===1 && pastes===1 &&
        e.inputType==='insertFromPaste' && field.value===doubled);
    else if(changes===3) report('cut',before===5 && cuts===4 &&
        e.inputType==='deleteByCut' && field.value===original);
    else report('final',changes===4 && before===6 && pastes===5 &&
        e.inputType==='insertFromPaste' && field.value==='测试42' && other.value==='untouched');
  };
</script>'''.encode()

shortcuts = '''<!doctype html><meta charset=utf-8><title>Form-ready</title>
<form action="/submit"><input name="q" id="target" autocomplete="off"
  style="position:fixed;left:5vw;top:20vh;width:90vw;height:55vh"></form>
<input id="other" value="untouched">
<script>
  const field=document.querySelector('#target'), other=document.querySelector('#other');
  const original='a🚀中b', part='🚀中';
  const keys='CCXVVXVVVX';
  const actions=['','copy','cut','paste','','cut','paste','','paste','cut'];
  const values=[original,original,'ab',original,original,'ab',original,original,'测试42','测试42'];
  let index=-1, pressed=false, action='', inputs=0, before=0, failed=false;
  let submitting=false, lineBreaks=0;
  function expect(ok, stage) {
    if (!ok && !failed) { failed=true; document.title='Chord-error-'+stage+'-'+index; }
    return ok;
  }
  function report() {
    if (!failed && !pressed && action===actions[index] && field.value===values[index] &&
        before===inputs && inputs===[0,0,1,2,2,3,4,4,5,5][index])
      document.title='Chord-'+(index+1)+'-end';
  }
  function valid(e) {
    const k=keys[index];
    return e.isTrusted && e.ctrlKey && !e.altKey && !e.metaKey && !e.repeat &&
      e.shiftKey===(index===8) && e.keyCode===k.charCodeAt(0) &&
      e.code==='Key'+k && e.key===(index===8?k:k.toLowerCase());
  }
  field.onfocus=()=>{if(index<0) document.title='Field-focused'};
  field.onkeydown=e=>{
    if (e.keyCode===13 && !e.ctrlKey) {
      expect(e.isTrusted && !pressed && !submitting && index===9,'enter');
      submitting=true;
      return;
    }
    expect(!pressed && ++index<keys.length && valid(e),'down');
    pressed=true;
    action='';
    if(index===0 || index===4) e.preventDefault();
    if(index===7) other.focus();
  };
  document.onkeyup=e=>{
    if (e.keyCode===13 && !e.ctrlKey) return;
    expect(pressed && valid(e),'up');
    pressed=false;
    if(index===7) { expect(other.value==='untouched','redirect'); field.focus(); }
    report();
  };
  field.oncopy=field.oncut=field.onpaste=e=>{
    expect(e.isTrusted && pressed && !action && e.type===actions[index],'event');
    action=e.type;
    if(index===9) {
      expect(field.selectionStart===0 && field.selectionEnd===4,'cancel-cut-selection');
      e.preventDefault();
    } else if (action==='paste')
      expect(e.clipboardData.getData('text/plain')===(index===8?'测试42':part),'paste');
    else expect(field.selectionStart===1 && field.selectionEnd===4,'selection');
  };
  other.onpaste=other.onbeforeinput=other.oninput=()=>expect(false,'wrong-target');
  field.form.onsubmit=e=>{
    if(!expect(!failed && !pressed && submitting && lineBreaks===1 && index===9 && inputs===5 && before===5 &&
        field.value==='测试42' && other.value==='untouched','submit')) e.preventDefault();
  };
  field.onbeforeinput=e=>{
    if(index<0) return;
    // InsertNewline in a single-line field dispatches beforeinput, then
    // submits the form without inserting text or emitting another input.
    if(submitting) {
      expect(e.isTrusted && e.inputType==='insertLineBreak' && ++lineBreaks===1,'newline-'+e.inputType);
      return;
    }
    expect(e.isTrusted && ++before===inputs+1 &&
      e.inputType===(action==='cut'?'deleteByCut':'insertFromPaste'),'before');
  };
  field.oninput=e=>{
    if(index<0) { expect(field.value===original,'initial'); return; }
    expect(++inputs===before && e.isTrusted && field.value===values[index] &&
      e.inputType===(action==='cut'?'deleteByCut':'insertFromPaste'),'change');
    report();
  };
</script>'''.encode()


def check_shortcuts(find, tap, ranges, adb):
    def key(label):
        tap(find('测试键'+label, 20, ime=True))

    def verify(number):
        find(f'Chord-{number}-end', 20, stop='Chord-error-')
        print('Android clipboard shortcut checked', number, flush=True)

    def chord(number, *keys):
        adb('shell', 'input', 'keycombination', 'KEYCODE_CTRL_LEFT', *('KEYCODE_'+k for k in keys))
        verify(number)

    def system(expected):
        key('核对')
        find('剪贴-'+expected+'-end', 15, ime=True, stop='剪贴-异常')

    key('原文')
    ranges(5, 5)
    key('反选')
    ranges(1, 4)
    key('置文')
    system('原始')
    chord(1, 'C')  # keydown cancelled
    system('原始')
    chord(2, 'C')
    system('选区')
    key('置文')
    chord(3, 'X')
    ranges(1, 1)
    system('选区')
    chord(4, 'V')
    ranges(4, 4)
    chord(5, 'V')  # keydown cancelled
    key('反选')
    ranges(1, 4)
    key('置文')
    key('连剪贴')  # No delay between IME key events. Must not paste the previous clip.
    verify(7)
    ranges(4, 4)
    system('选区')
    chord(8, 'V')  # keydown moved focus, neither field may receive a paste
    key('全选')
    ranges(0, 5)
    key('置文')
    chord(9, 'SHIFT_LEFT', 'V')
    ranges(4, 4)
    key('全选')
    ranges(0, 4)
    # A repeated X must not issue a second cut. The page cancels the first,
    # so the immediately following V must not replay the old clipboard.
    key('长按剪贴')
    verify(10)
    ranges(0, 4)
    system('原始')
    verify(10)


password = '''<!doctype html><title>Private-ready</title>
<input type="password" value="fixture" autocomplete="off"
  style="position:fixed;left:5vw;top:20vh;width:90vw;height:55vh">
<script>
  const field=document.querySelector('input');
  field.onfocus=()=>document.title='Private-focus';
  let failed=false;
  function fail() { failed=true; document.title='Private-error'; }
  field.oncopy=field.oncut=fail;
  field.onpaste=e=>{
    if(!e.isTrusted || field.value!=='fixture' || e.clipboardData.getData('text/plain')!=='测试42') fail();
  };
  field.oninput=e=>{
    if (failed || e.inputType!=='insertFromPaste' || field.value!=='测试42') fail();
    else document.title='Private-pasted';
  };
</script>'''.encode()


def check_password(visit, find, tap, center, adb, *, shortcuts=False):
    visit('http://127.0.0.1:8765/private-input')
    find('Private-ready')
    left, bottom = center(find('后退'))
    right, top = center(find('访问'))
    adb('shell', 'input', 'tap', str((left+right)//2), str((top+bottom)//2))
    find('Private-focus')
    tap(find('编辑网页文字', 20, button=True))
    tap(find('全选', 20, button=True))
    if shortcuts:
        for key in ('C', 'X', 'V'):
            adb('shell', 'input', 'keycombination', 'KEYCODE_CTRL_LEFT', 'KEYCODE_'+key)
    else:
        tap(find('编辑网页文字', 20, button=True))
        for action in ('复制', '剪切'):
            assert find(action, 20).get('enabled') == 'false', action
        tap(find('粘贴', 20, button=True))
    find('Private-pasted', 20, stop='Private-error')
    print('Android password field kept copy and cut disabled, accepted explicit plain paste', flush=True)


def check(find, tap, ranges):
    def key(name):
        tap(find('测试键'+name, 20, ime=True))

    def page_result(name):
        find('Clip-'+name+'-end', 20, stop='Clip-error-')
        print('Android clipboard page verified', name, flush=True)

    def system_result(name):
        key('核对')
        find('剪贴-'+name+'-end', 15, ime=True, stop='剪贴-异常')
        print('Android clipboard IME observed', name, flush=True)

    def toolbar(name):
        tap(find('编辑网页文字', 20, button=True))
        tap(find(name, 20, button=True))

    key('原文')
    page_result('ready')
    key('反选')
    ranges(1, 4)
    # A multi-item clip must not even dispatch a paste. Any extra event
    # fails the page's data and ordering assertions for the rest of the run.
    key('多项')
    find('已置多项', 15, ime=True)
    key('粘贴')
    key('置文')
    system_result('原始')
    key('复制')
    page_result('cancel-copy')
    system_result('原始')
    toolbar('复制')
    page_result('copy')
    system_result('选区')
    key('定位')
    ranges(1, 1)
    key('粘贴')
    page_result('pasted')
    ranges(4, 4)
    key('纯贴')
    page_result('cancel-paste')
    key('粘贴')
    page_result('cancel-before')
    key('反选')
    ranges(1, 4)
    key('置文')
    key('剪切')
    page_result('cancel-cut')
    system_result('原始')
    key('剪切')
    page_result('keep-cut')
    system_result('选区')
    key('剪切')
    page_result('moved')
    ranges(4, 7)
    key('反选')
    ranges(1, 4)
    key('置文')
    toolbar('剪切')
    page_result('cut')
    ranges(1, 1)
    system_result('选区')
    key('置文')
    key('粘贴')
    page_result('refocused')
    toolbar('全选')
    ranges(0, 5)
    toolbar('粘贴')
    page_result('final')
    ranges(4, 4)
