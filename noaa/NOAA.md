# NOAA Weather Radio (2026-10-17)

Plays NOAA Weather Radio to every phone on the network at /info/noaa/
(sound at /noaa/stream, an ordinary MP3 stream; status at /noaa/status.json).

Set on the Manager's General tab, "NOAA Weather Radio" card (admin):
on/off; source = radio dongle or internet stream; station (frequency),
gain and tuning correction for the dongle; a list of internet streams,
"try the others if it stops", and your own stream addresses.

* The sound is only fetched while someone listens (and a minute after), and
  everyone shares one copy: an internet stream uses about 14 MB an hour
  (32 kbit/s) only while in use.
* Simi Valley: KWO37, 162.550 MHz (Mt. Lukens; Los Angeles and Ventura counties).
  It has no working internet stream (2026-10-17); the built-in streams are
  other areas, for testing or for when there is no dongle.
* Radio dongle: RTL-SDR (e.g. RTL-SDR Blog V4).  Once per server:
      echo 'blacklist dvb_usb_rtl28xxu' | sudo tee /etc/modprobe.d/rtl-sdr-blacklist.conf
      sudo modprobe -r dvb_usb_rtl28xxu
  The container sees the whole USB tree (/dev/bus/usb) with USB devices
  allowed, so a dongle plugged in later works without a restart.
* Files: data/forms/submissions/manager/noaa/ settings.json (Manager),
  status.json (service), check.json (Manager asks for the streams to be tested).
* Tests: python3 noaa/tests/test_noaa_stream.py (needs ffmpeg),
  python3 winlink_forms/tests/test_noaa_20261017.py.
