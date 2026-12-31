package org.minibrowser.mmb.testime;

import android.inputmethodservice.InputMethodService;
import android.text.InputType;
import android.os.SystemClock;
import android.view.KeyEvent;
import android.view.View;
import android.view.inputmethod.EditorInfo;
import android.view.inputmethod.InputConnection;
import android.widget.Button;
import android.widget.LinearLayout;

// Disposable AVD only. This keyboard has no permissions, reads no field
// contents and can send only the fixed edits to the browser test field.
public final class TestKeyboard extends InputMethodService {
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
        LinearLayout row=null;
        String[] names={"拼音","候选","确认","退格","追加","插入","双删","提交",
                        "原文","全选","反选","定位","右选","替换"};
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
            case 12:
                long now=SystemClock.uptimeMillis();
                KeyEvent right=new KeyEvent(now,now,KeyEvent.ACTION_DOWN,KeyEvent.KEYCODE_DPAD_RIGHT,
                    0,KeyEvent.META_SHIFT_ON);
                editor.sendKeyEvent(right);
                editor.sendKeyEvent(KeyEvent.changeAction(right,KeyEvent.ACTION_UP));
                break;
            case 13: editor.commitText("X",1); break;
        }
    }
}
