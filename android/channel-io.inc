// Both page protocols use separate local streams and an absolute deadline.
using ChannelClock=std::chrono::steady_clock;
using ChannelDeadline=ChannelClock::time_point;

bool channelBytes(int fd,void* buffer,size_t count,bool sending,ChannelDeadline deadline) {
    auto* cursor=static_cast<char*>(buffer);
    while (count) {
        auto remaining=std::chrono::duration_cast<std::chrono::milliseconds>(deadline-ChannelClock::now());
        if (remaining.count()<=0) return false;
        pollfd wait{fd,short(sending?POLLOUT:POLLIN),0};
        int ready=poll(&wait,1,static_cast<int>(remaining.count()));
        if (ready<0 && errno==EINTR) continue;
        if (ready<=0 || !(wait.revents&wait.events)) return false;
        auto n=sending?send(fd,cursor,count,MSG_DONTWAIT|MSG_NOSIGNAL):recv(fd,cursor,count,MSG_DONTWAIT);
        if (n<0 && (errno==EINTR || errno==EAGAIN)) continue;
        if (n<=0) return false;
        count-=n;
        cursor+=n;
    }
    return true;
}

bool sendBytes(int fd,const void* bytes,size_t size,ChannelDeadline deadline) {
    return channelBytes(fd,const_cast<void*>(bytes),size,true,deadline);
}

bool channelReady(int fd) {
    pollfd wait{fd,POLLIN,0};
    int ready;
    do { ready=poll(&wait,1,-1); } while (ready<0 && errno==EINTR);
    return ready>0 && (wait.revents&POLLIN);
}
