// Run in a disposable Actions directory. Exercise the same policy as the
// renderer, without adding file-operation commands to the production CLI.
#include "../linux/page_files.hpp"
#include <cassert>
#include <cstdio>

int main() {
    assert(!mkdir("pages",0700) && !mkdir("fonts",0700));
    for (auto name:{"settings.mmb","output.bin","fonts/test.ttf","trust.pem"}) {
        int fd=open(name,O_CREAT|O_EXCL|O_WRONLY,0600);
        assert(fd>=0 && write(fd,"sample",6)==6 && !close(fd));
    }
    assert(!setenv("MMB_STORAGE_DIR","pages",1) && !setenv("MMB_FONT_DIR","fonts",1));
    assert(!setenv("MMB_CA_FILE","trust.pem",1));
    int abi=worker::restrict_page_files();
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
