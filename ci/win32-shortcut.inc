// The offline check dispatches real subclass messages without sending input
// to the desktop. Restore the calling thread's key state before processing
// the posted command that creates or closes a tab.
bool checkShortcut(HWND target,WORD key) {
    BYTE saved[256]{},pressed[256]{};
    if (!GetKeyboardState(saved)) return false;
    std::memcpy(pressed,saved,sizeof(saved));
    pressed[VK_CONTROL]|=0x80;
    if (!SetKeyboardState(pressed)) return false;
    SendMessageW(target,WM_KEYDOWN,key,1);
    if (!SetKeyboardState(saved)) return false;
    std::fprintf(stderr,"Dispatched Ctrl+%c to tab control\n",int(key));
    return true;
}
