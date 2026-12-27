# Orbit • 2FA Toolkit

An offline Python authenticator for Windows. The app generates time-based one-time passwords (TOTP) from setup keys supplied by your services. It never asks for your website passwords.

## Start in under a minute

1. In File Explorer, right-click the ZIP and choose **Extract All**. Open the extracted folder.
2. Double-click **Start Orbit.cmd**. Windows may hide the .cmd extension.
3. Choose **Try demo**, select a sample account and enter the displayed code in **Practice sign-in**. Click **Check** before the countdown ends. You can also copy and paste the code. The demo cannot save accounts.
4. Choose **Exit demo**. To save accounts, choose a unique vault password of at least 12 characters, repeat it and click **Create vault**. A long, memorable passphrase works well. There is no password reset.

Orbit needs Windows 10 or 11 and Python 3.10+ with Tcl/Tk. No pip packages, admin access or network connection are needed for the app. If necessary, [get Python for Windows](https://www.python.org/downloads/windows/) with Tcl/Tk and the launcher. To start from a terminal in the extracted folder, run `py -3 orbit.py` or `python orbit.py`.

## Connect an account

1. On the service's own website, open security settings. Choose two-factor authentication, then an authenticator app. If you see only a QR code, look for **Can't scan?**, **Enter manually** or **Show setup key**.
2. In Orbit, click **Add account**. Enter the service name, an optional username and the **setup key**. This is the long Base32 key, not the rotating number, a recovery code or your website password. Alternatively, use **Setup link** for an entire `otpauth://totp/…` link. Orbit reads it locally.
3. Keep SHA1, 6 digits and 30 seconds unless the service gives different settings. Click **Add account**, then enter the displayed code on the site to complete enrollment. Wait for the site to confirm success.
4. Store the website's recovery codes separately, somewhere safe outside this PC. Test another way back into your account before removing an existing authenticator.

The app supports SHA1, SHA256 and SHA512, 6 or 8 digits, and periods of 5–300 seconds. Keys must decode to 10–256 bytes. There is no camera or QR image reader, push approval, SMS, counter-based HOTP, cloud sync or account recovery. Demo keys are public and for practice only.

## Everyday use

- **Find** an account with Ctrl+F. Press Enter to open the first search match.
- **Copy code** copies just the digits. Ctrl+C does the same when a text field is not focused. **Hide** masks the number until you show it again.
- **Manage** renames a service or username. Removing an entry requires confirmation and cannot turn off 2FA on the service.
- **Lock vault** or Ctrl+L locks immediately. The vault locks after five minutes without a click, keypress or scroll in the app. Esc goes back or locks from the account screen.
- If a code fails, check the service and username, wait for a fresh code, and sync Windows time in **Settings → Time & language → Date & time**. Verify the key, algorithm, digits and period against the site's instructions.

## Privacy and limits

The vault lives at `%LOCALAPPDATA%\Orbit2FA\vault.bin`, outside this project. Moving the app folder does not move your vault. The adjacent lock file coordinates saves. The app keeps account names and keys together inside the encrypted vault. It never writes a plaintext key file or sends your data to a server.

The file uses Windows Data Protection (DPAPI) for the current Windows user with password-derived optional entropy. PBKDF2-HMAC-SHA256 uses a random 16-byte salt and 600,000 iterations. A separate portion of the derived material authenticates the stored JSON with HMAC-SHA256 inside the protected data. Writes use an encrypted temporary file and a same-directory rename. A second window cannot silently replace a newer vault revision.

**Plan for losing access.** The Windows profile, typically this PC, and your vault password are all needed. Copying the file alone to another PC is not a recovery plan. Losing the password, deleting the file or reinstalling Windows can lock you out. Never share a vault file, setup key, QR code, setup link, recovery code or live sign-in code. Do not commit personal data to a repository.

When you choose Copy code, Orbit asks Windows to exclude that copy from history and cloud sync. It tries to clear its own clipboard entry on expiry, after 15 seconds, on lock or on exit, whichever comes first. It skips a changed clipboard. Other apps may still see copied codes. Orbit cannot clear setup keys you pasted from another app, third-party histories or a clipboard left behind after a crash.

This is an educational project without an independent security audit. An unlocked session, malware or a modified copy of the source can expose secrets. Python cannot guarantee that all memory copies are erased. Keeping your browser and authenticator on the same PC reduces separation. Keep another recovery method, especially for important accounts.

## Source and tests

| File | Purpose |
| --- | --- |
| orbit.py | App screens, countdown, demo, account workflow and idle lock |
| paint.py | DPI-scaled Tk widgets and vector interface |
| tokens.py | Base32, setup links and RFC 6238 code calculation |
| vault.py | Windows encryption, password derivation and safe file replacement |
| clip.py | Windows clipboard handling |
| tests/ | Unit tests and hidden-window workflow tests |

In PowerShell, open the project folder and run `py -3 -B -m unittest discover -s tests -v` or `& '.\Start Orbit.cmd' --test`. Tests use public examples and temporary files. Clipboard calls are mocked to leave your clipboard untouched.

The code derives the current time step from Unix time, encodes it as an eight-byte counter and uses Python's HMAC implementation. It selects digits according to RFC 6238 and preserves leading zeros. Tests include all 18 reference values for the three hash algorithms in Appendix B and checks around a time-step boundary.

### References

- [RFC 6238 and Appendix B test vectors](https://www.rfc-editor.org/rfc/rfc6238.html#appendix-B)
- [Authenticator setup link format](https://github.com/google/google-authenticator/wiki/Key-Uri-Format)
- [Microsoft Windows Data Protection](https://learn.microsoft.com/en-us/windows/win32/api/dpapi/nf-dpapi-cryptprotectdata)
- [Microsoft clipboard formats](https://learn.microsoft.com/en-us/windows/win32/dataxchg/clipboard-formats)
- [Python HMAC](https://docs.python.org/3/library/hmac.html) and [password-based key derivation](https://docs.python.org/3/library/hashlib.html#hashlib.pbkdf2_hmac)
