# Loan officer accounts: sign in and manage users

For the team running the RuriBot demo. Design and reasons: `docs/adr/0003-officer-accounts.md`.

Loan officers sign in with their own username and password. The **officer screen** (`/`) needs a sign-in. The **Borrower view** (`/borrower`) does not: it is a simulated screen with synthetic data only.

---

## 1. Sign in and sign out

1. Open the site:
   - Live: https://amihan-inclusive-payments-theta.vercel.app/
   - Local: http://127.0.0.1:8000/
2. You are sent to the sign-in page. Enter your **username** and **password**, then select **Sign in**.
3. To leave, select **Sign out** in the header of the officer screen.

What to expect:

| Situation | What happens |
|---|---|
| Wrong username or password | "The username or password is not right." The message is the same for both, so it does not reveal which usernames exist. |
| You stay signed in | For one working day (10 hours), then you sign in again. |
| Your account is disabled | You are signed out on your next click. |
| The server's `SESSION_SECRET` changes | Everyone is signed out. |
| "Officer sign-in is not set up on this server" | The server has no account store or no `SESSION_SECRET`. See section 5. |

Usernames are not case-sensitive (`Demo.Officer` is the same as `demo.officer`).

### Change your own password

Signed in on the officer screen, select **Account** (top right), enter your current password and the
new one twice (at least 12 characters, different from the current one), then **Change password**.
You stay signed in; use the new password next time. A forgotten password cannot be changed here:
ask the team to reset it (section 3, "Reset a password").

---

## 2. Where accounts are kept

| Where the app runs | Accounts are stored in |
|---|---|
| Live site (Vercel) | The `officers` table in the Neon database |
| Your computer, with `DATABASE_URL` set | The same database `DATABASE_URL` points to |
| Your computer, without `DATABASE_URL` | `ruri-bot/prototype/.case_store/officers.json` (git ignores it) |

Local and live accounts are separate. Creating `demo.officer` on your computer does not create it on the live site.

Passwords are never stored. Only a salted scrypt hash is kept, so nobody, including the team, can read a password back. A forgotten password is reset, not recovered.

---

## 3. Manage accounts

Run every command from `ruri-bot/prototype`. Commands below are for PowerShell on Windows. On macOS or Linux use `.venv/bin/python` instead of `.venv\Scripts\python.exe`.

### Choose local or live first

**Local accounts** (your computer, no database): run the commands as they are.

**Live accounts** (Neon): set `DATABASE_URL` for this PowerShell window only. It is not saved anywhere and ends when you close the window.

```powershell
$env:DATABASE_URL = "postgresql://..."   # the Neon string from Vercel > Settings > Environment Variables
```

Check which store you are using before changing anything:

```powershell
.venv\Scripts\python.exe officers.py list
```

### Create an officer

```powershell
.venv\Scripts\python.exe officers.py add maria.santos
```

It asks for the password once and does not show what you type. To set it without a prompt (for example in a script):

```powershell
$env:OFFICER_PASSWORD = "a-long-password-here"
.venv\Scripts\python.exe officers.py add maria.santos
Remove-Item Env:OFFICER_PASSWORD
```

Rules:
- **Username:** 3 to 40 characters; lower-case letters, digits, `.`, `_` or `-`; starts with a letter or digit. Example: `maria.santos`.
- **Password:** at least 12 characters. A generated one is best:
  ```powershell
  .venv\Scripts\python.exe -c "import secrets; print('ruri-' + secrets.token_urlsafe(12))"
  ```
- Give the password to the officer privately (not in a group chat or a ticket).

### Reset a password

```powershell
.venv\Scripts\python.exe officers.py passwd maria.santos
```

The old password stops working at once. Sessions already open stay open until they expire or the account is disabled.

### Disable and enable an officer

```powershell
.venv\Scripts\python.exe officers.py disable maria.santos   # cannot sign in; open sessions end on the next click
.venv\Scripts\python.exe officers.py enable maria.santos
```

Disable rather than delete. The Case timeline names officers by what they recorded, and a disabled account keeps that history clear. There is no delete command.

### List officers

```powershell
.venv\Scripts\python.exe officers.py list
```

Prints each username and `active` or `disabled`. Passwords and hashes are never shown.

---

## 4. Demo account

A demo account, `demo.officer`, exists on the live site and on the developer's computer, each with its own password. Ask the demo team for it. To give someone their own access, create a named account (section 3) instead of sharing `demo.officer`.

---

## 5. Set up sign-in on a new server

Needed once per environment (for example a new Vercel project). The live project already has all of this.

1. **Database:** set `DATABASE_URL` (Neon).
2. **Session secret:** set `SESSION_SECRET` to a random value of 32+ characters, as a sensitive variable for production and preview:
   ```powershell
   .venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
   ```
   Changing it later signs every officer out.
3. **Table:** create the `officers` table (safe to run again):
   ```powershell
   $env:DATABASE_URL = "postgresql://..."
   .venv\Scripts\python.exe pg_store.py migrate
   ```
4. **First officer:** `officers.py add <username>` (section 3).
5. **Redeploy**, because Vercel only applies variables to new builds.

Without `SESSION_SECRET` or a database, officer sign-in on Vercel fails closed: nobody can sign in, and the Borrower view still works.

`DEMO_PASSWORD` is no longer used and can be deleted from Vercel.

---

## 6. Troubleshooting

| Problem | Check |
|---|---|
| Correct password refused | Is the account disabled (`officers.py list`)? Are you using the right store: local or live (section 2)? |
| `officers.py list` shows nobody | `DATABASE_URL` may not be set in this window, so you are looking at the local file. |
| "No officer store" from `officers.py` | `VERCEL_ENV` is set in your shell. Remove it, or set `DATABASE_URL`. |
| `relation "officers" does not exist` | Run `pg_store.py migrate` against that database (section 5, step 3). |
| "Officer sign-in is not set up on this server" | Set `SESSION_SECRET` and `DATABASE_URL` on Vercel, then redeploy. |
| Signed out unexpectedly | Ten hours passed, the account was disabled, or `SESSION_SECRET` changed. |

---

## 7. Rules

- Synthetic data only. Never use a real borrower's name as a username or in a password.
- One account per person. Do not share accounts, so the Case timeline shows who did what.
- Never commit passwords, `SESSION_SECRET` or `DATABASE_URL`. Only `.env.example`, with empty values, is in git.
- The agent never decides: an officer account lets a person record a decision on the officer screen. No account, role or script lets the agent approve or decline.
