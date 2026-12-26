const PAGE = "<!doctype html>
<html lang="id">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover,interactive-widget=resizes-content">
  <meta name="referrer" content="no-referrer">
  <meta name="theme-color" content="#080b10">
  <title>DW Terminal</title>
  <style nonce="__CSP_NONCE__">
    :root{color-scheme:dark;--bg:#080b10;--panel:#101720;--line:#243142;--muted:#9aa9bb;--text:#edf4fc;--accent:#8dd5c4;--owner:#173a35;--dw:#172435}
    *{box-sizing:border-box}
    html,body{width:100%;height:100%;overflow:hidden}
    body{margin:0;min-height:0;background:radial-gradient(ellipse at 50% -20%,#18302f 0,transparent 48%),var(--bg);color:var(--text);font:16px/1.5 system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
    main{width:min(760px,100%);height:100vh;height:100dvh;min-height:0;margin:0 auto;padding:env(safe-area-inset-top) 16px env(safe-area-inset-bottom);display:flex;flex-direction:column;overflow:hidden}
    header{height:68px;min-height:68px;flex:0 0 68px;display:flex;align-items:center;justify-content:space-between;border-bottom:1px solid var(--line);gap:12px}
    .brand{display:flex;align-items:center;gap:11px;font-weight:700;letter-spacing:.04em}
    .mark{width:34px;height:34px;border:1px solid #4e8b80;border-radius:11px;display:grid;place-items:center;color:var(--accent);font-size:19px}
    .sub{font-size:12px;color:var(--muted);font-weight:400;letter-spacing:0}
    #connection{font-size:12px;color:var(--muted);text-align:right}
    section{width:100%}
    #login{margin:auto 0;padding:28px 0}
    .card{background:rgba(16,23,32,.94);border:1px solid var(--line);border-radius:18px;padding:24px;box-shadow:0 18px 70px #0005}
    h1{font-size:22px;margin:0 0 6px}
    p{color:var(--muted);margin:0 0 22px;font-size:14px}
    label{display:block;font-size:13px;color:#c4d0dd;margin:15px 0 7px}
    input,textarea{width:100%;border:1px solid #334456;border-radius:11px;background:#0a1017;color:var(--text);padding:13px 14px;font:inherit;outline:none}
    input:focus,textarea:focus{border-color:var(--accent);box-shadow:0 0 0 3px #8dd5c422}
    button{border:0;border-radius:11px;background:var(--accent);color:#09201b;font:700 14px system-ui,sans-serif;padding:13px 17px;cursor:pointer}
    button:disabled{opacity:.55;cursor:wait}
    .wide{width:100%;margin-top:20px}
    .hint{font-size:12px;color:var(--muted);margin-top:15px}
    #login-error{color:#ffb5a8;min-height:20px;font-size:13px;margin-top:10px}
    #chat{display:none;flex:1;min-height:0;flex-direction:column}
    .chat-head{padding:14px 0;color:var(--muted);font-size:12px;border-bottom:1px solid var(--line)}
    #messages{flex:1 1 0;min-height:0;overflow-x:hidden;overflow-y:auto;padding:18px 2px 24px;display:flex;flex-direction:column;gap:13px;overscroll-behavior:contain}
    .message{max-width:min(88%,620px);padding:12px 14px;border:1px solid #2c3b4b;border-radius:15px;white-space:pre-wrap;overflow-wrap:anywhere}
    .message.owner{align-self:flex-end;background:var(--owner);border-color:#28584e;border-bottom-right-radius:5px}
    .message.dw{align-self:flex-start;background:var(--dw);border-bottom-left-radius:5px}
    .who{font-size:11px;font-weight:700;color:var(--accent);margin-bottom:5px}
    .body{font-size:14px}
    time{display:block;color:#9aabba;font-size:10px;margin-top:7px;text-align:right}
    .empty{margin:auto;text-align:center;color:var(--muted);font-size:14px;padding:28px}
    .composer{flex:0 0 auto;padding:12px 0 max(14px,env(safe-area-inset-bottom));border-top:1px solid var(--line);display:flex;gap:9px;align-items:flex-end;background:var(--bg)}
    textarea{flex:1 1 auto;min-width:0;min-height:48px;max-height:150px;resize:vertical}
    .send{min-width:76px;height:48px}
    .actions{display:flex;gap:8px}.spacer{flex:1}
    .quiet{background:transparent;border:1px solid var(--line);color:#c3d0dc;padding:8px 11px;font-size:12px}
    #chat-status{min-height:19px;padding:0 0 8px;color:var(--muted);font-size:12px}
    @media(max-width:480px){main{padding-left:12px;padding-right:12px}.card{padding:20px}.message{max-width:94%}.send{min-width:66px;padding:12px}}
    @media(max-height:520px){header{height:54px;min-height:54px;flex-basis:54px}#messages{padding-top:8px;padding-bottom:8px}.chat-head{padding:7px 0}.composer{padding-top:7px}}
  </style>
</head>
<body>
<main>
  <header>
    <div class="brand"><div class="mark" aria-hidden="true">D</div><div>DW TERMINAL<div class="sub">direct owner channel</div></div></div>
    <div id="connection">Belum terhubung</div>
  </header>
  <section id="login">
    <div class="card">
      <h1>Masuk ke DW</h1>
      <p>Gunakan kredensial owner DW yang sudah terdaftar. Token tidak disimpan di browser.</p>
      <form id="login-form" autocomplete="off">
        <label for="installation">Installation ID</label>
        <input id="installation" name="installation" value="dw-owner" required maxlength="96" spellcheck="false" autocapitalize="none">
        <label for="token">Owner token</label>
        <input id="token" name="token" type="password" required minlength="32" autocomplete="off" spellcheck="false">
        <button class="wide" id="login-button" type="submit">Hubungkan</button>
        <div id="login-error" role="alert"></div>
      </form>
      <div class="hint">Koneksi memakai HTTPS dan autentikasi HMAC. Jangan masukkan token pada perangkat bersama.</div>
    </div>
  </section>
  <section id="chat" aria-label="Percakapan DW">
    <div class="chat-head">
      <div class="actions"><span>Percakapan owner ↔ DW</span><span class="spacer"></span><button class="quiet" id="logout" type="button">Keluar</button></div>
    </div>
    <div id="messages" aria-live="polite"><div class="empty">Belum ada pesan.</div></div>
    <div id="chat-status" role="status">Menunggu pesan.</div>
    <form class="composer" id="send-form">
      <textarea id="message-input" maxlength="4000" rows="1" placeholder="Tulis pesan untuk DW…" required></textarea>
      <button class="send" id="send-button" type="submit">Kirim</button>
    </form>
  </section>
</main>
<script nonce="__CSP_NONCE__">
(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const login = $("login");
  const chat = $("chat");
  const connection = $("connection");
  const messages = $("messages");
  const chatStatus = $("chat-status");
  const loginError = $("login-error");
  const loginButton = $("login-button");
  const sendButton = $("send-button");
  let session = null;
  let pollHandle = null;
  let cursor = 0;
  const rendered = new Set();
  const optimistic = new Map();
  let refreshing = false;

  function hex(bytes) {
    return Array.from(new Uint8Array(bytes), (value) => value.toString(16).padStart(2, "0")).join("");
  }

  async function signedRequest(method, path, payload) {
    if (!session) throw new Error("Sesi telah berakhir. Silakan masuk kembali.");
    const body = method === "POST" ? JSON.stringify(payload) : "";
    const digest = hex(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(body)));
    const timestamp = String(Math.floor(Date.now() / 1000));
    const nonce = crypto.randomUUID();
    const key = await crypto.subtle.importKey(
      "raw",
      new TextEncoder().encode(session.token),
      { name: "HMAC", hash: "SHA-256" },
      false,
      ["sign"]
    );
    const canonical = [method, path, timestamp, nonce, digest, session.installationId, "installation-v1"].join("\
");
    const signature = hex(await crypto.subtle.sign("HMAC", key, new TextEncoder().encode(canonical)));
    const headers = {
      "Authorization": "Bearer " + session.token,
      "X-DW-Installation-ID": session.installationId,
      "X-DW-Gateway-Key-ID": "installation-v1",
      "X-DW-Gateway-Timestamp": timestamp,
      "X-DW-Gateway-Nonce": nonce,
      "X-DW-Body-SHA256": digest,
      "X-DW-Gateway-Signature": signature
    };
    if (method === "POST") headers["Content-Type"] = "application/json";
    const response = await fetch(path, {
      method,
      headers,
      body: method === "POST" ? body : undefined,
      cache: "no-store",
      credentials: "omit",
      redirect: "error",
      referrerPolicy: "no-referrer"
    });
    let data = {};
    try { data = await response.json(); } catch (_) {}
    if (!response.ok) {
      const error = new Error(data.error || ("HTTP " + response.status));
      error.status = response.status;
      throw error;
    }
    return data;
  }

  function showLogin(errorText) {
    if (pollHandle !== null) window.clearInterval(pollHandle);
    pollHandle = null;
    session = null;
    cursor = 0;
    rendered.clear();
    optimistic.clear();
    messages.replaceChildren();
    chat.style.display = "none";
    login.style.display = "block";
    connection.textContent = "Belum terhubung";
    $("token").value = "";
    loginError.textContent = errorText || "";
  }

  function appendMessage(message) {
    if (!message || !Number.isSafeInteger(message.id) || rendered.has(message.id)) return;
    const pending = optimistic.get(message.client_message_id);
    if (pending) {
      pending.time.textContent = Number.isFinite(Number(message.created_at))
        ? new Date(Number(message.created_at) * 1000).toLocaleString()
        : "";
      pending.status.textContent = "Terkirim";
      optimistic.delete(message.client_message_id);
      rendered.add(message.id);
      if (message.id > cursor) cursor = message.id;
      return;
    }
    rendered.add(message.id);
    if (messages.querySelector(".empty")) messages.replaceChildren();
    const owner = message.direction === "owner_to_dw";
    const article = document.createElement("article");
    article.className = "message " + (owner ? "owner" : "dw");
    const who = document.createElement("div");
    who.className = "who";
    who.textContent = owner ? "KAMU" : "DW";
    const body = document.createElement("div");
    body.className = "body";
    body.textContent = typeof message.text === "string" ? message.text : "";
    const time = document.createElement("time");
    const created = Number(message.created_at);
    time.textContent = Number.isFinite(created) ? new Date(created * 1000).toLocaleString() : "";
    article.append(who, body, time);
    messages.append(article);
    messages.scrollTop = messages.scrollHeight;
    if (message.id > cursor) cursor = message.id;
  }

  function appendOptimisticMessage(text, clientMessageId) {
    if (messages.querySelector(".empty")) messages.replaceChildren();
    const article = document.createElement("article");
    article.className = "message owner";
    const who = document.createElement("div");
    who.className = "who";
    who.textContent = "KAMU";
    const body = document.createElement("div");
    body.className = "body";
    body.textContent = text;
    const time = document.createElement("time");
    time.textContent = new Date().toLocaleString();
    const status = document.createElement("time");
    status.textContent = "Mengirim…";
    article.append(who, body, time, status);
    messages.append(article);
    messages.scrollTop = messages.scrollHeight;
    optimistic.set(clientMessageId, { article, time, status });
  }

  async function refreshHistory(initial) {
    if (!session || refreshing) return;
    refreshing = true;
    const path = initial
      ? "/v1/terminal/history?before=9007199254740991&limit=50"
      : "/v1/terminal/history?after=" + String(cursor) + "&limit=50";
    try {
      const data = await signedRequest("GET", path);
      const rows = Array.isArray(data.messages) ? data.messages : [];
      rows.forEach(appendMessage);
      if (!rows.length && initial && messages.childElementCount === 0) {
        const empty = document.createElement("div");
        empty.className = "empty";
        empty.textContent = "Belum ada percakapan. Kirim pesan pertama ke DW.";
        messages.replaceChildren(empty);
      }
      chatStatus.textContent = "Terhubung · sinkron otomatis setiap 3 detik";
      connection.textContent = "● Terhubung";
    } catch (error) {
      if (error.status === 401 || error.status === 403) {
        showLogin("Kredensial tidak valid atau akses owner sudah dicabut.");
        return;
      }
      chatStatus.textContent = "Koneksi terganggu: " + error.message;
      connection.textContent = "Gangguan koneksi";
    } finally {
      refreshing = false;
    }
  }

  $("login-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!event.currentTarget.reportValidity()) return;
    const installationId = $("installation").value.trim();
    const token = $("token").value;
    if (!/^[A-Za-z0-9_-]{1,96}$/.test(installationId) || new TextEncoder().encode(token).length < 32) {
      loginError.textContent = "Installation ID atau token tidak valid.";
      return;
    }
    loginButton.disabled = true;
    loginError.textContent = "Memeriksa kredensial…";
    session = { installationId, token };
    try {
      await signedRequest("GET", "/v1/terminal/history?after=0&limit=1");
      $("token").value = "";
      login.style.display = "none";
      chat.style.display = "flex";
      connection.textContent = "● Terhubung";
      await refreshHistory(true);
      if (session) pollHandle = window.setInterval(() => refreshHistory(false), 3000);
    } catch (error) {
      session = null;
      loginError.textContent = error.status === 401 || error.status === 403
        ? "Kredensial tidak cocok atau instalasi tidak aktif."
        : "Tidak dapat menghubungkan: " + error.message;
      connection.textContent = "Belum terhubung";
      $("token").value = "";
    } finally {
      loginButton.disabled = false;
    }
  });

  $("send-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const input = $("message-input");
    const text = input.value.trim();
    if (!text || !session) return;
    const clientMessageId = "web:" + crypto.randomUUID();
    input.value = "";
    appendOptimisticMessage(text, clientMessageId);
    sendButton.disabled = true;
    chatStatus.textContent = "Mengirim pesan ke mailbox DW…";
    try {
      const data = await signedRequest("POST", "/v1/terminal/messages", {
        message_id: clientMessageId,
        text
      });
      if (data.message) appendMessage(data.message);
      chatStatus.textContent = "Pesan terkirim ke mailbox. Menunggu DW Runner membalas…";
      await refreshHistory(false);
    } catch (error) {
      const pending = optimistic.get(clientMessageId);
      if (pending) {
        pending.status.textContent = "Gagal dikirim";
        optimistic.delete(clientMessageId);
      }
      if (error.status === 401 || error.status === 403) {
        showLogin("Sesi owner tidak berlaku. Silakan masuk kembali.");
      } else {
        input.value = text;
        chatStatus.textContent = "Pesan belum terkirim: " + error.message + " · teks dikembalikan ke kolom pesan.";
      }
    } finally {
      sendButton.disabled = false;
    }
  });

  $("logout").addEventListener("click", () => showLogin(""));
})();
</script>
</body>
</html>";

export function createChatPageResponse(): Response {
  const random = crypto.getRandomValues(new Uint8Array(18));
  const nonce = btoa(String.fromCharCode(...random));
  const page = PAGE.replaceAll("__CSP_NONCE__", nonce);
  const policy = [
    "default-src 'none'",
    "base-uri 'none'",
    "form-action 'self'",
    "frame-ancestors 'none'",
    "object-src 'none'",
    "script-src 'nonce-" + nonce + "'",
    "style-src 'nonce-" + nonce + "'",
    "connect-src 'self'",
    "img-src 'none'",
    "font-src 'none'",
    "upgrade-insecure-requests",
  ].join("; ");
  return new Response(page, {
    status: 200,
    headers: {
      "content-type": "text/html; charset=utf-8",
      "cache-control": "no-store",
      "content-security-policy": policy,
      "x-content-type-options": "nosniff",
      "referrer-policy": "no-referrer",
      "x-frame-options": "DENY",
      "permissions-policy": "camera=(), microphone=(), geolocation=()",
    },
  });
}
