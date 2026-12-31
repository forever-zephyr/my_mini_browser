package org.minibrowser.mmb.testime;

import android.app.Activity;
import android.app.Instrumentation;
import android.app.UiAutomation;
import android.os.Bundle;
import android.os.SystemClock;
import android.view.InputDevice;
import android.view.KeyCharacterMap;
import android.view.KeyEvent;
import android.view.MotionEvent;

// The emulator shell's two separate input commands can be delayed arbitrarily
// between release and stop. Send the whole sequence on one device timeline.
public final class TestSwipe extends Instrumentation {
    private Bundle args;

    @Override public void onCreate(Bundle arguments) {
        args=arguments;
        start();
    }
    private void send(UiAutomation ui,long down,int ms,int action,int x,int y) {
        MotionEvent e=MotionEvent.obtain(down,down+ms,action,x,y,0);
        e.setSource(InputDevice.SOURCE_TOUCHSCREEN);
        inject(ui,e);
    }
    private void inject(UiAutomation ui,MotionEvent e) {
        try {
            if (!ui.injectInputEvent(e,false)) throw new IllegalStateException("Input rejected");
        } finally { e.recycle(); }
    }
    private void pinch(UiAutomation ui,int x,int y,int from,int to,int dx,int dy) {
        MotionEvent.PointerProperties[] ids=new MotionEvent.PointerProperties[2];
        MotionEvent.PointerCoords[] points=new MotionEvent.PointerCoords[2];
        for (int i=0;i<2;i++) {
            ids[i]=new MotionEvent.PointerProperties();
            ids[i].id=i;
            ids[i].toolType=MotionEvent.TOOL_TYPE_FINGER;
            points[i]=new MotionEvent.PointerCoords();
            points[i].pressure=1;
            points[i].size=1;
        }
        long down=SystemClock.uptimeMillis()-180;
        int second=1<<MotionEvent.ACTION_POINTER_INDEX_SHIFT;
        for (int i=0;i<=12;i++) {
            int action=MotionEvent.ACTION_MOVE;
            if (i==0) action=MotionEvent.ACTION_DOWN;
            if (i==1) action=MotionEvent.ACTION_POINTER_DOWN|second;
            if (i==11) action=MotionEvent.ACTION_POINTER_UP|second;
            if (i==12) action=MotionEvent.ACTION_UP;
            float progress=Math.min(1,Math.max(0,(i-1)/10f));
            float radius=from+(to-from)*progress;
            for (int j=0;j<2;j++) {
                points[j].x=x+dx*progress+(j==0?-radius:radius);
                points[j].y=y+dy*progress;
            }
            int count=i==0 || i==12 ? 1 : 2;
            inject(ui,MotionEvent.obtain(down,down+15*i,action,count,ids,points,0,0,
                1,1,0,0,InputDevice.SOURCE_TOUCHSCREEN,0));
        }
    }
    private void key(UiAutomation ui,int code,int modifiers) {
        long now=SystemClock.uptimeMillis();
        KeyEvent down=new KeyEvent(now,now,KeyEvent.ACTION_DOWN,code,0,modifiers,
            KeyCharacterMap.VIRTUAL_KEYBOARD,0,0,InputDevice.SOURCE_KEYBOARD);
        if (!ui.injectInputEvent(down,false) ||
            !ui.injectInputEvent(KeyEvent.changeAction(down,KeyEvent.ACTION_UP),false))
            throw new IllegalStateException("Keyboard event rejected");
    }
    @Override public void onStart() {
        String mode=args.getString("mode");
        if ("rename".equals(mode)) {
            // Queue the same shortcut, fixed title and submit in one burst.
            // Separate adb processes would let Blink paint between keys.
            UiAutomation ui=getUiAutomation();
            key(ui,KeyEvent.KEYCODE_A,KeyEvent.META_CTRL_ON|KeyEvent.META_CTRL_LEFT_ON);
            for (int code : new int[]{KeyEvent.KEYCODE_R,KeyEvent.KEYCODE_I,KeyEvent.KEYCODE_V,
                                      KeyEvent.KEYCODE_E,KeyEvent.KEYCODE_R,KeyEvent.KEYCODE_ENTER})
                key(ui,code,0);
            finish(Activity.RESULT_OK,new Bundle());
            return;
        }
        int x=Integer.parseInt(args.getString("x"));
        int from=Integer.parseInt(args.getString("from"));
        int to=Integer.parseInt(args.getString("to"));
        if ("taps".equals(mode)) {
            UiAutomation ui=getUiAutomation();
            int gap=Integer.parseInt(args.getString("gap"));
            int offset=Integer.parseInt(args.getString("dx"));
            int drag=Integer.parseInt(args.getString("drag","0"));
            boolean cancel=Boolean.parseBoolean(args.getString("cancel"));
            // Preserve event times even when the emulator is slow. A real
            // pause also lets GestureDetector expire the first tap if needed.
            long down=SystemClock.uptimeMillis()-24;
            send(ui,down,0,MotionEvent.ACTION_DOWN,x,from);
            send(ui,down,24,MotionEvent.ACTION_UP,x,from);
            SystemClock.sleep(gap);
            long second=down+gap;
            send(ui,second,0,MotionEvent.ACTION_DOWN,x+offset,to);
            if (drag!=0) send(ui,second,12,MotionEvent.ACTION_MOVE,x+offset,to+drag/2);
            send(ui,second,24,cancel?MotionEvent.ACTION_CANCEL:MotionEvent.ACTION_UP,x+offset,to+drag);
            finish(Activity.RESULT_OK,new Bundle());
            return;
        }
        if ("pinch".equals(mode)) {
            pinch(getUiAutomation(),x,Integer.parseInt(args.getString("y")),from,to,
                Integer.parseInt(args.getString("dx")),Integer.parseInt(args.getString("dy")));
            finish(Activity.RESULT_OK,new Bundle());
            return;
        }
        boolean stop="stop".equals(mode);
        if (!stop && !"coast".equals(mode) && !"sparse".equals(mode))
            throw new IllegalArgumentException("Unsupported test gesture");
        UiAutomation ui=getUiAutomation();
        long down=SystemClock.uptimeMillis()-125;
        send(ui,down,0,MotionEvent.ACTION_DOWN,x,from);
        if (!"sparse".equals(mode)) {
            for (int i=1;i<5;i++)
                send(ui,down,19*i,MotionEvent.ACTION_MOVE,x,from+(to-from)*i/5);
        }
        send(ui,down,95,MotionEvent.ACTION_UP,x,to);
        if (stop) {
            send(ui,down+115,0,MotionEvent.ACTION_DOWN,x,(from+to)/2);
            send(ui,down+115,10,MotionEvent.ACTION_UP,x,(from+to)/2);
        }
        finish(Activity.RESULT_OK,new Bundle());
    }
}
