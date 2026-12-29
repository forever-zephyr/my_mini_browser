// Run in a disposable Actions directory. Exercise the same policy as the
// renderer, without adding file-operation commands to the production CLI.
#include "../linux/page_files.hpp"
#include <cassert>
#include <cstdio>
#include <csignal>
#include <netinet/in.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <sys/wait.h>

void check_scope() {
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
        std::puts("TCP bind, abstract Unix connect and signal scope verified before and after Landlock");
        return;
    }
    close(listener);
    for (bool restricted:{false,true}) {
        if (restricted) assert(worker::restrict_page({})>=6);
        int stream=socket(AF_INET,SOCK_STREAM,0);
        sockaddr_in local{};
        local.sin_family=AF_INET;
        local.sin_addr.s_addr=htonl(INADDR_LOOPBACK);
        assert(stream>=0);
        int rc=bind(stream,reinterpret_cast<sockaddr*>(&local),sizeof(local));
        assert(restricted ? rc<0 && errno==EACCES : rc==0);
        close(stream);
        int client=socket(AF_UNIX,SOCK_STREAM,0);
        assert(client>=0);
        rc=connect(client,reinterpret_cast<sockaddr*>(&addr),sizeof(addr));
        assert(restricted ? rc<0 && errno==EPERM : rc==0);
        close(client);
        // Signal zero checks permission without sending a signal.
        assert(!kill(getpid(),0));
        rc=kill(parent,0);
        assert(restricted ? rc<0 && errno==EPERM : rc==0);
    }
    _exit(0);
}

int main() {
    assert(!mkdir("pages",0700) && !mkdir("fonts",0700));
    for (auto name:{"settings.mmb","output.bin","fonts/test.ttf","trust.pem"}) {
        int fd=open(name,O_CREAT|O_EXCL|O_WRONLY,0600);
        assert(fd>=0 && write(fd,"sample",6)==6 && !close(fd));
    }
    assert(!setenv("MMB_STORAGE_DIR","pages",1) && !setenv("MMB_FONT_DIR","fonts",1));
    assert(!setenv("MMB_CA_FILE","trust.pem",1));
    check_scope();
    int abi=worker::restrict_page({});
    assert(abi>=3 && prctl(PR_GET_NO_NEW_PRIVS,0,0,0,0)==1);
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
