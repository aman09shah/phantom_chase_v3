"""A signature on the save, so a save edited by hand is known for one.

The save is plain JSON in the player's own folder: anyone can open it and give themselves a
million coins.  An offline game cannot stop that -- the key below ships inside the game, and
anyone determined can dig it out -- so this is a deterrent to a text editor, not a lock.  It
does not punish: an edited save still loads with everything in it, and is marked as edited
(the game keeps the mark from then on, and the Stats screen shows it).  A false alarm, from a
disk or an antivirus mangling the file, therefore costs nobody their progress.

There is nothing here worth more than that: no purchases with real money and no online
leaderboard.  Either of those would need checking on a server, which no signature replaces.
"""

import hashlib
import hmac
import json

KEY = bytes.fromhex("7f3c19a2d84e6b05c1e9f27a4b8d3016e5a9c2f47d1b08e63a5f9c2d71e4b80c")
FIELD = "signature"


def _canonical(data):
    """The save as it will read back from disk, in one fixed spelling."""
    body = json.loads(json.dumps({k: v for k, v in data.items() if k != FIELD}))
    return json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")


def sign(data):
    """The save with its signature added."""
    return {**data, FIELD: hmac.new(KEY, _canonical(data), hashlib.sha256).hexdigest()}


def check(data):
    """'signed', 'unsigned' (a save from before signatures) or 'edited'."""
    given = data.get(FIELD)
    if not isinstance(given, str):
        return "unsigned"
    expected = hmac.new(KEY, _canonical(data), hashlib.sha256).hexdigest()
    return "signed" if hmac.compare_digest(given, expected) else "edited"
