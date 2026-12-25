"""The Features card (13 Nov 2026): an admin switches what this station offers, on the Manager's System tab.

Setup asks one question, "What is this station for?" (public messages, served agency or both); the Manager can
change that answer later, and show or hide the website's Communications Plan.  Off means hidden, never deleted:
messages, the plan and the forms stay on the server and come back when switched on again.  Message numbers carry
on (public and served agency share one counter).

Shown read-only here, because they start programs or change the computer (they stay with setup for now):
the weather station and whether this computer makes the network.
"""

import os

from flask import Blueprint, current_app, flash, redirect, render_template, request, session, url_for
from markupsafe import Markup

import kit_kind
import manager_settings

features_bp = Blueprint('features', __name__)

OFFER_LABELS = {
    'public': 'Public messages only',
    'agency': 'Served agency only',
    'both': 'Both',
}


def _yes(name: str, default: str = 'no') -> bool:
    return (os.environ.get(name) or default).strip().lower() in ('yes', 'y', '1', 'on', 'true')


def _plan():
    try:
        import comms_plan
        return comms_plan.current()
    except Exception:
        return {'available': False}


def _news() -> bool:
    try:
        import station_look
        return station_look.news_on()
    except Exception:
        return True


def state() -> dict:
    s = manager_settings.load()
    return {
        'offers': kit_kind.offers(),
        'offers_changed_by': s.get('offers_changed_by', ''),
        'offers_changed_at': s.get('offers_changed_at', ''),
        'plan': _plan(),
        'news': _news(),
        'news_changed_by': s.get('news_changed_by', ''),
        'news_changed_at': s.get('news_changed_at', ''),
        'usb_only': kit_kind.usb_only(),
        'weather': _yes('WEATHER_STATION', 'yes') and not kit_kind.usb_only(),
        'makes_network': _yes('STATION_KIT', 'no'),
    }


@features_bp.app_template_global('features_card')
def features_card():
    try:
        return Markup(render_template('features/_card.html', f=state(), labels=OFFER_LABELS))
    except Exception:
        current_app.logger.exception('features card')
        return ''


@features_bp.route('/manager/features', methods=['POST'])
def save_view():
    back = redirect(url_for('manager', tab='system') + '#featuresCard')
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    if session.get('role') != 'admin':
        flash('Only an admin can change the features.', 'error')
        return back
    said = []
    offers = request.form.get('offers', '')
    if offers and offers != kit_kind.offers():
        try:
            manager_settings.save({'offers': offers, 'changed_by': session.get('username', '')})
        except ValueError as e:
            flash(str(e), 'error')
            return back
        current_app.logger.warning('features: messages this station takes set to %s by %s', offers,
                                   session.get('username', ''))
        said.append('this station now takes %s' % OFFER_LABELS[offers].lower())
    if 'news_present' in request.form and not kit_kind.usb_only():      # 22 Nov 2026: shelter news on or off
        want = request.form.get('news_shown') == '1'
        if want != _news():
            manager_settings.save({'news': want, 'changed_by': session.get('username', '')})
            current_app.logger.warning('features: shelter news %s by %s', 'on' if want else 'off',
                                       session.get('username', ''))
            said.append('shelter news is %s' % ('on: the home page shows it' if want else
                                                 'off: the home page follows what this station takes'))
    plan = _plan()
    if plan.get('available') and 'plan_present' in request.form:
        want = request.form.get('plan_shown') == '1'
        if want != bool(plan.get('shown')):
            try:
                import comms_plan
                comms_plan.set_shown(want)
                said.append('the communications plan is %s the website' % ('on' if want else 'hidden from'))
            except (ValueError, OSError) as e:
                flash('The communications plan could not be changed: %s' % e, 'error')
                return back
    flash(('Saved: %s.' % '; '.join(said)) if said else 'Nothing changed.', 'success' if said else 'info')
    return back
