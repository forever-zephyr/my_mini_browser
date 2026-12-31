// Run in a disposable Actions directory. Exercise the same policy as the
// renderer, without adding file-operation commands to the production CLI.
#include "../linux/page_files.hpp"
#include "../linux/page_sockets.hpp"
#include <cassert>
#include <cstdio>
#include <csignal>
#include <netinet/in.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <sys/wait.h>
#include <thread>

void check_ip_rules() {
    mini::IpRules rules;
    auto permits=[&](const char* text) {
        sockaddr_in v4{};
        v4.sin_family=AF_INET;
        if (inet_pton(AF_INET,text,&v4.sin_addr)==1)
            return rules.permits(reinterpret_cast<sockaddr*>(&v4),sizeof(v4));
        sockaddr_in6 v6{};
        v6.sin6_family=AF_INET6;
        assert(inet_pton(AF_INET6,text,&v6.sin6_addr)==1);
        return rules.permits(reinterpret_cast<sockaddr*>(&v6),sizeof(v6));
    };
    assert(permits("::1") && permits("127.0.0.1"));
    rules.add("192.0.2.128/25");
    rules.add("::ffff:192.0.2.128/121");
    assert(rules.valid() && rules.count==1);
    assert(!permits("192.0.2.127") && permits("192.0.2.128") && permits("192.0.2.255"));
    assert(!permits("::ffff:192.0.2.127") && permits("::ffff:192.0.2.128") && !permits("::1"));
    rules.add("2001:db8:0:0:8000::/65");
    assert(permits("2001:db8::8000:0:0:1") && !permits("2001:db8::7fff:ffff:ffff:ffff"));
    rules.add("::/0");
    assert(permits("::1") && !permits("::ffff:127.0.0.1"));
    rules.add("0.0.0.0/0");
    assert(permits("127.0.0.1") && rules.valid());
    assert(!rules.permits(nullptr,0));
    rules.entries[0].prefix=33;
    assert(!rules.valid());
    std::puts("IPv4, IPv6, mapped address, partial prefix and worker rule checks passed");
}

void check_sockets(int expected) {
    auto listener=[](int type,sockaddr_in& address) {
        int fd=socket(AF_INET,type,0);
        address.sin_family=AF_INET;
        address.sin_addr.s_addr=htonl(INADDR_LOOPBACK);
        socklen_t size=sizeof(address);
        assert(fd>=0 && !bind(fd,reinterpret_cast<sockaddr*>(&address),size));
        assert(!getsockname(fd,reinterpret_cast<sockaddr*>(&address),&size));
        return fd;
    };
    sockaddr_in datagram{},stream{};
    int udp=listener(SOCK_DGRAM,datagram),tcp=listener(SOCK_STREAM,stream);
    assert(!listen(tcp,2));
    auto child=fork();
    assert(child>=0);
    if (!child) {
        close(udp);
        close(tcp);
        int before=socket(AF_INET,SOCK_DGRAM,IPPROTO_UDP);
        assert(before>=0 && sendto(before,"u",1,0,reinterpret_cast<sockaddr*>(&datagram),sizeof(datagram))==1);
        close(before);
        mini::TcpPorts ports;
        if (expected>=4) ports.set(ntohs(stream.sin_port));
        assert(worker::restrict_page(ports)==expected);
        // TCP port rules have no effect on a new UDP socket. Exercise the
        // default policy before adding the independent TCP-only filter.
        int ordinary=socket(AF_INET,SOCK_DGRAM,IPPROTO_UDP);
        assert(ordinary>=0 && sendto(ordinary,"d",1,0,reinterpret_cast<sockaddr*>(&datagram),sizeof(datagram))==1);
        close(ordinary);
        worker::tcp_only();
        auto denied=[] {
            for (int domain:{AF_INET,AF_INET6}) {
                assert(socket(domain,SOCK_DGRAM,0)==-1 && errno==EACCES);
                assert(socket(domain,SOCK_DGRAM|SOCK_NONBLOCK|SOCK_CLOEXEC,IPPROTO_UDP)==-1 && errno==EACCES);
                assert(socket(domain,SOCK_STREAM,IPPROTO_UDP)==-1 && errno==EACCES);
            }
            assert(socket(AF_UNIX,SOCK_STREAM,0)==-1 && errno==EACCES);
        };
        denied();
        std::thread reader([&] {
            denied();
            int fd=socket(AF_INET,SOCK_STREAM|SOCK_CLOEXEC,IPPROTO_TCP);
            assert(fd>=0 && !connect(fd,reinterpret_cast<sockaddr*>(&stream),sizeof(stream)));
            assert(send(fd,"t",1,MSG_NOSIGNAL)==1 && !close(fd));
        });
        reader.join();
        int pair[2];
        assert(!socketpair(AF_UNIX,SOCK_STREAM|SOCK_CLOEXEC,0,pair));
        char byte{};
        assert(write(pair[0],"p",1)==1 && read(pair[1],&byte,1)==1 && byte=='p');
        close(pair[0]);
        close(pair[1]);
        _exit(0);
    }
    int status=0;
    assert(waitpid(child,&status,0)==child && WIFEXITED(status) && WEXITSTATUS(status)==0);
    char byte{};
    assert(recv(udp,&byte,1,MSG_DONTWAIT)==1 && byte=='u');
    assert(recv(udp,&byte,1,MSG_DONTWAIT)==1 && byte=='d');
    assert(recv(udp,&byte,1,MSG_DONTWAIT)<0 && errno==EAGAIN);
    std::puts("Received loopback UDP before and after installing the page file and TCP port policy");
    int incoming=accept(tcp,nullptr,nullptr);
    assert(incoming>=0 && read(incoming,&byte,1)==1 && byte=='t');
    close(incoming);
    close(tcp);
    close(udp);
    std::puts("TCP-only page and new thread denied IPv4 and IPv6 datagrams, TCP and local socket pair verified");
}

