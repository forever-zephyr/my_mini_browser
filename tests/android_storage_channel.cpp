// Static Bionic executable, run only in an empty Actions working directory.
#include "../core/site_files.hpp"
#include <cassert>
#include <cstdio>
#include <sys/socket.h>
#include <sys/stat.h>
#include <thread>
#include <unistd.h>

using namespace mini;
namespace {
alignas(64) thread_local volatile int aligned;
using Store=MmbStorageRecords;
const std::string name="local_https_reader.test_443_-17.localsto";
const std::string partition="local_https_reader.test_443_p"+std::string(64,'b')+".localsto";
const std::string other="local_https_reader.test_444_1.localsto";

std::string edits(const Store::Changes& changes) {
    std::string result;
    assert(Store::delta(changes,result));
    return result;
}
Store::Items unpack(const std::string& bytes) {
    Store::Items items;
    assert(bytes.starts_with(Store::magic));
    assert(Store::parse(bytes,items,[](auto,auto&){return false;}));
    return items;
}
struct Channel {
    int pair[2];
    std::thread worker;
    Channel() {
        assert(socketpair(AF_UNIX,SOCK_STREAM,0,pair)==0);
        worker=std::thread([this] {
            sites::serveStorage(fs::current_path(),pair[0]);
            close(pair[0]);
        });
    }
    ~Channel() { close(pair[1]); worker.join(); }
    void sendAll(const void* data,size_t left) {
        auto p=static_cast<const char*>(data);
        while (left) {
            auto n=send(pair[1],p,left,MSG_NOSIGNAL);
            assert(n>0);
            p+=n;
            left-=n;
        }
    }
    void header(uint32_t operation,uint32_t recordSize,uint32_t changeSize) {
        uint32_t fields[]={operation,recordSize,changeSize};
        sendAll(fields,sizeof(fields));
    }
    void closed() {
        char byte;
        assert(recv(pair[1],&byte,1,0)==0);
    }
    // Each real page owns one callback. Use the wire format for the four
    // concurrent streams so they do not share the process-global page FD.
    void write(const std::string& data) {
        header(Store::mergeArea,name.size(),data.size());
        sendAll(name.data(),name.size());
        sendAll(data.data(),data.size());
        int32_t reply[2];
        assert(recv(pair[1],reply,sizeof(reply),MSG_WAITALL)==sizeof(reply));
        assert(reply[0]==1 && reply[1]==0);
    }
};
}

int main() {
    aligned=1;
    auto root=fs::current_path();
    assert(fs::is_empty(root));
    Channel slow;
    slow.header(Store::mergeArea,name.size(),Store::maxDelta);
    slow.sendAll(name.data(),name.size());
    slow.sendAll("x",1);
    std::vector<std::thread> writers;
    for (int i=0;i<4;++i) writers.emplace_back([i] {
        Channel channel;
        for (int j=0;j<20;++j)
            channel.write(edits({{std::u16string(1,char16_t(33+20*i+j)),u"saved"}}));
    });
    for (auto& writer:writers) writer.join();
    Channel page;
    auto callback=sites::storageChannel(page.pair[1]);
    std::string bytes;
    auto call=[&](uint32_t op,const std::string& file,const std::string& data={}) {
        bytes.clear();
        return callback(op,file.data(),file.size(),data.data(),data.size(),&bytes,
                        [](void* ptr,size_t n) {
                            auto& out=*static_cast<std::string*>(ptr);
                            out.resize(n);
                            return out.data();
                        });
    };
    assert(call(Store::readArea,name)==1 && unpack(bytes).size()==80);
    assert(read_file(name)==bytes);
    struct stat info{};
    assert(!stat(name.c_str(),&info) && (info.st_mode&0777)==0600);
    std::puts("Four host workers merged 80 keys while another stream stalled.");
    const std::u16string unusual={u't',0,0xd800,u'z'};
    auto update=edits({{u"",unusual},{unusual,u""}});
    assert(call(Store::clearArea,name,update)==1);
    assert(call(Store::readArea,name)==1);
    auto decoded=unpack(bytes);
    assert(decoded.size()==2 && decoded.at(u"")==unusual && decoded.at(unusual).empty());
    assert(call(Store::mergeArea,name,edits({{unusual,std::nullopt}}))==1);
    assert(call(Store::readArea,name)==1 && unpack(bytes).size()==1);
    auto saved=bytes;
    for (auto invalid:{update+update,update.substr(0,update.size()-1),std::string("bad")})
        assert(call(Store::mergeArea,name,invalid)==-1 && read_file(name)==saved);
    for (auto invalid:{std::string("../")+name,std::string("persistent.cookies"),
                       name+std::string(1,'\0')+name,std::string(256,'x')})
        assert(call(Store::clearArea,invalid,update)==-1);
    assert(!fs::exists("persistent.cookies") && read_file(name)==saved);
    assert(!symlink(name.c_str(),other.c_str()));
    assert(call(Store::readArea,other)==-1 && call(Store::mergeArea,other,update)==-1);
    assert(fs::remove(other) && !link(name.c_str(),other.c_str()));
    assert(call(Store::clearArea,other)==-1 && fs::remove(other) && read_file(name)==saved);
    replace_file(other,"unknown");
    assert(call(Store::clearArea,other)==-1 && read_file(other)=="unknown");
    replace_file(other,"中文--mb-sep--\n🌐--mb-sep--\n--mb-ept----mb-sep--\nold--mb-sep--\n");
    assert(call(Store::mergeArea,other,edits({{u"new",u"ok"}}))==1);
    decoded=unpack(read_file(other));
    assert(decoded.at(u"中文")==u"🌐" && decoded.at(u"")==u"old" && decoded.at(u"new")==u"ok");
    assert(fs::remove(".mmb-data.lock") && fs::create_directory(".mmb-data.lock"));
    assert(call(Store::mergeArea,name,update)==-1 && call(Store::readArea,name)==1 && bytes==saved);
    assert(fs::remove(".mmb-data.lock") && call(Store::mergeArea,name,update)==1);
    assert(call(Store::mergeArea,partition,update)==1 && sites::list(root).size()==2);
    sites::erase(root,"https://reader.test");
    assert(call(Store::existsArea,name)==0 && call(Store::readArea,partition)==0);
    assert(call(Store::existsArea,other)==1 && call(Store::clearArea,other)==0);
    assert(sites::list(root).empty());
    std::puts("UTF-16, legacy import, malformed edits, links, lock recovery and partition cleanup verified.");
    auto full=edits({{u"k",std::u16string(Store::quota/2-1,u'x')}});
    assert(call(Store::mergeArea,name,full)==1);
    assert(call(Store::mergeArea,name,edits({{u"x",u""}}))==-1);
    assert(call(Store::readArea,name)==1 && bytes==std::string(Store::magic)+full);
    assert(call(Store::mergeArea,name,edits({{u"k",std::nullopt}}))==0 && !fs::exists(name));
    for (auto size:{0u,256u}) {
        Channel invalid;
        invalid.header(Store::readArea,size,0);
        invalid.closed();
    }
    Channel large;
    large.header(Store::mergeArea,name.size(),Store::maxDelta+1);
    large.closed();
    slow.closed();
    shutdown(page.pair[1],SHUT_RDWR);
    assert(call(Store::mergeArea,name,update)==-1 && call(Store::readArea,name)==-1);
    assert(!fs::exists(name));
    for (const auto& file:fs::directory_iterator(root)) assert(file.path().filename()==".mmb-data.lock");
    std::puts("Full quota, rejected extra key, deletion, incomplete and oversized frames and disconnect verified.");
}
