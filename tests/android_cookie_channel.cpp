// Static Android NDK executable on the Actions ARM64 runner. All rows are
// synthetic and the working directory is private to this job.
#include "../core/site_files.hpp"
#include <cassert>
#include <cstdio>
#include <ctime>
#include <sys/socket.h>
#include <thread>
#include <unistd.h>
#include <curl/curl.h>

using namespace mini;
namespace {
// Static Bionic requires an aligned TLS segment on this runner.
alignas(64) thread_local volatile int aligned;
std::string entry(const std::string& name,int seconds=3600) {
    return "reader.test\tFALSE\t/\tFALSE\t"+std::to_string(seconds?std::time(nullptr)+seconds:0)
        +"\t"+name+"\ton";
}
std::string row(const std::string& name,int seconds=3600) {
    return "L\t"+entry(name,seconds)+"\n";
}
struct Channel {
    int pair[2];
    std::thread worker;
    Channel() {
        assert(socketpair(AF_UNIX,SOCK_STREAM,0,pair)==0);
        worker=std::thread([this] {
            sites::serveCookies(fs::current_path(),pair[0]);
            close(pair[0]);
        });
    }
    ~Channel() { close(pair[1]); worker.join(); }
    void sendBytes(const void* bytes,size_t count) {
        auto p=static_cast<const char*>(bytes);
        while (count) {
            auto n=send(pair[1],p,count,MSG_NOSIGNAL);
            assert(n>0);
            count-=n;
            p+=n;
        }
    }
    void block(const std::string& data) {
        std::uint32_t n=data.size();
        sendBytes(&n,sizeof(n));
        sendBytes(data.data(),n);
    }
    std::string request(const std::string& old,const std::string& changes) {
        block(old);
        block(changes);
        std::uint32_t n=0;
        assert(recv(pair[1],&n,sizeof(n),MSG_WAITALL)==sizeof(n) && n<=max_profile_size);
        std::string result(n,'\0');
        if (n) assert(recv(pair[1],result.data(),n,MSG_WAITALL)==n);
        return result;
    }
    void closed() {
        char byte;
        assert(recv(pair[1],&byte,1,0)==0);
    }
};
}

int main() {
    aligned=1;
    auto root=fs::current_path();
    auto jar=root/"persistent.cookies";
    assert(fs::is_empty(root));
    // An unfinished frame must not block any other host worker or the UI.
    Channel slow;
    std::uint32_t n=128;
    slow.sendBytes(&n,sizeof(n));
    std::vector<std::thread> writers;
    for (int i=0;i<4;++i) writers.emplace_back([i] {
        Channel page;
        for (int j=0;j<20;++j) {
            auto update=row("setting"+std::to_string(i*20+j));
            assert(page.request("",update).find(update)!=std::string::npos);
        }
    });
    for (auto& writer:writers) writer.join();
    assert(sites::cookieScopes(root).at("reader.test")==80);
    auto saved=read_file(jar);
    for (auto invalid:{row("temporary",0),row("duplicate")+row("duplicate"),std::string("L\ttruncated")}) {
        Channel page;
        page.block("");
        page.block(invalid);
        page.closed();
        assert(read_file(jar)==saved);
    }
    {
        Channel page;
        n=max_profile_size+1;
        page.sendBytes(&n,sizeof(n));
        page.closed();
    }
    slow.closed();
    assert(read_file(jar)==saved);
    std::puts("Four workers merged 80 writes. Partial, oversized, duplicate and session rows left disk unchanged.");
    sites::erasePersistentCookies(root);
    Channel page;
    auto active=row("renewed");
    assert(page.request("",active)=="MMBC2\n"+active);
    assert(page.request(row("renewed",-10),"")=="MMBC2\n"+active);
    replace_file(jar,"unknown\n");
    assert(page.request("",row("new")).empty() && read_file(jar)=="unknown\n");
    replace_file(jar,"MMBC1\n"+active.substr(2));
    assert(page.request("","")=="MMBC2\nS"+active.substr(1));
    std::puts("Stale expiry, unrecognized file, same-channel recovery and MMBC1 migration verified.");
    assert(curl_global_init(CURL_GLOBAL_DEFAULT)==CURLE_OK);
    CURL* handle=curl_easy_init();
    assert(handle && curl_easy_setopt(handle,CURLOPT_COOKIEFILE,"")==CURLE_OK);
    auto sync=sites::cookieChannel(page.pair[1]);
    auto policy=[](const char*,char mode){return mode?mode:'L';};
    auto add=[&](const std::string& line) {
        assert(curl_easy_setopt(handle,CURLOPT_COOKIELIST,line.c_str())==CURLE_OK);
        sync(handle,policy);
    };
    add(entry("permanent"));
    add(entry("session",0));
    assert(sites::cookieScopes(root).at("reader.test")==2);
    assert(read_file(jar).find("session")==std::string::npos);
    sites::erasePersistentCookies(root);
    sync(handle,policy);
    curl_slist* list=nullptr;
    assert(curl_easy_getinfo(handle,CURLINFO_COOKIELIST,&list)==CURLE_OK);
    assert(list && !list->next && std::string_view(list->data).find("session")!=std::string::npos);
    curl_slist_free_all(list);
    add(entry("permanent"));
    assert(fs::exists(jar));
    add(entry("permanent",0));
    assert(!fs::exists(jar));
    shutdown(page.pair[1],SHUT_RDWR);
    add(entry("offline"));
    assert(!fs::exists(jar));
    curl_easy_cleanup(handle);
    curl_global_cleanup();
    std::puts("Real curl jar kept transient values local, honored clearing and never wrote after disconnect.");
}
