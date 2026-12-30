    // The upper word identifies the Android gesture and its phase.
    // Drag packets carry pixel deltas, pinch packets carry a Q16 ratio.
    if (wParam >> 32) {
        using Type = blink::WebInputEvent::Type;
        constexpr auto precise = ui::ScrollGranularity::kScrollByPrecisePixel;
        const auto phase = wParam >> 32;
        const bool pinch = phase == 3 || phase == 4;
        const gfx::PointF point(GET_X_LPARAM(lParam), GET_Y_LPARAM(lParam));
        const float dx = static_cast<int16_t>(LOWORD(wParam));
        const float dy = static_cast<int16_t>(HIWORD(wParam));
        auto send = [&](Type type) {
            blink::WebGestureEvent event(type,0,base::TimeTicks::Now(),
                                         blink::mojom::GestureDevice::kTouchscreen);
            event.primary_pointer_type = blink::WebPointerProperties::PointerType::kTouch;
            event.SetPositionInWidget(point);
            event.SetPositionInScreen(point);
            if (type == Type::kGestureScrollBegin) {
                event.data.scroll_begin.delta_x_hint = dx;
                event.data.scroll_begin.delta_y_hint = dy;
                event.data.scroll_begin.delta_hint_units = precise;
                event.data.scroll_begin.pointer_count = pinch ? 2 : 1;
                event.data.scroll_begin.target_viewport = pinch;
                if (pinch) {
                    event.data.scroll_begin.delta_x_hint = 0;
                    event.data.scroll_begin.delta_y_hint = 0;
                }
            } else if (type == Type::kGestureScrollUpdate) {
                event.data.scroll_update.delta_x = dx;
                event.data.scroll_update.delta_y = dy;
                event.data.scroll_update.delta_units = precise;
            } else if (type == Type::kGestureScrollEnd) {
                event.data.scroll_end.delta_units = precise;
            } else if (type == Type::kGesturePinchUpdate) {
                event.data.pinch_update.scale = static_cast<uint32_t>(wParam) / 65536.f;
            }
            fireInputEventToCompositingThread(event);
        };
        if (pinch) {
            if (!static_cast<uint32_t>(wParam)) {
                send(Type::kGesturePinchEnd);
                send(Type::kGestureScrollEnd);
            } else {
                if (phase == 3) {
                    send(Type::kGestureScrollBegin);
                    send(Type::kGesturePinchBegin);
                }
                if (static_cast<uint32_t>(wParam) != 65536) send(Type::kGesturePinchUpdate);
            }
        } else if (dx == 0 && dy == 0) {
            send(Type::kGestureScrollEnd);
        } else {
            if (phase == 1) send(Type::kGestureScrollBegin);
            send(Type::kGestureScrollUpdate);
        }
        return 0;
    }
