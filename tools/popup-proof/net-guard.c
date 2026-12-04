/* Linux x86_64: deny outbound TCP except explicit test ports; disallow non-stream
 * Internet sockets (including UDP DNS/QUIC). Both restrictions survive exec. */
#include <errno.h>
#include <linux/audit.h>
#include <linux/filter.h>
#include <linux/landlock.h>
#include <linux/seccomp.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/prctl.h>
#include <sys/socket.h>
#include <sys/syscall.h>
#include <unistd.h>
#define CHECK(x) do { if ((x) < 0) { perror(#x); exit(1); } } while (0)
#define LD(f) BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, f))
#define EQ(v, yes, no) BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, v, yes, no)
#define RET(v) BPF_STMT(BPF_RET | BPF_K, v)
int main(int argc, char **argv) {
    struct landlock_ruleset_attr rs = {.handled_access_net = LANDLOCK_ACCESS_NET_CONNECT_TCP};
    CHECK(prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0));
    int fd = syscall(SYS_landlock_create_ruleset, &rs, sizeof(rs), 0);
    CHECK(fd);
    int i = 1;
    for (; i < argc && strcmp(argv[i], "--"); ++i) {
        char *end; long port = strtol(argv[i], &end, 10);
        if (*end || port < 1024 || port > 65535) return 2;
        struct landlock_net_port_attr r = {.allowed_access = LANDLOCK_ACCESS_NET_CONNECT_TCP, .port = port};
        CHECK(syscall(SYS_landlock_add_rule, fd, LANDLOCK_RULE_NET_PORT, &r, 0));
    }
    if (++i >= argc) return 2;
    CHECK(syscall(SYS_landlock_restrict_self, fd, 0));
    close(fd);
    struct sock_filter filter[] = {
        LD(arch), EQ(AUDIT_ARCH_X86_64, 1, 0), RET(SECCOMP_RET_KILL_PROCESS),
        LD(nr), EQ(SYS_socket, 0, 7), LD(args[0]), EQ(AF_INET, 1, 0), EQ(AF_INET6, 0, 4),
        LD(args[1]), BPF_STMT(BPF_ALU | BPF_AND | BPF_K, 0xf), EQ(SOCK_STREAM, 1, 0),
        RET(SECCOMP_RET_ERRNO | EACCES), RET(SECCOMP_RET_ALLOW)
    };
    struct sock_fprog prog = {.len = sizeof(filter)/sizeof(*filter), .filter = filter};
    CHECK(prctl(PR_SET_SECCOMP, SECCOMP_MODE_FILTER, &prog));
    execvp(argv[i], argv + i);
    perror("execvp"); return 1;
}
