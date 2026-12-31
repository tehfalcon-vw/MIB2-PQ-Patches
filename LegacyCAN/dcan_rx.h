// Disposable Nav controller fixture only. No device or host CAN access.
#include "dcan_tx.h"
extern void mfd_guest_tx(unsigned, unsigned, const unsigned *);
static unsigned dcan_obj[65][5], dcan_injected, dcan_pending, dcan_reads;
extern unsigned mfd_offer(unsigned, unsigned *);
extern void mfd_read(unsigned, unsigned, const unsigned *);
static void offer_rx(uc_engine *uc, unsigned rounds) {
    unsigned f[4];
    if (rounds < DCAN_FIRST_ROUND || dcan_pending ||
        (rd(uc,0x481cc000)&3)!=2 || dcan_obj[1][0]!=0x80000000 ||
        (dcan_obj[1][1]&0xe0000000)!=0x80000000 || (dcan_obj[1][2]&0x9400)!=0x1400)
        return;
    if (!mfd_offer(rounds,f)) return;
    ++dcan_injected;
    dcan_obj[1][1]=0x80000000|(f[0]<<18);
    dcan_obj[1][2]=0xb400|f[1];
    dcan_obj[1][3]=f[2];
    dcan_obj[1][4]=f[3];
    dcan_pending=1;
    dcan_reads=0;
    fprintf(stderr,"CAN offer id=%x round=%u\n", f[0], rounds);
}
static void dcan_complete(uc_engine *uc) {
    if (!(dcan_bank(dcan_obj,0x80)|dcan_bank(dcan_obj,0x84))) return;
    unsigned i=dcan_retire(dcan_obj,rd(uc,0x481cc000));
    if(!i) return;
    unsigned *o=dcan_obj[i], id=(o[1]>>18)&2047;
    wr(uc,0x481cc004,rd(uc,0x481cc004)|8);
    fprintf(stderr,"DCAN done id=%x slot=%u dlc=%u data=%x/%x irq=%u\n",
            id,i,o[2]&15,o[3],o[4],(o[2]>>11)&1);
    mfd_guest_tx(id,o[2]&15,o+3);
}
