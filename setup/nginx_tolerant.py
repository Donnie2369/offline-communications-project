#!/usr/bin/env python3
"""nginx_tolerant.py - let the web server start without the website, Pat or File Browser (30 Oct 2026).

The Raspberry Pi USB-stick-only kit runs no website editor (Grav), no Pat and no File Browser.  nginx refuses to
start when its settings name a program that isn't there ("host not found in upstream"), and then nothing works:
not the forms, not the Manager.  This changes the few places that name those programs directly so the name is
looked up when a page is asked for instead (the way the library, NOAA and translator already are), and gives the
home page a plain front page when the website isn't there (data/nginx/httproot/kit-front.html: "Send a message to
family", "Served agency forms").

    python3 setup/nginx_tolerant.py IN [OUT]      (OUT defaults to IN; a file already changed is left as it is)

Exit 0 when the file is (now) tolerant, 1 when it isn't the station layout this knows (nothing written).
"""
import re
import sys

MARK = '# kj6ttn: tolerant of absent programs (setup/nginx_tolerant.py, 2026-10-30)'
FRONT = '''    # 30 Oct 2026: the home page when the website (Grav) isn't there or not answering: the kit's front page.
    location @kit_front {
        root /usr/share/nginx/html;
        try_files /kit-front.html =503;
        add_header Cache-Control "no-store" always;
    }

'''


def tolerant(text):
    if MARK in text:
        return text, True
    out = text
    # Grav: three locations name it directly.
    out = re.sub(r'(\n(\s*))proxy_pass http://grav:80;',
                 r'\1set $grav_upstream http://grav:80;\1proxy_pass $grav_upstream;', out)
    # File Browser: no path after the address, so a variable passes the address unchanged, as before.
    out = re.sub(r'(\n(\s*))proxy_pass http://filebrowser:8080;',
                 r'\1set $filebrowser_upstream http://filebrowser:8080;\1proxy_pass $filebrowser_upstream;', out)
    # Pat: "http://pat:8080/" took /pat/ off the address; with a variable that is done by a rewrite instead.
    out = re.sub(r'(\n(\s*))proxy_pass http://pat:8080/;',
                 r'\1rewrite ^/pat/(.*)$ /$1 break;\1set $pat_upstream http://pat:8080;\1proxy_pass $pat_upstream;', out)
    # The home page: when the website doesn't answer, the kit's front page.  Since 6 Nov 2026 the home page is the
    # station's own (site_pages.py) and the settings already fall back to the front page by themselves.
    if 'location @kit_front' not in out:
        m = re.search(r'\n(\s*)# Reverse proxy to Grav\n\s*location / \{\n', out)
        if not m or 'proxy_pass $grav_upstream' not in out:
            return text, False
        ind = m.group(1)
        block = m.group(0)
        out = out.replace(block, '\n' + FRONT + block + ind + '    error_page 502 503 504 = @kit_front;\n', 1)
    if re.search(r'proxy_pass http://(grav|pat|filebrowser):', out):
        return text, False
    return MARK + '\n' + out, True


def main():
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    src = sys.argv[1]
    dst = sys.argv[2] if len(sys.argv) == 3 else src
    text = open(src, encoding='utf-8').read()
    new, ok = tolerant(text)
    if not ok:
        print('not changed: %s is not the station layout this knows' % src)
        return 1
    if new != text or dst != src:
        with open(dst, 'w', encoding='utf-8') as f:
            f.write(new)
    print('ok: %s starts without the website, Pat or File Browser' % dst)
    return 0


if __name__ == '__main__':
    sys.exit(main())
