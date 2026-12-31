"""Real Android clipboard, IME actions, page events and native editing controls."""

page = '''<!doctype html><meta charset=utf-8><title>Form-ready</title>
<form action="/submit"><input name="q" id="a" autocomplete="off"
  style="position:fixed;left:5vw;top:20vh;width:90vw;height:55vh"></form>
<input id="b" value="untouched">
<script>
  const field=document.querySelector('#a'), other=document.querySelector('#b');
  const original='a🚀中b', part='🚀中', doubled='a🚀中🚀中b';
  let pastes=0, cuts=0, before=0, changes=0, failed=false, last;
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
    last=e.clipboardData;
    report('copy', e.isTrusted && !last.getData('text/plain') &&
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
        report('refocused',other.value==='untouched' && field.value===original && before===4);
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
    } else if(before===3 || before===4) {
      if (e.inputType!=='deleteByCut') report('cut-type',false);
      if (before===3) { e.preventDefault(); report('keep-cut',field.value===doubled); }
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
    else if(changes===3) report('cut',before===4 && cuts===3 &&
        e.inputType==='deleteByCut' && field.value===original);
    else report('final',changes===4 && before===5 && pastes===5 &&
        e.inputType==='insertFromPaste' && field.value==='测试42' && other.value==='untouched');
  };
</script>'''.encode()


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
    key('置文')
    system_result('原始')
    key('复制')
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
