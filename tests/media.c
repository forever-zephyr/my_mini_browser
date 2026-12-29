#include <libavformat/avformat.h>
#include <libavcodec/avfft.h>
int main(void) {
    av_register_all();
    RDFTContext *ctx = av_rdft_init(8, DFT_R2C);
    if (!ctx || !avcodec_find_decoder(AV_CODEC_ID_VP8)) return 1;
    av_rdft_end(ctx);
    return 0;
}
