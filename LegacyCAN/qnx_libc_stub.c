/* Link-time stub for QNX Neutrino 6.5 ARMv7 libc.so.3.
 * Never deployed; at runtime ldqnx.so.2 resolves all symbols from /lib/libc.so.3.
 */
void _init_libc(void) {}
void exit(int c) { (void)c; for (;;) {} }
int open(const char *p, int f, ...) { (void)p; (void)f; return -1; }
int unlink(const char *p) { (void)p; return 0; }
int getpid(void) { return 1; }
int kill(int pid, int sig) { (void)pid; (void)sig; return -1; }
int close(int fd) { (void)fd; return 0; }
int read(int fd, void *b, unsigned n) { (void)fd; (void)b; (void)n; return 0; }
int write(int fd, const void *b, unsigned n) { (void)fd; (void)b; (void)n; return 0; }
long lseek(int fd, long off, int w) { (void)fd; (void)off; (void)w; return 0; }
void *mmap_device_memory(void *a, unsigned l, int p, int f, unsigned long long pa) {
    (void)a; (void)l; (void)p; (void)f; (void)pa; return (void *)-1;
}
int munmap_device_memory(void *a, unsigned l) { (void)a; (void)l; return 0; }
int ThreadCtl(int cmd, void *data) { (void)cmd; (void)data; return 0; }
int usleep(unsigned usec) { (void)usec; return 0; }
int clock_gettime(int id, void *ts) { (void)id; (void)ts; return 0; }
void *signal(int sig, void (*fn)(int)) { (void)sig; (void)fn; return 0; }
int puts(const char *s) { (void)s; return 0; }
int snprintf(char *b, unsigned n, const char *fmt, ...) { (void)b; (void)n; (void)fmt; return 0; }
int strcmp(const char *a, const char *b) { (void)a; (void)b; return 0; }
int strncmp(const char *a, const char *b, unsigned n) { (void)a; (void)b; (void)n; return 0; }
unsigned strlen(const char *s) { (void)s; return 0; }
void *memcpy(void *d, const void *s, unsigned n) { (void)d; (void)s; (void)n; return d; }
void *memset(void *d, int c, unsigned n) { (void)d; (void)c; (void)n; return d; }
void *memmove(void *d, const void *s, unsigned n) { (void)d; (void)s; (void)n; return d; }
char *strchr(const char *s, int c) { (void)s; (void)c; return 0; }
int toupper(int c) { return c; }
int isprint(int c) { return c >= 32 && c < 127; }
int isdigit(int c) { return c >= '0' && c <= '9'; }
int isspace(int c) { return c == ' ' || c == '\t' || c == '\n' || c == '\r'; }
void __aeabi_unwind_cpp_pr0(void) {}
void __aeabi_unwind_cpp_pr1(void) {}