void check_scope(int expected) {
    sockaddr_un addr{};
    addr.sun_family=AF_UNIX;
    std::snprintf(addr.sun_path+1,sizeof(addr.sun_path)-1,"mmb-test-%d",getpid());
    int listener=socket(AF_UNIX,SOCK_STREAM,0);
    assert(listener>=0 && !bind(listener,reinterpret_cast<sockaddr*>(&addr),sizeof(addr)));
    assert(!listen(listener,2));
    const pid_t parent=getpid(), child=fork();
    assert(child>=0);
    if (child) {
        int status=0;
        assert(waitpid(child,&status,0)==child && WIFEXITED(status) && WEXITSTATUS(status)==0);
        close(listener);
        std::printf("Verified TCP bind restriction=%d, Unix and signal scope=%d\n",expected>=4,expected>=6);
        return;
    }
    close(listener);
    for (bool restricted:{false,true}) {
        if (restricted) assert(worker::restrict_page({})==expected);
        int stream=socket(AF_INET,SOCK_STREAM,0);
        sockaddr_in local{};
        local.sin_family=AF_INET;
        local.sin_addr.s_addr=htonl(INADDR_LOOPBACK);
        assert(stream>=0);
        int rc=bind(stream,reinterpret_cast<sockaddr*>(&local),sizeof(local));
        assert(restricted && expected>=4 ? rc<0 && errno==EACCES : rc==0);
        close(stream);
        int client=socket(AF_UNIX,SOCK_STREAM,0);
        assert(client>=0);
        rc=connect(client,reinterpret_cast<sockaddr*>(&addr),sizeof(addr));
        assert(restricted && expected>=6 ? rc<0 && errno==EPERM : rc==0);
        close(client);
        // Signal zero checks permission without sending a signal.
        assert(!kill(getpid(),0));
        rc=kill(parent,0);
        assert(restricted && expected>=6 ? rc<0 && errno==EPERM : rc==0);
    }
    _exit(0);
}

int main(int argc,char** argv) {
    // Keep the native build gate at ABI 6+. The separate VM matrix names
    // the exact expected syscall result, including both absence cases.
    const int raw=syscall(SYS_landlock_create_ruleset,nullptr,0,LANDLOCK_CREATE_RULESET_VERSION);
    const int error=raw<0 ? errno : 0;
    std::fprintf(stderr,"Landlock syscall ABI=%d errno=%d\n",raw,error);
    if (argc==1) assert(raw>=6);
    else {
        assert(argc==2);
        std::string wanted=argv[1];
        if (wanted=="absent") assert(raw<0 && error==ENOSYS);
        else if (wanted=="disabled") assert(raw<0 && error==EOPNOTSUPP);
        else assert(raw>0 && std::to_string(raw)==wanted);
    }
    const int expected=raw>=3 ? raw : 0;
    check_ip_rules();
    assert(!mkdir("pages",0700) && !mkdir("fonts",0700));
    for (auto name:{"settings.mmb","output.bin","fonts/test.ttf","trust.pem"}) {
        int fd=open(name,O_CREAT|O_EXCL|O_WRONLY,0600);
        assert(fd>=0 && write(fd,"sample",6)==6 && !close(fd));
    }
    assert(!setenv("MMB_STORAGE_DIR","pages",1) && !setenv("MMB_FONT_DIR","fonts",1));
    assert(!setenv("MMB_CA_FILE","trust.pem",1));
    check_scope(expected);
    check_sockets(expected);
    int abi=worker::restrict_page({});
    assert(abi==expected && prctl(PR_GET_NO_NEW_PRIVS,0,0,0,0)==1);
    if (!abi) {
        int fd=open("settings.mmb",O_RDONLY);
        assert(fd>=0 && !close(fd));
        std::puts("Synthetic profile still readable in compatibility mode, no_new_privs set");
        return 0;
    }
    for (auto name:{"fonts/test.ttf","trust.pem"}) {
        char buf[6];
        int fd=open(name,O_RDONLY);
        assert(fd>=0 && read(fd,buf,sizeof(buf))==6 && !close(fd));
        assert(open(name,O_WRONLY)==-1 && errno==EACCES);
    }
    int file=open("pages/cache",O_CREAT|O_EXCL|O_RDWR,0600);
    assert(file>=0 && write(file,"ok",2)==2 && !close(file));
    assert(!rename("pages/cache","pages/renamed") && !unlink("pages/renamed"));
    assert(open("settings.mmb",O_RDONLY)==-1 && errno==EACCES);
    assert(open("output.bin",O_WRONLY)==-1 && errno==EACCES);
    assert(truncate("output.bin",0)==-1 && errno==EACCES);
    assert(unlink("output.bin")==-1 && errno==EACCES);
    assert(open("other.bin",O_CREAT|O_WRONLY,0600)==-1 && errno==EACCES);
    std::printf("Landlock ABI %d verified page storage, read-only fonts and CA, denied profile and output access\n",abi);
}
