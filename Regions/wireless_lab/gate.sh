# Gate only the normal wireless path. Explicit UUID recovery remains upstream-owned.
if [ "$mode" = normal ]; then
    pq=/tsd/var/mst2-cluster-nav
    libs=/tsd/lib/mst2-cluster-nav
    [ -d "$pq" ] && [ ! -L "$pq" ] && [ ! -L "$libs" ] || exit 0
    [ -f "$pq/enabled" ] && [ ! -L "$pq/enabled" ] || exit 0
    for flag in installing off-sal off-reason; do
        [ ! -e "$pq/$flag" ] && [ ! -L "$pq/$flag" ] || exit 0
    done
    for card in /media/mp00?; do
        [ ! -e "$card/mst2-cluster-nav-disable" ] || exit 0
    done
    same() {
        [ -f "$1" ] && [ ! -L "$1" ] && [ -f "$2" ] && [ ! -L "$2" ] && cmp -s "$1" "$2"
    }
    same "$pq/pq-owner" "$dir/pq.owner" &&
    same /tsd/etc/system/cpu.conf "$dir/pq.expected" &&
    same "$libs/libmcn_sal.so" "$dir/pq.sal" &&
    same "$libs/libext.google.gal.receiver.so" "$dir/pq.gal" || exit 0
fi
