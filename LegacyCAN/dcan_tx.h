// Observe the completed IF write, including requests using a previously
// configured object. Keep bus completion and TX interrupts out of this tap.
#pragma once
static int dcan_tx_request(unsigned cmd, const unsigned obj[5]) {
    if ((cmd & 0x84) != 0x84 || (obj[1] & 0xe0000000u) != 0xa0000000u ||
        (obj[2] & 15) > 8)
        return -1;
    return (obj[1] >> 18) & 2047;
}

// Model a successful virtual bus transfer on the next controller access.
// The stock B7 writes use command bit 2 with control 0x888 or 0x882.
static unsigned dcan_bank(unsigned obj[][5], unsigned offset) {
    unsigned bits=0, first=1+32*((offset>>2)&1);
    unsigned field=(offset&0xe0)==0xe0 ? 1 : 2;
    const unsigned masks[]={0x100,0x8000,0x2000,0x80000000u};
    for(unsigned i=0;i<32;i++)
        if(obj[first+i][field]&masks[(offset-0x80)>>5]) bits|=1u<<i;
    return bits;
}
static unsigned dcan_irq(unsigned obj[][5]) {
    for(unsigned i=1;i<=64;i++) if(obj[i][2]&0x2000) return i;
    return 0;
}
static unsigned dcan_retire(unsigned obj[][5], unsigned ctl) {
    if((ctl&3)!=2) return 0;
    for(unsigned i=1;i<=64;i++) {
        unsigned *o=obj[i];
        if(!(o[2]&0x100) || dcan_tx_request(0x84,o)<0) continue;
        o[2]&=~0x8100u;
        if(o[2]&0x800) o[2]|=0x2000;
        return i;
    }
    return 0;
}
static void dcan_flags(unsigned cmd,unsigned *o) {
    if(cmd&8) o[2]&=~0x2000u;
    if(cmd&4) {
        if(dcan_tx_request(cmd,o)>=0) o[2]|=0x100;
        else if(!(cmd&128) && !(o[1]&0x20000000)) o[2]&=~0x8000u;
    }
}
