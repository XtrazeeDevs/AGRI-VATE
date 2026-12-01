# AGRIVATE — PC + Mobile-ready editable project

This is a cleaned-up, modular version of the supplied Flask marketplace code.

## What is included

- Responsive PC and mobile UI
- User registration/login
- Product listings
- Product image uploads
- Search and categories
- Seller page
- Shopping cart
- Checkout
- Orders
- SQLite database
- PWA manifest/service worker
- Windows launcher
- PyInstaller build script
- Separate HTML/CSS/Python files so the code can be edited later

## PC development

Install Python 3.11+.

```bash
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
python run_pc.py
```

The browser opens on the PC at:

```text
http://127.0.0.1:5000
```

The server also listens on your local network. When `run_pc.py` starts, it prints a phone URL such as `http://192.168.1.25:5000`.

**To use it on a phone:**
1. Connect the PC and phone to the same Wi-Fi network.
2. Start the app with `python run_pc.py` or double-click `start_pc.bat`.
3. Read the `On your phone (same Wi-Fi)` address printed in the terminal.
4. Enter that address in Chrome or another mobile browser.
5. Keep the PC and terminal window running while using the app.

If Windows Firewall asks, allow Python on **Private networks**. If the phone cannot connect, check that both devices are on the same Wi-Fi and that your router does not enable client/AP isolation.

You can also double-click `start_pc.bat`.

## Build a Windows EXE

Run:

```text
build_pc.bat
```

The executable is created at:

```text
dist\TodorokiMarket.exe
```

The EXE is a local desktop launcher for the Flask application.

## Mobile

The frontend is responsive and includes PWA files.

For quick local testing, use the same-Wi-Fi steps above. To install it as a PWA from a phone, deploy it to a reachable HTTPS server first, then open it in the browser and choose "Install app" / "Add to Home Screen". Browsers generally require HTTPS (or localhost) for service workers and PWA installation. The local HTTP address is useful for testing the responsive layout, but may not offer full PWA installation.

For a true Android/iOS store app, the same web frontend can later be wrapped with Capacitor or rebuilt as a native client while keeping the Flask API/backend.

## Where to edit later

- `app.py` — backend, database, routes, login, products, cart and checkout
- `templates/*.html` — pages and page structure
- `static/app.css` — PC/mobile design
- `static/manifest.json` — PWA app name/icon/theme
- `static/sw.js` — offline/cache behavior
- `run_pc.py` — desktop launcher
- `requirements.txt` — Python packages
- `agrivate.db` — generated database; do not edit manually while the app is running
- `uploads/` — uploaded product images

## Important production changes

Before publishing this online:

1. Set a strong `TODOROKI_SECRET` environment variable.
2. Use HTTPS.
3. Add CSRF protection.
4. Add proper server-side validation and rate limiting.
5. Use a production WSGI server instead of Flask's development server.
6. Move SQLite to PostgreSQL/MySQL if the marketplace becomes multi-user/high traffic.
7. Configure secure session cookies.
8. Add payment processing only after selecting a payment provider and implementing its server-side verification.

## Project structure

```text
agrivate_market_app/
├── app.py
├── run_pc.py
├── requirements.txt
├── build_pc.bat
├── start_pc.bat
├── README.md
├── templates/
│   ├── base.html
│   ├── shop.html
│   ├── login.html
│   ├── register.html
│   ├── sell.html
│   ├── cart.html
│   └── orders.html
├── static/
│   ├── app.css
│   ├── manifest.json
│   ├── sw.js
│   └── register-sw.js
└── uploads/
```


## AGRIVATE design
The marketplace UI is agriculture-focused with a green marketplace theme, product categories for crops, livestock, seeds, farm tools, and fertilizer/supplies. The original Flask, SQLite, account, seller, cart, checkout, order, upload, and mobile-network functionality is retained.

## Seller and authentication updates

- Guests who open **Sell** or **Cart** are redirected directly to the login page.
- The login page preserves the requested destination, so after signing in the user can continue to Sell or Cart.
- Sellers can edit their own listing name, category, price, stock, description, and photo.
- Existing listing photos can be replaced or removed.
- Sellers have a **Seller Orders** page showing orders containing their products.
- Sellers can move an item from **Processing** to **On the way**, then to **Completed**.
- Buyer orders show the current item/order status.
- Existing databases are upgraded automatically with the new seller-order fields.
