# Wameed (وميض)

A two-peer LAN file-transfer system: an Android app and a Windows receiver that
discover each other on the local network and exchange files, text, and URLs in
both directions over WebSocket.

## Language

**Wire Protocol**:
The complete contract of what crosses the network between the phone and the PC —
ports, message types, status vocabulary, JSON keys, and the transfer-id format.
Owned by exactly two mirrored modules: `WameedProtocol` (Kotlin) and
`protocol.py` (Python); no wire literal may appear outside them.
_Avoid_: message format, API

**Hello**:
The handshake message either peer sends after opening a WebSocket, identifying
the device and requesting pairing. One canonical form per side; every field is
always sent.
_Avoid_: handshake message, greeting

**Pairing**:
The one-time trust decision a receiving peer makes about a connecting device,
remembered by device id. Produces the statuses `paired`, `pairing_required`,
or `rejected`.
_Avoid_: authentication, login

**Transfer**:
One file moving between peers, identified by a stable transfer id derived from
filename and size (prefix `a2w-` phone→PC, `w2a-` PC→phone) so an interrupted
transfer can resume.
_Avoid_: upload, download

**Transfer Status**:
The frame stream a receiving peer sends back during a transfer:
`ready` (with resume offset), `progress`, `saving`, `saved`, `error`.
Not the same thing as the Transfer State the user sees.
_Avoid_: ack (for the whole frame; "ack" is fine for the concept of acknowledging)

**Transfer State**:
The stage a Transfer is in, the same in both directions and shown alike on
both peers: Waiting, Transferring, Interrupted, Verifying, then one **outcome**:
Completed, Cancelled or Failed. Nothing follows an outcome. There is no
user-driven pause.
_Avoid_: status (that is the wire frame stream), paused

**Interrupted**:
A Transfer stopped by a cause that passes on its own: the network dropped, the
peer app closed, the phone slept, Android stopped the work. It keeps its
partial file and resumes by itself. Not an outcome, so it never reaches history.
_Avoid_: paused, stalled, failed

**Cancel**:
A user's decision, on either peer, that they do not want this Transfer. Final
at once on the side that chose it; the other peer stops as soon as it can be
told and shows who cancelled. The partial file is removed on both peers, so
sending the same file again starts from zero. Arrives quietly: nothing
freezes, nothing lingers.
_Avoid_: stop, abort, pause

**Failed**:
The outcome for a cause that will not pass on its own and needs the user:
storage full, no write permission, the source file gone or changed, the
integrity check failed, the peer too old to talk to. Also reached when
automatic resume gives up. The partial file stays so a retry continues, except
after a failed integrity check.
_Avoid_: error (for the outcome)

**Completed**:
The outcome once the receiving peer has verified the content, not only the
size. The only outcome that announces "file arrived".
_Avoid_: saved, done, sent

**Batch**:
The files a user sends together in one go. Cancel applies to the whole batch:
files already completed stay, the rest do not go. Shown as one notification.
_Avoid_: job, group, session

**Transfer Queue**:
Batches waiting behind the active one on the same phone, sent one at a time in
the order they arrived. A queued batch is in the Waiting state.
_Avoid_: backlog, pending list

**Confirmed Bytes**:
The bytes the receiving peer confirms it wrote to disk. The only source of the
progress number, identical on both peers.
_Avoid_: sent bytes, estimated progress

**Discovery**:
How peers find each other on the LAN: UDP broadcast pings answered by pongs or
PC announcements on the discovery port. The PC announces as service `wameed_pc`,
the phone as `wameed_phone`.
_Avoid_: scanning, search

**Receiver**:
The Windows-side application (`receiver.py` / Wameed.exe). Despite the name it
also sends — both peers are full senders and receivers.
_Avoid_: server, PC app (in code)

**Keep-Alive Service**:
The Android foreground service that holds a WebSocket open to the PC, pings it,
and hosts the phone's receiving server so transfers work while the app is
backgrounded.
_Avoid_: background service, connection service (as a concept)
