# Security and leaks

If you find private data, course material or a security problem here, please don't open a public issue. Use
**Security → Report a vulnerability** on this repository.

If you pushed something private yourself: revoke any key first, because deleting the file or commit does not take it
back. Then report it the same way so the history can be cleaned.

## What the kit protects against, and what it can't
- Study Hub runs a small server that only this computer can reach. Its page needs a secret address and its requests a token,
  both new each time. Course texts are cleaned before they are shown.
- A program that runs under your own user account can do what you can: read the course files and `_hub/study_guides.db`, and ask
  the system for the AI key. Encryption protects the key in a copied or synced folder and from other users of the computer.
- The Live AI calls the provider straight from the app's page, with your key and no server in between. Use a key with a spending limit.
- Reading a video link downloads from that site with yt-dlp, the newest version from PyPI. Add only links you trust.
