# AGRIVATE

AGRIVATE is an agriculture marketplace for buying and selling products. It is built with Flask and SQLite. It runs on your PC and is reached from phones and other devices through a secure public link (online mode).

## Features

- User accounts and clickable profiles (email addresses are never shown to other people)
- Show/Hide password button on login and register that works on phones
- Product listings and photos
- Categories: Crops, Livestock, Seeds, Meat, Animal Produce, Other
- Registering logs you in immediately; registering an email that already has an account says so
- Search and product categories
- Product details with full images and descriptions
- Shopping cart and checkout (Meetup or Delivery)
- Purchases for buyers and orders for sellers
- Buyer and seller chat, with a Message button on other users' profiles
- Meetup checkout posts an order card in the chat showing the item(s) being bought (photo, quantity, price, status)
- Quick replies for buyers and sellers
- Unsend your own messages (removed for both people)
- Live message and notification badges, and notifications for new listings
- Sellers cannot buy their own listings
- Mobile-friendly design and PWA support

---

## 1. First-time setup (do this once)

1. Install **Python 3.11 or newer** from python.org. Tick "Add Python to PATH" in the installer.
2. Install the Cloudflare tunnel tool, which creates the public link. In Command Prompt run:

   ```
   winget install --id Cloudflare.cloudflared
   ```

   Then close and reopen Command Prompt. (If winget is not available, download `cloudflared-windows-amd64.exe` from Cloudflare, rename it to `cloudflared.exe`, and put it in this project folder next to `run_pc.py`.)

That is all. Packages (Flask, waitress) are installed automatically the first time you start the app.

## 2. Run the app (online mode is the standard way)

Double-click **`start_pc.bat`**, or run:

```
python -m pip install -r requirements.txt
python run_pc.py
```

After a few seconds the window prints a box like this:

```
==================================================================
  AGRIVATE is online - PUBLIC LINK (changes every time you start the app)

      https://random-words.trycloudflare.com
==================================================================
```

- Open that link on your phone, tablet or any computer, on **any network** (Wi-Fi or mobile data). It is https.
- On this PC you can also use `http://127.0.0.1:5000`.
- The latest link is also saved in `public_link.txt`.
- **Keep the window open.** When the window closes or the PC sleeps or shuts down, the link stops working.
- The free link is new each time you start the app. Send people the new one, or set up a permanent link (section 4).

## 3. Use it on a phone

1. Open the link in the phone's browser.
2. Optional: install it like an app. Android Chrome: menu, then "Install app" / "Add to Home screen". iPhone Safari: Share, then "Add to Home Screen".

Notes for installed copies: with the free link, the address changes between sessions, so an app installed from an old link will not open. Use a permanent link (section 4) if you want people to install it.

## 4. Optional: a permanent link that never changes

The free link is random each time. For a fixed address (for example `https://shop.yourdomain.com`) you need a free Cloudflare account and a domain managed in it.

1. In the Cloudflare dashboard open Zero Trust, then Networks, then Tunnels, and create a tunnel (type: Cloudflared). Menu names can change slightly over time.
2. Copy the **token** Cloudflare shows (a long text starting with `ey...`).
3. In the tunnel's **Public Hostname** settings, add your address (for example `shop.yourdomain.com`) with service type **HTTP** and URL **`localhost:5000`**.
4. In this project folder create two one-line text files:
   - `tunnel_token.txt` containing the token
   - `public_url.txt` containing your address, for example `https://shop.yourdomain.com`
5. Start the app with `start_pc.bat` as usual. It now uses your permanent address.

(Instead of the files you can set the environment variables `AGRIVATE_TUNNEL_TOKEN` and `AGRIVATE_PUBLIC_URL`.)

## 5. Optional: host it online 24/7 instead of on your PC

Use any host that runs Python/Flask (Render, Railway, PythonAnywhere, a VPS).

- Start command on a Linux host: `waitress-serve --port=$PORT app:app` (run `python -c "import app; app.init_db()"` once first).
- Set these environment variables:
  - `AGRIVATE_SECRET` = a long random string
  - `AGRIVATE_BEHIND_PROXY` = `1`
  - `AGRIVATE_SECURE_COOKIES` = `1`
- Attach a **persistent disk** for `agrivate.db` and the `uploads/` folder. Many free plans erase files on restart, which would delete accounts and photos.

## Access Database

``
python -c "import sqlite3; c=sqlite3.connect('agrivate.db'); print(c.execute('select id,name,category,price,stock from products').fetchall())"
``

## Troubleshooting

- **"NO PUBLIC LINK: cloudflared is not installed"**: do step 2 of the setup, then reopen the terminal and start again.
- **The link does not open on the phone**: wait about 10 seconds after it appears and retry; make sure the PC is on, awake and the window is still open.
- **The link changed**: that is normal for the free link. Use the new one, or set up a permanent link (section 4).
- **Port already in use**: close the other copy of the app, or use another port: `set PORT=5001` then `python run_pc.py`.
- **Everyone got logged out**: the file `secret.key` was deleted or `AGRIVATE_SECRET` changed. Keep `secret.key` safe.

## Safety and privacy

- Email addresses are used only to log in. They are not shown on profiles, listings or orders.
- The app listens only on this PC. Phones connect through the Cloudflare tunnel, so you do **not** need to open any router ports. Do not open router ports for this app.
- There is no limit on login attempts and no email verification. Tell people to use strong passwords.
- Back up `agrivate.db` and the `uploads/` folder regularly. They hold all accounts, orders, messages and photos. Do not share `secret.key`.

## Edit the project

- `app.py` — backend and database
- `run_pc.py` — online-mode launcher (server + public link)
- `templates/` — HTML pages
- `static/app.css` — design and mobile layout
- `static/manifest.json` — PWA settings
- `static/sw.js` — service worker
- `uploads/` — product images

The SQLite database (`agrivate.db`) is created automatically when the app runs.
