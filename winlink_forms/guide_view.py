"""The user guide inside the Manager (2026-10-28).

The "?" beside each Manager card, and "User guide" in the account menu, open this server's own copy of
docs/GUIDE.md (made with docs/tools/make-guide-page.py --folder winlink_forms/guide), so it works with no
internet and always matches the program version that is running.  Signed-in operators and admins only:
the guide talks about accounts, settings and the station's addresses, which visitors don't need.
"""
import os

from flask import Blueprint, abort, redirect, request, send_from_directory, session, url_for

guide_bp = Blueprint('guide', __name__)
GUIDE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'guide')


def _signed_in():
    return bool(session.get('logged_in'))


@guide_bp.route('/manager/guide/')
def guide_page():
    if not _signed_in():
        return redirect(url_for('login', next=request.url))
    if not os.path.isfile(os.path.join(GUIDE_DIR, 'index.html')):
        abort(404)
    resp = send_from_directory(GUIDE_DIR, 'index.html', mimetype='text/html')
    resp.headers['Cache-Control'] = 'no-cache'
    resp.headers['X-Robots-Tag'] = 'noindex'
    return resp


@guide_bp.route('/manager/guide')
def guide_page_slash():
    return redirect(url_for('guide.guide_page'))


@guide_bp.route('/manager/guide/images/<path:name>')      # 27 Dec 2026: every picture folder, not only images/guide
def guide_picture(name):
    if not _signed_in():
        abort(403)
    if not name.endswith(('.png', '.svg', '.jpg')):
        abort(404)
    return send_from_directory(os.path.join(GUIDE_DIR, 'images'), name)   # refuses ../ by itself
