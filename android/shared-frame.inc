// A new, anonymous API 26 shared-memory region on every foreground switch
// or resize. One producer, one consumer. Neither side waits for a dead peer.
// Only an ownership word and RGBA pixels are shared. Sizes stay process-local.
namespace {
struct FrameMapping {
    unsigned char* base=nullptr;
    size_t size=0;
    int width=0,height=0;
    bool full=true;
    void reset() {
        if (base) munmap(base,size);
        base=nullptr;
    }
} surface;
}

// -1 creates a region in the Activity, -2 detaches it, otherwise borrow the
// descriptor delivered by Binder. Java closes the descriptor after mapping.
API jint JNICALL NAME(frame)(JNIEnv*,jclass,jint fd,jint w,jint h) {
    surface.reset();
    if (fd==-2) return 0;
    if (w<=0 || h<=0 || w>4096 || h>4096) return -1;
    const size_t size=64+size_t(w)*h*4;
    bool create=fd==-1;
    if (create) fd=ASharedMemory_create("mini-page",size);
    if (fd<0) return -1;
    void* p=ASharedMemory_getSize(fd)==size ?
        mmap(nullptr,size,PROT_READ|PROT_WRITE,MAP_SHARED,fd,0) : MAP_FAILED;
    if (p==MAP_FAILED) {
        if (create) close(fd);
        return -1;
    }
    surface={static_cast<unsigned char*>(p),size,w,h,true};
    if (create) __atomic_store_n(reinterpret_cast<int*>(p),0,__ATOMIC_RELEASE);
    return fd;
}

API jboolean JNICALL NAME(copy)(JNIEnv* env,jclass,jobject bitmap) {
    if (!surface.base) return false;
    auto* ready=reinterpret_cast<int*>(surface.base);
    auto* pixels=surface.base+64;
    const int w=surface.width,h=surface.height;
    const size_t stride=size_t(w)*4;
    if (!bitmap) {
        if (__atomic_load_n(ready,__ATOMIC_ACQUIRE)!=0 ||
            !page.frames.copy_to(pixels,w,h,stride,surface.full)) return false;
        surface.full=false;
        __atomic_store_n(ready,1,__ATOMIC_RELEASE);
        return true;
    }
    if (__atomic_load_n(ready,__ATOMIC_ACQUIRE)!=1) return false;
    AndroidBitmapInfo info{};
    if (AndroidBitmap_getInfo(env,bitmap,&info) || info.format!=ANDROID_BITMAP_FORMAT_RGBA_8888 ||
        info.width!=unsigned(w) || info.height!=unsigned(h) || info.stride<stride) return false;
    void* data=nullptr;
    if (AndroidBitmap_lockPixels(env,bitmap,&data)) return false;
    for (int row=0;row<h;++row)
        std::memcpy(static_cast<unsigned char*>(data)+size_t(row)*info.stride,pixels+size_t(row)*stride,stride);
    __atomic_store_n(ready,0,__ATOMIC_RELEASE);
    return AndroidBitmap_unlockPixels(env,bitmap)==0;
}
