package org.minibrowser.mmb.testime;

import android.content.ClipData;
import android.content.ClipboardManager;
import android.inputmethodservice.InputMethodService;
import android.text.InputType;
import android.os.SystemClock;
import android.view.KeyEvent;
import android.view.View;
import android.view.inputmethod.EditorInfo;
import android.view.inputmethod.InputConnection;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;

// Disposable AVD only. This keyboard has no permissions, reads no field
// contents and can send only the fixed edits to the browser test field.
public final class TestKeyboard extends InputMethodService {
    private TextView report;
    private String initial="",ranges="";
    private void showRanges(String value) {
        ranges=value;
        if (report!=null) report.setText(initial+" "+ranges);
    }
    @Override public void onStartInput(EditorInfo info,boolean restarting) {
        super.onStartInput(info,restarting);
        initial=target()?"初始-"+info.initialSelStart+"-"+info.initialSelEnd+"-end":"";
        showRanges("");
    }
    @Override public void onUpdateSelection(int oldStart,int oldEnd,int start,int end,int first,int last) {
        super.onUpdateSelection(oldStart,oldEnd,start,end,first,last);
        if (target()) showRanges("选区-"+start+"-"+end+"-"+first+"-"+last+"-end");
    }
    private boolean target() {
        EditorInfo info=getCurrentInputEditorInfo();
        return info!=null && "org.minibrowser.mmb.dev".equals(info.packageName)
            && info.inputType==(InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS)
            && (info.imeOptions & EditorInfo.IME_MASK_ACTION)==EditorInfo.IME_ACTION_DONE;
    }
    @Override public boolean onEvaluateInputViewShown() { return target(); }
    @Override public boolean onEvaluateFullscreenMode() { return false; }
    @Override public View onCreateInputView() {
        LinearLayout keys=new LinearLayout(this);
        keys.setOrientation(LinearLayout.VERTICAL);
        report=new TextView(this);
        report.setText(initial+" "+ranges);
        keys.addView(report);
        LinearLayout row=null;
        String[] names={"拼音","候选","确认","退格","追加","插入","双删","提交",
                        "原文","全选","反选","定位","右选","替换","批选","结束","连打",
                        "置文","复制","剪切","粘贴","纯贴","核对","多项","连剪贴","长按剪贴"};
        for(int i=0;i<names.length;i++) {
            if (i%8==0) {
                row=new LinearLayout(this);
                keys.addView(row,new LinearLayout.LayoutParams(-1,-2));
            }
            int operation=i;
            Button button=new Button(this);
            button.setText(names[i]);
            button.setContentDescription("测试键"+names[i]);
            button.setOnClickListener(v->edit(operation));
            row.addView(button,new LinearLayout.LayoutParams(0,-2,1));
        }
        return keys;
    }
    private static void chord(InputConnection editor,int key,int meta) {
        long now=SystemClock.uptimeMillis();
        KeyEvent down=new KeyEvent(now,now,KeyEvent.ACTION_DOWN,key,0,meta);
        editor.sendKeyEvent(down);
        editor.sendKeyEvent(KeyEvent.changeAction(down,KeyEvent.ACTION_UP));
    }
    private void edit(int operation) {
        InputConnection editor=getCurrentInputConnection();
        if (editor==null || !target()) return;
        switch (operation) {
            case 0: editor.setComposingText("ceshi",1); break;
            case 1: editor.setComposingText("测试",1); break;
            case 2: editor.commitText("测试43",1); break;
            case 3: editor.deleteSurroundingText(1,0); break;
            case 4: editor.commitText("2",1); break;
            case 5:
                editor.commitText("🚀",1);
                editor.commitText("𠮷",0); // Leave the cursor between two surrogate pairs.
                break;
            case 6: editor.deleteSurroundingTextInCodePoints(1,1); break;
            case 7: editor.performEditorAction(EditorInfo.IME_ACTION_DONE); break;
            case 8: editor.commitText("a🚀中b",1); break;
            case 9: editor.performContextMenuAction(android.R.id.selectAll); break;
            case 10: editor.setSelection(4,1); break;
            case 11: editor.setSelection(1,1); break;
            case 12: chord(editor,KeyEvent.KEYCODE_DPAD_RIGHT,KeyEvent.META_SHIFT_ON); break;
            case 13: editor.commitText("X",1); break;
            case 14:
                // Leave the outer batch open while the test reads both views.
                editor.beginBatchEdit();
                editor.beginBatchEdit();
                editor.setSelection(4,1);
                editor.endBatchEdit();
                break;
            case 15: editor.endBatchEdit(); break;
            case 16:
                // Never wait for a frame or for a selection callback between
                // a shortcut and the text that must replace its selection.
                for (int i=0;i<12;i++) {
                    chord(editor,KeyEvent.KEYCODE_A,KeyEvent.META_CTRL_ON);
                    for (char c : "river".toCharArray()) editor.commitText(String.valueOf(c),1);
                    chord(editor,KeyEvent.KEYCODE_DPAD_LEFT,KeyEvent.META_SHIFT_ON);
                    editor.commitText("X",1);
                }
                chord(editor,KeyEvent.KEYCODE_A,KeyEvent.META_CTRL_ON);
                editor.commitText("测试42",1);
                break;
            case 17:
                getSystemService(ClipboardManager.class).setPrimaryClip(
                    ClipData.newHtmlText("fixture","测试42","<b>not the plain text</b>"));
                showRanges("已置文");
                break;
            case 18: editor.performContextMenuAction(android.R.id.copy); break;
            case 19: editor.performContextMenuAction(android.R.id.cut); break;
            case 20: editor.performContextMenuAction(android.R.id.paste); break;
            case 21: editor.performContextMenuAction(android.R.id.pasteAsPlainText); break;
            case 22:
                // Only compare fixed test values. Never display clipboard contents.
                ClipData clip=getSystemService(ClipboardManager.class).getPrimaryClip();
                CharSequence raw=clip==null || clip.getItemCount()!=1 ? null:clip.getItemAt(0).getText();
                showRanges("剪贴-"+(android.text.TextUtils.equals("🚀中",raw)?"选区":
                    android.text.TextUtils.equals("测试42",raw)?"原始":"异常")+"-end");
                break;
            case 23:
                ClipData items=ClipData.newPlainText("fixture","first");
                items.addItem(new ClipData.Item("second"));
                getSystemService(ClipboardManager.class).setPrimaryClip(items);
                showRanges("已置多项");
                break;
            case 24:
                chord(editor,KeyEvent.KEYCODE_X,KeyEvent.META_CTRL_ON);
                chord(editor,KeyEvent.KEYCODE_V,KeyEvent.META_CTRL_ON);
                break;
            case 25:
                long downTime=SystemClock.uptimeMillis();
                KeyEvent cut=new KeyEvent(downTime,downTime,KeyEvent.ACTION_DOWN,
                    KeyEvent.KEYCODE_X,0,KeyEvent.META_CTRL_ON);
                editor.sendKeyEvent(cut);
                editor.sendKeyEvent(KeyEvent.changeTimeRepeat(cut,SystemClock.uptimeMillis(),1));
                editor.sendKeyEvent(KeyEvent.changeAction(cut,KeyEvent.ACTION_UP));
                chord(editor,KeyEvent.KEYCODE_V,KeyEvent.META_CTRL_ON);
                break;
        }
    }
}
