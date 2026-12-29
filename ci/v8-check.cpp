#include <cstdio>
#include <memory>
#include "include/libplatform/libplatform.h"
#include "include/v8.h"
#include "unicode/udata.h"

extern "C" const unsigned char icudtlData[];
extern "C" const unsigned char SnapshotBlobBinX64[];
extern "C" const int SnapshotBlobBinX64Size;

int main() {
    UErrorCode status = U_ZERO_ERROR;
    udata_setCommonData(icudtlData, &status);
    udata_setFileAccess(UDATA_ONLY_PACKAGES, &status);
    if (U_FAILURE(status)) return 1;
    v8::StartupData blob{reinterpret_cast<const char*>(SnapshotBlobBinX64), SnapshotBlobBinX64Size};
    v8::V8::SetSnapshotDataBlob(&blob);
    auto platform = v8::platform::NewDefaultPlatform();
    v8::V8::InitializePlatform(platform.get());
    v8::V8::Initialize();
    std::unique_ptr<v8::ArrayBuffer::Allocator> allocator(v8::ArrayBuffer::Allocator::NewDefaultAllocator());
    v8::Isolate::CreateParams params;
    params.array_buffer_allocator = allocator.get();
    auto* isolate = v8::Isolate::New(params);
    bool passed = false;
    {
        v8::Isolate::Scope enter(isolate);
        v8::HandleScope handles(isolate);
        auto context = v8::Context::New(isolate);
        v8::Context::Scope scope(context);
        auto source = v8::String::NewFromUtf8Literal(isolate,
            "new Intl.NumberFormat('zh-CN').format(1234) === '1,234' && [6,7].reduce((a,b)=>a*b) === 42");
        v8::Local<v8::Script> script;
        v8::Local<v8::Value> result;
        passed = v8::Script::Compile(context, source).ToLocal(&script)
            && script->Run(context).ToLocal(&result) && result->IsTrue();
    }
    std::printf("V8 %s - JavaScript and zh-CN Intl: %s\n", v8::V8::GetVersion(), passed ? "OK" : "FAILED");
    isolate->Dispose();
    v8::V8::Dispose();
    v8::V8::DisposePlatform();
    return passed ? 0 : 2;
}
