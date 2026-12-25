# shellcheck shell=bash
# progress.sh - "still working" lines for the install scripts (2026-10-21).
#
# Source it, then wrap any step that can sit quiet for more than a few seconds:
#
#     . "$APP/setup/progress.sh"
#     busy "Loading image 3 of 14 (pat, 210 MB)" 8 docker load -q -i pat.tar
#
# On a screen (PuTTY) it shows one line that updates every quarter second:
#     | 0:05 (usually about 8 s)  Loading image 3 of 14 (pat, 210 MB)
# and finishes with
#     ok  Loading image 3 of 14 (pat, 210 MB)   0:06
# Past twice the estimate it says "taking longer than usual, still working".  Into a log file (nohup)
# it writes a start line, a "still working" line each minute, and the finish line instead.
#
# The step's own output goes to a temporary file; if the step fails, its last lines are shown.
# The exit status is the step's own.  busy_sudo asks for the sudo password first, so the
# password question is never hidden behind the moving line.

_busy_fmt() { local s=$1; printf '%d:%02d' $((s/60)) $((s%60)); }
_busy_est() {  # 8 -> "about 8 s", 150 -> "about 3 min"
    local e=$1
    if [ "$e" -lt 60 ]; then printf 'about %d s' "$e"
    else printf 'about %d min' $(( (e+30)/60 )); fi
}

busy() {  # busy "what it is doing" ESTIMATE_SECONDS command [args...]
    local label=$1 est=${2:-0}; shift 2
    local log; log="$(mktemp)"
    local t0=$SECONDS el rc pid i=0 spin='|/-\' hint
    "$@" > "$log" 2>&1 < /dev/null &
    pid=$!
    if [ -t 1 ]; then
        local cols line; cols="$(tput cols 2>/dev/null || echo 80)"; [ "$cols" -gt 20 ] 2>/dev/null || cols=80
        while kill -0 "$pid" 2>/dev/null; do
            el=$((SECONDS-t0))
            if [ "$est" -gt 0 ] && [ "$el" -gt $((est*2+10)) ]; then hint="taking longer than usual, still working"
            elif [ "$est" -gt 0 ]; then hint="usually $(_busy_est "$est")"
            else hint="working"; fi
            # time first, so a narrow window cuts the end of the label, not the clock
            line="$(printf '   %s %s (%s)  %s' "${spin:i++%4:1}" "$(_busy_fmt "$el")" "$hint" "$label")"
            printf '\r\033[K%s' "${line:0:$(( cols - 1 ))}"   # never wider than the window, or \r can't go back
            sleep 0.25
        done
        wait "$pid"; rc=$?
        printf '\r\033[K'
    else
        printf '   %s ... (%s)\n' "$label" "$( [ "$est" -gt 0 ] && _busy_est "$est" || echo 'working')"
        local next=60
        while kill -0 "$pid" 2>/dev/null; do
            sleep 1
            el=$((SECONDS-t0))
            [ "$el" -ge "$next" ] && { printf '   ... still working: %s (%s)\n' "$label" "$(_busy_fmt "$el")"; next=$((next+60)); }
        done
        wait "$pid"; rc=$?
    fi
    el=$((SECONDS-t0))
    if [ "$rc" -eq 0 ]; then
        printf '   ok  %s   %s\n' "$label" "$(_busy_fmt "$el")"
    else
        printf '   FAILED (%s)  %s   %s\n' "$rc" "$label" "$(_busy_fmt "$el")"
        tail -8 "$log" | sed 's/^/      | /'
    fi
    # the install log (setup.sh sets SETUP_LOG): the result, and the step's last lines if it failed
    if [ -n "${SETUP_LOG:-}" ] && [ "$SETUP_LOG" != /dev/null ]; then
        { printf '%s    %s  %s  (%s, usual %ss)\n' "$(date +%H:%M:%S)" "$( [ "$rc" -eq 0 ] && echo ok || echo "FAILED($rc)")" "$label" "$(_busy_fmt "$el")" "$est"
          [ "$rc" -eq 0 ] || tail -20 "$log" | sed 's/^/            | /'; } >> "$SETUP_LOG" 2>/dev/null
    fi
    rm -f "$log"
    return "$rc"
}

busy_sudo() {  # same as busy, but asks for the sudo password first (on its own line)
    sudo -v || return 1
    busy "$@"
}

busy_wait() {  # busy_wait "Waiting for the programs to start" 20   (a plain pause, shown counting)
    busy "$1" "$2" sleep "$2"
}
