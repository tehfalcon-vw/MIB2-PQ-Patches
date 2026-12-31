"""Appended only to a disposable US Nav desktop's shims/technisat.py."""
_desktop_services = local_services


def local_services(body, v, native=False):
    services = _desktop_services(body, v, native=native)
    proxy = b'proxyservice iMX6.bap\n   proxy J5e.Bap J5e\n'
    kombi = b'service dsi.bapkombi\n   requires iMX6.bap\n'
    root = b'service dsi.root\n'
    if (v != 'nav' or not native or body.count(proxy) != 1 or body.count(kombi) != 1
            or services.count(root) != 1 or proxy in services or kombi in services):
        raise ValueError('Unexpected desktop BAP declarations')
    return services.replace(root, proxy + b'\n' + root) + b'\n' + kombi
