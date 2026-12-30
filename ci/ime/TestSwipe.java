package org.minibrowser.mmb.testime;

import android.app.Activity;
import android.app.Instrumentation;
import android.app.UiAutomation;
import android.os.Bundle;
import android.os.SystemClock;
import android.view.InputDevice;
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
        try {
            if (!ui.injectInputEvent(e,false)) throw new IllegalStateException("Input rejected");
        } finally { e.recycle(); }
    }
    @Override public void onStart() {
        int x=Integer.parseInt(args.getString("x"));
        int from=Integer.parseInt(args.getString("from"));
        int to=Integer.parseInt(args.getString("to"));
        String mode=args.getString("mode");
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
