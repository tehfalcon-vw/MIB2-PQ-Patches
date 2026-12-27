#define WAA_ROLE_SAL
#include <stdint.h>
#include "qnx_runtime.h"
// Substitute only the transport endpoints. No network calls in the guest.
static volatile unsigned word,available;
static long sink(int fd,const void *p,unsigned n,int flags) {
 if(fd!=77||n!=4||flags)return -1;
 word=*(const unsigned*)p;available=1;return 4;
}
static long source(int fd,void *p,unsigned n,int flags) {
 if(fd!=77||n!=4||flags)return -1;
 if(!available)return 0;
 *(unsigned*)p=word;available=0;return 4;
}
#undef A_RECV
#undef A_SEND
#define A_RECV source
#define A_SEND sink
#include "../sal-tcp/waa_sal_tcp.c"
extern int write(int,const void *,unsigned);
extern void _exit(int) __attribute__((noreturn));
extern void *dlopen(const char *,int);
extern void *dlsym(void *,const char *);
extern char *dlerror(void);
extern unsigned strlen(const char *);
extern void *memcpy(void *,const void *,unsigned);
static void msg(const char *s){if(s)write(1,s,strlen(s));write(1,"\n",1);}
#include "gal_reader_guard.h"
void _start(void){
 msg("WB-ARM-PROBE");
 void *h=dlopen("libext.google.gal.receiver.so",2);
 if(!h){msg(dlerror());_exit(11);}
 void *reader=dlsym(h,"_ZN15GalReaderThread3runEv");
 if(!reader){msg(dlerror());_exit(12);}
 msg("WB-LOADED-GAL");
 uintptr_t image=(uintptr_t)reader-GAL_READER;
 if(*(uint32_t *)(image+PQ_PROTOCOL)!=PQ_WORD){msg("WB-NOT-PQ");_exit(13);}
 msg("WB-PQ-RECEIVER");
 void *self=dlopen(0,2);
 if (!self || reader!=dlsym(self,"_ZN15GalReaderThread3runEv")){msg("WB-NO-GLOBAL");_exit(17);}
 if(dlsym(self,"mcn_init"))msg("WB-MCN-ACTIVE");
 uintptr_t rd=(uintptr_t)dlsym(self,"read");
 if(!rd||!qr_match(rd,qr_sig_read)){msg("WB-LIBC-FAIL");_exit(18);}
 qr_base=rd-QR_READ;
 if(gal_guard_install()||gal_guard_install()){msg("WB-BIND-FAILED");_exit(14);}
 void *(*copy)(void*,const void*,unsigned)=*(void *(**)(void*,const void*,unsigned))(image+GAL_MEMCPY_GOT);
 unsigned a=0,b=177;
 if(copy!=gal_copy_hook||copy(&a,&b,4)!=&a||a!=b)_exit(15);
 msg("WB-GUARD-COPY-OK");
 g_session_fd=77;
 g_owner=OWNER_USB;
 if(waa_tcp_write(0,&b,4)!=-1 || waa_tcp_read(0,&a,4)!=-1 || available)_exit(19);
 g_owner=OWNER_TCP;
 a=0;
 if(waa_tcp_write(0,&b,4)!=4 || waa_tcp_read(0,&a,4)!=4 || a!=b || g_tcp_rx_progress!=1)_exit(20);
 if(waa_tcp_read(0,&a,4)!=-1 || g_tcp_io_failed!=1)_exit(21);
 g_tcp_io_failed=0;
 msg("WB-BUFFERED-TRANSPORT-OK");
 if(gal_copy_checked(0,&b,4,reader?(uintptr_t)reader+GAL_COPY_CALL+4:0)!=0||!(g_tcp_io_failed&TCP_BUFFER_FAILED))_exit(16);
 msg("WB-GUARD-ERROR-PATH-OK");_exit(0);
}
