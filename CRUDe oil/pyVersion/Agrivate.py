
BASE = r"""
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="theme-color" content="#10251c">
<meta name="description" content="Todoroki Market - Your online marketplace.">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<meta name="apple-mobile-web-app-title" content="Todoroki Market">

<link rel="manifest" href="{{ url_for('static', filename='manifest.webmanifest') }}">
<link rel="icon" href="{{ url_for('static', filename='icons/icon.svg') }}">
<link rel="apple-touch-icon" href="{{ url_for('static', filename='icons/icon.svg') }}">
<link rel="stylesheet" href="{{ url_for('static', filename='css/style.css') }}">

<title>{{ title }} | Todoroki Market</title>
</head>
<body>

<header class="topbar">
  <a class="brand" href="{{ url_for('shop') }}">
    <span class="brand-icon">T</span>
    <span>TODOROKI<span class="brand-light"> MARKET</span></span>
  </a>

  <nav class="desktop-nav">
    <a href="{{ url_for('shop') }}">Discover</a>
    {% if user %}
    <a href="{{ url_for('sell') }}">My Shop</a>
    <a href="{{ url_for('orders') }}">Orders</a>
    {% endif %}
  </nav>

  <div class="nav-actions">
    <a class="cart-link" href="{{ url_for('cart') }}">
      <span>Bag</span>
      <span class="cart-count">{{ cart_count }}</span>
    </a>

    {% if user %}
      <a class="account-link" href="{{ url_for('orders') }}">
        {{ user.name }}
      </a>
      <a class="login-link" href="{{ url_for('logout') }}">Logout</a>
    {% else %}
      <a class="login-link" href="{{ url_for('login') }}">Sign in</a>
      <a class="register-link" href="{{ url_for('register') }}">Join free</a>
    {% endif %}
  </div>
</header>

<main class="main-container">
  {% with messages = get_flashed_messages(with_categories=true) %}
    {% for category, message in messages %}
      <div class="notice {{ 'error' if category=='error' else '' }}">
        {{ message }}
      </div>
    {% endfor %}
  {% endwith %}

  {{ body|safe }}
</main>

<footer class="footer">
  <div class="footer-brand">TODOROKI MARKET</div>
  <p>Discover. Shop. Sell. All in one marketplace.</p>
  <small>© 2026 Todoroki Market. All rights reserved.</small>
</footer>

<nav class="mobile-nav">
  <a href="{{ url_for('shop') }}">
    <span>⌂</span><small>Discover</small>
  </a>
  {% if user %}
  <a href="{{ url_for('sell') }}">
    <span>＋</span><small>Sell</small>
  </a>
  {% endif %}
  <a href="{{ url_for('cart') }}">
    <span>▢</span><small>Bag ({{ cart_count }})</small>
  </a>
  {% if user %}
  <a href="{{ url_for('orders') }}">
    <span>◷</span><small>Orders</small>
  </a>
  {% else %}
  <a href="{{ url_for('login') }}">
    <span>♙</span><small>Account</small>
  </a>
  {% endif %}
</nav>

<script src="{{ url_for('static', filename='js/app.js') }}" defer></script>
</body>
</html>
"""
