#!/usr/bin/env python3
"""nginx_perf.py - small speed-ups for nginx.conf (2026-10-22; from the gobox performance review).

  1. Secure (https) connections are remembered for an hour (ssl_session_cache), so a phone or laptop
     reconnecting skips the full handshake.
  2. A 10-second "microcache" for the public website pages (Grav): when many phones join at once and all
     load the home page, Grav builds it once every 10 seconds instead of once per phone.  Never for
     logged-in people (any cookie), the admin pages, sign-in pages, or anything but GET/HEAD.
  3. The website theme's pictures, styles and fonts may be kept by phones for a day (less Wi-Fi airtime on
     repeat visits).

    python3 nginx_perf.py IN OUT      (idempotent; stops with a reason if the expected lines aren't there)
"""
import re
import sys

MARK = '# --- nginx speed-ups (perf, 2026-10-22)'

HTTP = MARK + """
proxy_cache_path /var/cache/nginx/grav levels=1:2 keys_zone=grav:10m max_size=200m inactive=10m use_temp_path=off;
map "$request_method:$http_cookie" $grav_nocache {
    default        1;
    "GET:"         0;
    "HEAD:"        0;
}
# --- end perf

"""

LOCATION_OLD = """    location / {
        proxy_pass http://grav:80;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $remote_addr;
    }
"""
LOCATION_NEW = """    location / {
        proxy_pass http://grav:80;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $remote_addr;
        # perf (2026-10-22): public pages built once every 10 s at most; never with a cookie.  Grav starts a
        # visitor session on every page, which the public site doesn't use: its cookie is not passed on here
        # (the admin and sign-in pages below keep theirs).
        proxy_cache grav;
        proxy_cache_key "$scheme$host$request_uri";
        proxy_cache_valid 200 301 302 10s;
        proxy_cache_bypass $grav_nocache;
        proxy_no_cache $grav_nocache;
        proxy_cache_lock on;
        proxy_cache_use_stale updating error timeout;
        proxy_ignore_headers Set-Cookie Cache-Control Expires;
        proxy_hide_header Set-Cookie;
        # (no add_header here: it would drop the server's own headers for these pages)
    }

    # perf (2026-10-22): Grav's admin and sign-in pages: never kept, their cookies passed on as before.
    location ~ ^/(admin|login|forgot_password|reset_password)(/|$) {
        proxy_pass http://grav:80;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $remote_addr;
    }

    # perf (2026-10-22): the theme's pictures, styles and fonts may be kept for a day by phones.
    location ~* ^/(user/themes|user/plugins|system/assets|assets)/.+\\.(css|js|png|jpe?g|gif|svg|webp|ico|woff2?|ttf)$ {
        proxy_pass http://grav:80;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_hide_header Set-Cookie;
        proxy_hide_header Cache-Control;
        proxy_hide_header Expires;
        expires 1d;
    }
"""
TLS_ANCHOR_RE = re.compile(r'(?m)^(    ssl_certificate_key /etc/letsencrypt/live/kj6ttn\.com/privkey\.pem;\n)')
TLS_ADD = ("    ssl_session_cache shared:SSL:10m;     # perf (2026-10-22): reconnecting devices skip the full handshake\n"
           "    ssl_session_timeout 1h;\n")


class PatchError(Exception):
    pass


def patch(text):
    if MARK in text:
        return text
    if text.count(LOCATION_OLD) != 1:
        raise PatchError('the website (Grav) location was found %d times, expected once' % text.count(LOCATION_OLD))
    if len(TLS_ANCHOR_RE.findall(text)) != 1:
        raise PatchError('the certificate key line was not found once')
    m = re.search(r'(?m)^server \{', text)
    text = text[:m.start()] + HTTP + text[m.start():]
    text = text.replace(LOCATION_OLD, LOCATION_NEW, 1)
    text = TLS_ANCHOR_RE.sub(lambda mm: mm.group(1) + TLS_ADD, text, count=1)
    return text


def main(argv):
    if len(argv) != 3:
        print(__doc__)
        return 2
    src = open(argv[1], encoding='utf-8').read()
    try:
        out = patch(src)
    except PatchError as e:
        print('nginx_perf: %s' % e, file=sys.stderr)
        return 1
    open(argv[2], 'w', encoding='utf-8').write(out)
    print('already has the speed-ups' if out == src else 'speed-ups added')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
