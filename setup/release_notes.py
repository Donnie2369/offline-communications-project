#!/usr/bin/env python3
"""Draft the GitHub release notes for a release from docs/WHATS-NEW.md (23 Nov 2026; rule in docs/RELEASING.md).

    python3 setup/release_notes.py 2026.11.22.5-test --since 2026.11.22.4-test [--channel "Field Test"]

Takes every WHATS-NEW line of the versions after --since, up to and including the version asked for (newest first in
the file), and sorts them into the release notes' sections: Before or after you update, New, Changed, Fixed, Security.
For a Stable release, --since is the previous Stable version, so the notes cover everything Stable users skipped.
Known issues and Tested on are left for the person releasing to fill in.  Prints the notes; changes nothing.
"""
import argparse
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WHATS_NEW = os.path.join(HERE, '..', 'docs', 'WHATS-NEW.md')
SECTIONS = ['Before or after you update', 'New', 'Changed', 'Fixed', 'Security']


def versions(text):
    """[(version, [lines])] in file order (newest first)."""
    out = []
    for line in text.splitlines():
        m = re.match(r'^## (\S+)\s*$', line)
        if m:
            out.append((m.group(1), []))
        elif out and line.startswith('- '):
            out[-1][1].append(line[2:].strip())
        elif out and line.startswith('  ') and out[-1][1]:
            out[-1][1][-1] += ' ' + line.strip()
    return out


def section_of(line):
    low = line.lower()
    if low.startswith(('after updating', 'before updating', 'after you update', 'before you update')) \
            or 'setup.sh host' in low:
        return 'Before or after you update', line
    for word, sec in (('new', 'New'), ('fixed', 'Fixed'), ('fix', 'Fixed'), ('changed', 'Changed'),
                      ('security', 'Security')):
        m = re.match(r'^%s\s*:\s*(.*)$' % word, line, re.I)
        if m:
            return sec, m.group(1)[:1].upper() + m.group(1)[1:]
    if low.startswith(('usb security', 'security')):
        return 'Security', line
    return 'Changed', line


def draft(version, since, channel, text):
    vs = versions(text)
    names = [v for v, _ in vs]
    if version not in names:
        raise SystemExit('No "## %s" in docs/WHATS-NEW.md' % version)
    if since and since not in names:
        raise SystemExit('No "## %s" in docs/WHATS-NEW.md (the previous release on this channel)' % since)
    start = names.index(version)
    end = names.index(since) if since else start + 1
    if end <= start:
        raise SystemExit('--since must be older than the version (further down the file)')
    picked = vs[start:end]
    by = {s: [] for s in SECTIONS}
    seen = set()
    for _, lines in picked:
        for line in lines:
            sec, body = section_of(line)
            if body.lower() in seen:      # the same step repeated by several versions: once
                continue
            seen.add(body.lower())
            by[sec].append(body)
    short = version[:-5] if version.endswith('-test') else version
    out = ['# %s %s' % (channel, short), '',
           '<!-- Summary: one to three plain sentences on what this release is for. -->', '']
    out.append('**Covers:** %s' % (', '.join(v for v, _ in picked)))
    out.append('')
    for sec in SECTIONS:
        if sec == 'Before or after you update' and not by[sec]:
            out += ['## %s' % sec, 'Nothing extra: press **Install now**.', '']
            continue
        if by[sec]:
            out += ['## %s' % sec] + ['- ' + b for b in by[sec]] + ['']
    out += ['## Known issues', '- <!-- what still goes wrong, and what to do; "None known" if none -->', '',
            '## Tested on', '- <!-- the stations and laptops it ran on (QTH, go box, Pi, phones, boot stick laptops) -->', '',
            '## Checking it',
            'Signed with the project key (`release/MANIFEST.txt.minisig`); stations check every file before installing.',
            'Full history: `docs/WHATS-NEW.md`.']
    return '\n'.join(out) + '\n'


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('version')
    ap.add_argument('--since', help='the previous release on the same channel (left out of the notes)')
    ap.add_argument('--channel', default='R&D', help='R&D, Field Test or Stable (for the title)')
    ap.add_argument('--whats-new', default=WHATS_NEW)
    a = ap.parse_args(argv)
    sys.stdout.write(draft(a.version, a.since, a.channel, open(a.whats_new, encoding='utf-8').read()))


if __name__ == '__main__':
    main()
