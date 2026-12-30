#pragma once
#include "command.hpp"
#include <cerrno>
#include <chrono>
#include <csignal>
#include <cstdlib>
#include <cstring>
#include <fcntl.h>
#include <poll.h>
#include <sys/prctl.h>
#include <sys/socket.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <type_traits>
#include <unistd.h>

namespace worker {
constexpr int channel=3;
struct Options {
    mini::Diagnostics logs;
    int zoom,timeout,wait_ms,title,download,require_landlock,tcp_only;
    char url[8193];
    mini::TcpPorts tcp_ports;
    mini::IpRules page_ips;
};
static_assert(std::is_trivially_copyable_v<Options>);
inline bool send_all(int fd,const void* source,size_t size) {
    auto* data=static_cast<const char*>(source);
    while (size) {
        auto n=send(fd,data,size,MSG_NOSIGNAL);
        if (n<0 && errno==EINTR) continue;
        if (n<=0) return false;
        data+=n;
        size-=n;
    }
    return true;
}
inline mini::Request receive() {
    ucred peer{};
    socklen_t length=sizeof(peer);
    Options o{};
    if (getsockopt(channel,SOL_SOCKET,SO_PEERCRED,&peer,&length) || peer.pid!=getppid() ||
        recv(channel,&o,sizeof(o),MSG_WAITALL)!=sizeof(o) || o.url[8192] ||
        o.zoom<50 || o.zoom>300 || o.timeout<1 || o.timeout>300 ||
        o.wait_ms<0 || o.wait_ms>60000 || o.wait_ms>=o.timeout*1000 ||
        (o.tcp_only!=0 && o.tcp_only!=1) || o.tcp_ports[0] || !o.page_ips.valid() ||
        !*o.url || mini::address(o.url)!=o.url)
        throw std::runtime_error("Invalid page worker request");
    mini::diagnostics(o.logs);
    mini::Request req;
    req.url=o.url;
    req.zoom=o.zoom;
    req.timeout=o.timeout;
    req.wait_ms=o.wait_ms;
    req.title=o.title;
    req.require_landlock=o.require_landlock;
    req.tcp_only=o.tcp_only;
    req.tcp_ports=o.tcp_ports;
    req.page_ips=o.page_ips;
    // The output path never crosses the socket.
    if (o.download) req.download="attachment";
    return req;
}
inline int reply(std::string_view data) {
    uint64_t count=data.size();
    return send_all(channel,&count,sizeof(count)) && send_all(channel,data.data(),data.size()) ? 0 : 4;
}

struct Child {
    pid_t pid;
    int fd;
    ~Child() {
        close(fd);
        if (pid<=0) return;
        kill(pid,SIGKILL);
        while (waitpid(pid,nullptr,0)<0 && errno==EINTR) {}
    }
};

// Start from a fresh image after all configuration and WebDAV operations.
// Only rendering inputs and the socket are needed by the content process.
inline int run(const mini::Request& req,std::string& data) {
    using Clock=std::chrono::steady_clock;
    std::vector<std::string> environment;
    for (auto name:{"LANG","LC_ALL","TZ","MMB_CA_FILE","MMB_FONT_DIR",
                    "MMB_STORAGE_DIR","MMB_ENGINE_TRACE","SSL_CERT_DIR","SSL_CERT_FILE"})
        if (auto* value=std::getenv(name)) environment.push_back(std::string(name)+"="+value);
    if (auto* dir=std::getenv("MMB_STORAGE_DIR")) environment.push_back(std::string("TMPDIR=")+dir);
    // Set this before exec so even the first glibc resolver lookup uses TCP.
    if (req.tcp_only) environment.emplace_back("RES_OPTIONS=use-vc");
    std::vector<char*> env;
    for (auto& item:environment) env.push_back(item.data());
    env.push_back(nullptr);
    int pair[2];
    if (socketpair(AF_UNIX,SOCK_STREAM|SOCK_CLOEXEC,0,pair)) throw std::runtime_error("Cannot create page socket");
    auto end=Clock::now()+std::chrono::seconds(req.timeout);
    long limit=sysconf(_SC_OPEN_MAX);
    pid_t parent=getpid();
    pid_t pid=fork();
    if (pid==0) {
        close(pair[0]);
        if (prctl(PR_SET_PDEATHSIG,SIGKILL) || getppid()!=parent ||
            dup2(pair[1],channel)<0 || fcntl(channel,F_SETFD,0)<0) _exit(125);
        if (pair[1]!=channel) close(pair[1]);
        // Older kernels have no close_range syscall.
#ifdef SYS_close_range
        if (syscall(SYS_close_range,channel+1,~0U,0)!=0)
#endif
            for (long fd=channel+1;fd<limit;++fd) close(int(fd));
        char app[]="mmb", mode[]="--page-worker";
        char* argv[]={app,mode,nullptr};
        execve("/proc/self/exe",argv,env.data());
        _exit(126);
    }
    close(pair[1]);
    Child child{pid,pair[0]};
    if (pid<0) throw std::runtime_error("Cannot start page worker");
    mini::log_line("Page worker PID "+std::to_string(pid),true);
    Options opts{mini::diagnostics(),req.zoom,req.timeout,req.wait_ms,req.title,!req.download.empty(),
                 req.require_landlock,req.tcp_only,{},req.tcp_ports,req.page_ips};
    if (req.url.size()>sizeof(opts.url)-1) throw std::runtime_error("Invalid page address");
    std::memcpy(opts.url,req.url.data(),req.url.size());
    if (!send_all(child.fd,&opts,sizeof(opts))) throw std::runtime_error("Cannot initialize page worker");
    shutdown(child.fd,SHUT_WR);
    int status=0;
    bool eof=false;
    while (!eof || child.pid>0) {
        if (child.pid>0) {
            auto result=waitpid(child.pid,&status,WNOHANG);
            if (result>0) child.pid=0;
            if (result<0 && errno!=EINTR) {
                if (errno==ECHILD) child.pid=0;
                throw std::runtime_error("Cannot wait for page worker");
            }
        }
        if (eof && !child.pid) break;
        auto ms=std::chrono::duration_cast<std::chrono::milliseconds>(end-Clock::now()).count();
        if (ms<=0) throw std::runtime_error("Page worker timed out");
        pollfd event{eof ? -1 : child.fd,POLLIN,0};
        auto rc=poll(&event,1,std::min<int>(eof ? 10 : 250,int(ms)));
        if (rc==0 || (rc<0 && errno==EINTR)) continue;
        if (rc<0) throw std::runtime_error("Page socket poll failed");
        char block[65536];
        auto n=recv(child.fd,block,sizeof(block),MSG_DONTWAIT);
        if (n<0 && (errno==EINTR || errno==EAGAIN)) continue;
        if (n<0 && errno!=ECONNRESET) throw std::runtime_error("Page read failed");
        if (n<=0) { eof=true; continue; }
        data.append(block,size_t(n));
        if (!req.download.empty() && data.size()>mini::max_attachment_size+sizeof(uint64_t))
            throw std::runtime_error("Attachment exceeds 16 MiB");
    }
    if (WIFSIGNALED(status))
        throw std::runtime_error("Page worker terminated by signal "+std::to_string(WTERMSIG(status)));
    if (!WIFEXITED(status) || WEXITSTATUS(status)!=0) {
        if (WIFEXITED(status) && WEXITSTATUS(status)==2) return 2;
        throw std::runtime_error("Page worker exited without a result");
    }
    uint64_t count=0;
    if (data.size()>=sizeof(count)) std::memcpy(&count,data.data(),sizeof(count));
    if (data.size()<sizeof(count) || count!=data.size()-sizeof(count))
        throw std::runtime_error("Incomplete page result");
    data.erase(0,sizeof(count));
    return 0;
}
}
