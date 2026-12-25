# SOP: Winlink gateway during an activation

## When an activation starts (on the gateway PC)
1. **RMS Trimode:** raise "Max daily usage" from 120 to **240 minutes** per user.
   - Keep the session timeout at **30–40 minutes**, so one station cannot hold the channel.
   - Winlink's default for HF gateways is 30 min per UTC day; Packet and Telnet have no daily limit.
2. **Auto-update:** turn it off in RMS Relay and RMS Trimode, so nothing restarts mid-activation.
3. **VARA windows:** keep them minimized to save CPU; check the CPU on the VARA gauges.
4. **RMS Relay:** check it shows "Radio network enabled" and that its hybrid partner still connects.

## While it runs: watch for poor connections tying up the radio
- A weak HF session can hold the channel for the whole session timeout while moving almost no data.
- **What to look for:**
  - in Trimode: a long session with repeated retries and very few bytes moved;
  - in VARA HF: a low speed level that isn't climbing, or long stretches of retransmits;
  - the same station reconnecting again and again.
- **What to do:**
  - Let the session timeout end it, or end it in Trimode if higher-priority traffic is waiting.
  - Suggest the station use VHF/UHF (VARA FM) or the mesh (Telnet P2P) if it is local.
  - Note the call sign, time and reason in the station log.
  - If one station keeps doing it, lower that user's limit in Trimode's per-user settings.

## When the activation ends
- Set the daily limit back to 120 minutes and turn auto-update back on.
- Make a gateway backup and add it in the Manager (Backups → Network device settings → Winlink gateway PC).
