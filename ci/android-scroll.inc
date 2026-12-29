    // Only mmbScroll sets the upper 32 bits. A drag starts with a hit test,
    // continues in bitmap pixels, and ends with a zero displacement.
    if (wParam >> 32) {
        using Type = blink::WebInputEvent::Type;
        constexpr auto precise = ui::ScrollGranularity::kScrollByPrecisePixel;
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
                event.data.scroll_begin.pointer_count = 1;
            } else if (type == Type::kGestureScrollUpdate) {
                event.data.scroll_update.delta_x = dx;
                event.data.scroll_update.delta_y = dy;
                event.data.scroll_update.delta_units = precise;
            } else {
                event.data.scroll_end.delta_units = precise;
            }
            fireInputEventToCompositingThread(event);
        };
        if (dx == 0 && dy == 0) {
            send(Type::kGestureScrollEnd);
        } else {
            if ((wParam >> 32) == 1) send(Type::kGestureScrollBegin);
            send(Type::kGestureScrollUpdate);
        }
        return 0;
    }
