// D-Robotics X5 resizer model, single aligned NV12 crop per call.
#include <dnn/hb_dnn.h>
#include <dnn/hb_sys.h>
#include <cstring>
#include <cstdint>
#include <cstdio>
#include <initializer_list>

namespace {
struct Backend {
    hbPackedDNNHandle_t pack{};
    hbDNNHandle_t net{};
    hbDNNTensor in{}, out{};
    ~Backend(){
        for(auto p:{&in.sysMem[0],&in.sysMem[1],&out.sysMem[0]})
            if(p->virAddr) hbSysFreeMem(p);
        if(pack) hbDNNRelease(pack);
    }
};
}
#define CHECK(call) do { int rc=(call); if(rc) {fprintf(stderr,"Face backend error %d at %d\n",rc,__LINE__);return rc;} }while(0)
extern "C" int face_start(const char *path, void **handle) {
    auto *b = new Backend();
    *handle=b;
    CHECK(hbDNNInitializeFromFiles(&b->pack,&path,1));
    const char **names=nullptr;
    int count=0;
    CHECK(hbDNNGetModelNameList(&names,&count,b->pack));
    if(count!=1) return -1;
    CHECK(hbDNNGetModelHandle(&b->net,b->pack,names[0]));
    CHECK(hbDNNGetInputTensorProperties(&b->in.properties,b->net,0));
    CHECK(hbDNNGetOutputTensorProperties(&b->out.properties,b->net,0));
    auto &ip=b->in.properties;
    auto &op=b->out.properties;
    if(op.tensorType!=HB_DNN_TENSOR_TYPE_S32 || op.alignedByteSize<2048 ||
       op.validShape.dimensionSize[1]!=128 || ip.tensorLayout!=HB_DNN_LAYOUT_NCHW) return -2;
    ip.tensorType=HB_DNN_IMG_TYPE_NV12_SEPARATE;
    ip.validShape.dimensionSize[2]=ip.validShape.dimensionSize[3]=128;
    ip.alignedShape=ip.validShape;
    ip.alignedByteSize=128*192;
    CHECK(hbSysAllocCachedMem(&b->in.sysMem[0],128*128));
    CHECK(hbSysAllocCachedMem(&b->in.sysMem[1],128*64));
    CHECK(hbSysAllocCachedMem(&b->out.sysMem[0],op.alignedByteSize));
    return 0;
}
extern "C" int face_extract(void *handle, const uint8_t *nv12, int32_t *feature){
    auto *b=static_cast<Backend*>(handle);
    if(!b || !nv12 || !feature) return -1;
    for(int i=0;i<2;i++){
        auto &mem=b->in.sysMem[i];
        std::memcpy(mem.virAddr,nv12+i*16384,i?8192:16384);
        CHECK(hbSysFlushMem(&mem,HB_SYS_MEM_CACHE_CLEAN));
    }
    hbDNNInferCtrlParam ctrl{};
    HB_DNN_INITIALIZE_INFER_CTRL_PARAM(&ctrl);
    hbDNNRoi roi{0,0,127,127};
    auto *target=&b->out;
    hbDNNTaskHandle_t task=nullptr;
    CHECK(hbDNNRoiInfer(&task,&target,&b->in,&roi,1,b->net,&ctrl));
    int status=hbDNNWaitTaskDone(task,0);
    hbDNNReleaseTask(task);
    if(status) return status;
    auto &mem=b->out.sysMem[0];
    CHECK(hbSysFlushMem(&mem,HB_SYS_MEM_CACHE_INVALIDATE));
    // This X5 faceID.hbm stores one int32 coefficient per four int32 slots.
    const auto *src=static_cast<const int32_t*>(mem.virAddr);
    for(int i=0;i<128;i++) feature[i]=src[4*i];
    return 0;
}
extern "C" void face_stop(void *handle){delete static_cast<Backend*>(handle);}
