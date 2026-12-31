import { ORB_SCRIPT } from "./chat-orb";

// Halaman web DW Terminal (tema neon merah & hitam, orb neuron).
// Semua CSS/JS inline dengan nonce CSP; jangan memakai backtick di dalam PAGE.
const PAGE = String.raw`<!doctype html>
<html lang="id">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover,interactive-widget=resizes-content">
  <meta name="referrer" content="no-referrer">
  <meta name="theme-color" content="#050001">
  <title>DW Terminal</title>
  <style nonce="__CSP_NONCE__">
    :root{color-scheme:dark;--red:#ff1744;--red-soft:#ff6b84;--bg:#050001;--panel:rgba(18,2,7,.72);--line:rgba(255,23,68,.3);--text:#fff;--muted:#b08a90;--mono:"JetBrains Mono","Cascadia Mono","SF Mono",Menlo,Consolas,"Roboto Mono",monospace}
    *{box-sizing:border-box;margin:0;padding:0}
    html,body{width:100%;height:100%;overflow:hidden}
    body{height:100vh;height:100dvh;display:flex;flex-direction:column;color:var(--text);background:radial-gradient(ellipse at 45% 45%,#220309 0%,var(--bg) 60%,#000 100%);font:14px/1.5 var(--mono);-webkit-font-smoothing:antialiased}
    .grid-bg{position:fixed;inset:0;pointer-events:none;background-image:linear-gradient(rgba(255,23,68,.08) 1px,transparent 1px),linear-gradient(90deg,rgba(255,23,68,.08) 1px,transparent 1px);background-size:48px 48px;-webkit-mask-image:radial-gradient(ellipse at center,#000 20%,transparent 75%);mask-image:radial-gradient(ellipse at center,#000 20%,transparent 75%)}
    button,input,textarea{font:inherit;color:inherit}
    button{cursor:pointer;background:none;border:0}
    button:disabled{opacity:.45;cursor:wait}
    button:focus-visible,summary:focus-visible{outline:2px solid var(--red);outline-offset:2px}

    .topbar{position:relative;display:flex;justify-content:space-between;align-items:center;gap:16px;padding:16px 24px;padding-top:max(16px,env(safe-area-inset-top))}
    .brand-name{font-size:22px;font-weight:700;letter-spacing:.42em;color:var(--red);text-shadow:0 0 14px rgba(255,23,68,.85)}
    .brand-sub{font-size:11px;letter-spacing:.3em;color:var(--muted)}
    .top-right{display:flex;align-items:center;gap:16px}
    #connection{width:10px;height:10px;flex:none;border-radius:50%;background:#ff304f;box-shadow:0 0 10px #ff304f;font-size:0;white-space:nowrap}#connection[data-connected="true"]{background:#20d879;box-shadow:0 0 10px #20d879}
    .clock{display:flex;flex-direction:column;align-items:flex-end}
    .clock span{font-size:20px;letter-spacing:.08em}
    .clock small{font-size:11px;color:var(--muted);text-transform:uppercase}

    main{position:relative;flex:1;min-height:0;display:grid;grid-template-columns:250px minmax(0,1fr) 420px;grid-template-rows:minmax(0,1fr);gap:16px;padding:0 24px max(24px,env(safe-area-inset-bottom))}
    .panel{position:relative;display:flex;flex-direction:column;min-height:0;min-width:0;border:1px solid var(--line);border-radius:12px;background:var(--panel);box-shadow:0 0 24px rgba(255,23,68,.12),inset 0 0 32px rgba(255,23,68,.05)}
    .panel::before,.panel::after{content:"";position:absolute;width:16px;height:16px;border:0 solid var(--red);pointer-events:none}
    .panel::before{top:-1px;left:-1px;border-width:2px 0 0 2px;border-top-left-radius:12px}
    .panel::after{bottom:-1px;right:-1px;border-width:0 2px 2px 0;border-bottom-right-radius:12px}
    .panel-head{display:flex;justify-content:space-between;align-items:center;gap:8px;padding:0 8px 0 16px;min-height:48px;flex:none;border-bottom:1px solid var(--line)}
    h2{font-size:12px;letter-spacing:.3em;color:var(--red)}

    .system{align-self:start;max-height:100%;overflow-y:auto}
    .info{display:grid;grid-template-columns:auto 1fr;gap:12px;padding:16px;font-size:12px}
    .info dt{color:var(--muted);letter-spacing:.14em;font-size:11px}
    .info dd{text-align:right;overflow-wrap:anywhere}

    .core-col{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:16px;min-height:0;min-width:0}
    .core{position:relative;width:min(100%,calc(100vh - 190px),620px);aspect-ratio:1;flex:none}
    .core canvas,.rings{position:absolute;inset:0;width:100%;height:100%}
    .rings{fill:none;stroke:var(--red);opacity:.38;filter:drop-shadow(0 0 5px var(--red));transition:opacity .4s}
    .ring{transform-origin:200px 200px}
    .r1{animation:rot 140s linear infinite}
    .r2{animation:rot 46s linear infinite reverse}
    .r3{animation:rot 24s linear infinite}
    .spin{opacity:0;animation:rot 1.4s linear infinite}
    body[data-state="thinking"] .spin{opacity:1}
    body[data-state="thinking"] .r2{animation-duration:8s}
    body:not([data-state="idle"]) .rings{opacity:.75}
    body[data-state="error"] .rings{stroke:#ff961e}
    .status{display:flex;align-items:center;gap:10px;font-size:13px;font-weight:700;letter-spacing:.32em;color:var(--red)}
    .dot{width:8px;height:8px;border-radius:50%;background:var(--red);box-shadow:0 0 10px var(--red)}
    body:not([data-state="idle"]) .dot{animation:blink 1s ease-in-out infinite}
    body[data-state="error"] .status{color:#ff961e}

    #login{display:flex;flex-direction:column;flex:1;min-height:0}
    .login-body{flex:1;min-height:0;overflow-y:auto;padding:16px;display:flex;flex-direction:column;justify-content:center}
    .login-body>*{flex:none}
    #login-form{width:min(100%,340px);margin:auto;padding-top:0}
    .hint{color:var(--muted);font-size:12px}
    label{display:block;font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:var(--muted);margin:0 0 6px}
    .field{display:flex;align-items:center;gap:8px;padding:0 12px;margin-bottom:14px;border:1px solid var(--line);border-radius:10px;background:rgba(0,0,0,.55)}
    .field:focus-within{border-color:var(--red);box-shadow:0 0 12px rgba(255,23,68,.4)}
    .field span{color:var(--red);font-size:18px}
    .field input{flex:1;min-width:0;height:46px;border:0;outline:0;background:transparent;color:var(--text);font-size:16px}
    textarea{width:100%;border:1px solid var(--line);border-radius:10px;background:rgba(0,0,0,.55);color:var(--text);padding:12px;font-size:16px;outline:0}
    textarea:focus{border-color:var(--red);box-shadow:0 0 12px rgba(255,23,68,.4)}
    textarea::placeholder{color:var(--muted);font-size:14px}
    .primary{background:var(--red);border-radius:10px;color:#0a0002;font-weight:700;box-shadow:0 0 14px rgba(255,23,68,.55)}
    .wide{width:100%;min-height:48px;margin-top:4px}
    .hint{width:min(100%,340px);margin:0 auto 8px;padding-top:16px}
    #login-error{color:#ffb35c;min-height:20px;font-size:12px;margin-top:8px}

    #chat{display:none;flex:1;min-height:0;flex-direction:column}
    .text-btn{min-height:44px;min-width:44px;padding:0 10px;font-size:12px;color:var(--muted)}
    .text-btn:hover{color:var(--red-soft)}
    #messages{flex:1 1 0;min-height:0;overflow-x:hidden;overflow-y:auto;overscroll-behavior:contain;padding:16px;display:flex;flex-direction:column;gap:14px;scrollbar-width:thin;scrollbar-color:var(--line) transparent}
    .message{flex:none}
    .message.owner{padding-left:10px;border-left:2px solid var(--red)}
    .who{font-size:11px;font-weight:700;letter-spacing:.18em;color:var(--red)}
    .message.owner .who{color:var(--red-soft)}
    .body{white-space:pre-wrap;overflow-wrap:anywhere;line-height:1.6}
    .message-copy-row{display:flex;align-items:center;gap:6px;margin-top:5px}
    .message-copy{display:inline-flex;align-items:center;justify-content:center;width:26px;height:26px;padding:0;border:1px solid var(--line);border-radius:7px;background:rgba(0,0,0,.28);color:var(--muted);cursor:pointer}
    .message-copy:hover,.message-copy:focus-visible{border-color:var(--red);color:var(--red-soft);outline:none}
    .message-copy svg{width:13px;height:13px;fill:none;stroke:currentColor;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}
    .message-copy-status{font-size:10px;color:var(--muted)}
    time{display:block;color:var(--muted);font-size:10px;margin-top:4px}
    .empty{margin:auto;text-align:center;color:var(--muted);font-size:13px;padding:24px}
    #chat-status{display:none}
    #trace-panel{flex:none;color:var(--muted);font-size:11px}
    .trace-panel-head{display:flex;align-items:center;justify-content:space-between;gap:8px;padding:2px 1px 6px;color:var(--muted);font-size:10px;font-weight:700;letter-spacing:.08em;text-transform:uppercase}
    .trace-copy{display:inline-flex;align-items:center;justify-content:center;width:28px;height:28px;flex:none;padding:0;border:1px solid var(--line);border-radius:7px;background:rgba(0,0,0,.35);color:var(--muted);cursor:pointer;transition:border-color .15s,color .15s,background .15s}
    .trace-copy:hover,.trace-copy:focus-visible{border-color:var(--red);color:var(--red-soft);outline:none}
    .trace-copy svg{width:14px;height:14px;fill:none;stroke:currentColor;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}
    .trace-copy-status{font-size:10px;font-weight:500;letter-spacing:0;text-transform:none}
    #trace-log{max-height:130px;overflow:auto;white-space:pre-wrap;overflow-wrap:anywhere;background:rgba(0,0,0,.55);border:1px solid var(--line);border-radius:10px;padding:9px;font:11px/1.45 var(--mono)}
    .composer{display:flex;gap:8px;align-items:flex-end;padding:10px;border-top:1px solid var(--line);flex:none}
    .composer-field{position:relative;display:flex;align-items:center;flex:1 1 auto;min-width:0;min-height:48px;border:1px solid var(--line);border-radius:10px;background:rgba(0,0,0,.55);transition:border-color .15s,box-shadow .15s}
    .composer-field:focus-within{border-color:var(--red);box-shadow:0 0 12px rgba(255,23,68,.3)}
    .composer textarea{flex:1 1 auto;min-width:0;height:46px;min-height:46px;max-height:150px;resize:vertical;padding:12px 88px 12px 14px;border:0;background:transparent;box-shadow:none}
    .composer textarea:focus{border:0;box-shadow:none}
    .composer textarea::placeholder{font-size:14px}
    .mic-control{position:absolute;right:48px;top:50%;transform:translateY(-50%);display:grid;place-items:center;width:32px;height:32px;padding:0;border:0;border-radius:50%;background:transparent;color:var(--muted)}
    .mic-control:hover{color:var(--red-soft)}
    .mic-control svg{width:19px;height:19px;fill:none;stroke:currentColor;stroke-width:2;stroke-linecap:round;stroke-linejoin:round}
    .mic-control[aria-pressed="true"]{color:#20d879}
    .mic-control[aria-pressed="false"]{color:var(--muted)}
    .send{position:absolute;right:8px;top:50%;transform:translateY(-50%);flex:none;width:36px;height:36px;min-width:36px;min-height:36px;padding:0;display:grid;place-items:center;border:0;border-radius:0;background:transparent;color:var(--red-soft);box-shadow:none} .send:hover{color:#fff;filter:drop-shadow(0 0 7px var(--red))}
    .send svg{width:20px!important;height:20px!important;fill:none;stroke:currentColor;stroke-width:2;stroke-linecap:round;stroke-linejoin:round}
    .head-actions{display:flex;align-items:center;gap:2px}.icon-control{display:grid;place-items:center;width:40px;height:40px;flex:none;border:1px solid transparent;border-radius:9px;color:var(--muted)}.icon-control:hover{border-color:var(--line);color:var(--text)}.icon-control svg,.menu-icon{width:20px;height:20px;fill:none;stroke:currentColor;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}.icon-control[aria-pressed="true"]{color:#20d879;border-color:rgba(32,216,121,.4);background:rgba(32,216,121,.1)}.icon-control[aria-pressed="false"]{color:#ff304f}.sidebar{display:none;position:absolute;z-index:8;inset:48px auto 0 0;width:min(290px,88%);overflow:auto;background:#100106;border-right:1px solid var(--line);box-shadow:12px 0 28px rgba(0,0,0,.65);padding:10px}.sidebar.open{display:block}.sidebar-group{padding:8px 0;border-bottom:1px solid var(--line)}.sidebar-heading{display:flex;align-items:center;gap:10px;padding:8px 10px;color:var(--red-soft);font-size:11px;letter-spacing:.12em}.sidebar-link{display:flex;align-items:center;gap:10px;width:100%;min-height:40px;padding:8px 12px;border-radius:8px;color:var(--text);text-align:left;font-size:12px}.sidebar-link:hover,.sidebar-link[aria-current="true"]{background:rgba(255,23,68,.12);color:var(--red-soft)}.sidebar-link svg{width:17px;height:17px;flex:none;fill:none;stroke:currentColor;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}.sidebar-sub{padding-left:12px}.sidebar-sub .session-row{font-size:11px}.login-log{max-height:120px;overflow:auto;padding:8px;color:var(--muted);font-size:10px;white-space:pre-wrap}.about-copy{padding:8px 12px;color:var(--muted);font-size:11px;line-height:1.6}
        .session-row{display:flex;gap:8px;width:100%;align-items:center;text-align:left;padding:10px;border-radius:8px;color:var(--text);border:1px solid transparent}
    .session-row[aria-current="true"]{border-color:var(--red);background:rgba(255,23,68,.12)}
    .session-row small{display:block;color:var(--muted);font-size:10px}
    .session-row span{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
    #session-new{color:var(--red-soft);font-weight:700}
    .text-btn[aria-pressed="true"]{color:var(--red-soft);text-shadow:0 0 10px var(--red)}
    #voice-status{flex:none;padding:0 16px 6px;color:#ffb35c;font-size:11px}
    #voice-status:empty{display:none}

    @keyframes rot{to{transform:rotate(360deg)}}
    @keyframes blink{50%{opacity:.3}}
    @media(max-width:1199px){main{grid-template-columns:minmax(0,1fr) 390px}.system{display:none}}
    @media(max-width:759px){
      .topbar{padding:10px 16px;padding-top:max(10px,env(safe-area-inset-top))}
      .brand-name{font-size:17px;letter-spacing:.3em}
      .brand-sub{font-size:9px}
      .clock{display:none}
      main{grid-template-columns:minmax(0,1fr);grid-template-rows:auto minmax(0,1fr);gap:8px;padding:0 10px max(10px,env(safe-area-inset-bottom))}
      .core-col{gap:4px}
      .core{width:min(70vw,30vh)}
      .status{font-size:11px}
      #messages{padding:12px}
      body.auth .core{width:min(52vw,22vh)}
    }
    /* Layar pendek (keyboard HP terbuka): percakapan diutamakan. */
    @media(max-width:759px) and (max-height:620px){.core{width:min(46vw,20vh)}}
    @media(max-width:759px) and (max-height:460px){.core-col{display:none}main{grid-template-rows:minmax(0,1fr)}}
    @media(min-width:760px) and (max-height:520px){.topbar{padding:8px 24px}.core{width:min(100%,calc(100vh - 130px))}}
    @media(prefers-reduced-motion:reduce){*,*::before,*::after{animation:none!important;transition:none!important}}
  </style>
</head>
<body data-state="idle" class="auth">
<div class="grid-bg" aria-hidden="true"></div>
<header class="topbar">
  <div>
    <div class="brand-name" aria-label="DW Terminal">DW</div>
    <div class="brand-sub">DIRECT OWNER CHANNEL</div>
  </div>
  <div class="top-right">
    <span id="connection" data-connected="false" role="img" aria-label="Tidak terhubung" title="Tidak terhubung"></span>
    <div class="clock"><span id="clock">00:00</span><small id="date"></small></div>
  </div>
</header>
<main>
  <aside class="panel system" aria-label="Status sistem">
    <div class="panel-head"><h2>SISTEM</h2></div>
    <dl class="info">
      <dt>MODEL</dt><dd id="info-model">-</dd>
      <dt>PROVIDER</dt><dd id="info-provider">-</dd>
      <dt>DURASI</dt><dd id="info-duration">-</dd>
      <dt>KEJADIAN</dt><dd id="info-event">-</dd>
      <dt>SINKRON</dt><dd id="info-sync">-</dd>
    </dl>
  </aside>

  <section class="core-col" aria-label="Orb neuron">
    <div class="core">
      <svg class="rings" viewBox="0 0 400 400" aria-hidden="true">
        <g class="ring r1"><circle cx="200" cy="200" r="192" stroke-width="6" stroke-dasharray="1 11"></circle></g>
        <g class="ring r2"><circle cx="200" cy="200" r="180" stroke-width="1.5" stroke-dasharray="220 80 40 80 300 120"></circle></g>
        <g class="ring r3"><circle cx="200" cy="200" r="168" stroke-width="3" stroke-dasharray="60 468"></circle></g>
        <g class="ring spin"><circle cx="200" cy="200" r="156" stroke-width="2" stroke-dasharray="120 860"></circle></g>
      </svg>
      <canvas id="orb" aria-hidden="true"></canvas>
    </div>
    <div class="status" role="status"><span class="dot"></span><span id="status-text">SIAGA</span></div>
  </section>

  <section class="panel terminal">
    <section id="login" aria-label="Login owner">
      <div class="panel-head"><h2>AKSES OWNER</h2></div>
      <div class="login-body">
        <form id="login-form" autocomplete="off">
          <label for="installation">Installation ID</label>
          <div class="field"><span aria-hidden="true">›</span><input id="installation" name="installation" value="dw-owner" required maxlength="96" spellcheck="false" autocapitalize="none"></div>
          <label for="token">Owner token</label>
          <div class="field"><span aria-hidden="true">›</span><input id="token" name="token" type="password" required minlength="32" autocomplete="off" spellcheck="false"></div>
          <button class="primary wide" id="login-button" type="submit">Hubungkan</button>
          <div id="login-error" role="alert"></div>
        </form>
        <div class="hint">Jangan masukkan token pada perangkat bersama.</div>
      </div>
    </section>
    <section id="chat" aria-label="Percakapan DW">
      <div class="panel-head"><h2>TERMINAL</h2><div class="head-actions"><button class="icon-control" id="sidebar-toggle" type="button" aria-label="Buka menu" title="Menu" aria-expanded="false" aria-controls="terminal-sidebar"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 6h16M4 12h16M4 18h16"/></svg></button><button class="icon-control" id="speak-toggle" type="button" aria-label="Suara tidak aktif" title="Suara tidak aktif" aria-pressed="false"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M11 5 6 9H3v6h3l5 4zM15.5 8.5a5 5 0 0 1 0 7M18.5 5.5a9 9 0 0 1 0 13"/></svg></button></div></div>
      <nav id="terminal-sidebar" class="sidebar" aria-label="Menu Terminal DW">
        <div class="sidebar-group"><div class="sidebar-heading"><svg class="menu-icon" viewBox="0 0 24 24"><path d="M4 5h16v14H4zM8 9h8M8 13h8"/></svg>Sesi chat</div><div id="session-list" class="sidebar-sub"></div><button class="sidebar-link" id="session-new" type="button"><svg viewBox="0 0 24 24"><path d="M12 5v14M5 12h14"/></svg>Mulai percakapan baru</button></div>
        <div class="sidebar-group"><div class="sidebar-heading"><svg class="menu-icon" viewBox="0 0 24 24"><path d="M4 4h16v16H4zM8 8h8M8 12h8M8 16h5"/></svg>Log</div><button class="sidebar-link" id="execution-log-toggle" type="button" aria-expanded="false"><svg viewBox="0 0 24 24"><path d="M4 5h16M4 12h16M4 19h16M8 3v4M16 10v4M11 17v4"/></svg>Log eksekusi</button><div id="trace-panel" hidden><div class="trace-panel-head"><span>Log eksekusi</span><div style="display:flex;align-items:center;gap:7px"><span id="trace-copy-status" class="trace-copy-status" role="status" aria-live="polite"></span><button class="trace-copy" id="trace-copy" type="button" aria-label="Salin seluruh log eksekusi" title="Salin log eksekusi"><svg viewBox="0 0 24 24" aria-hidden="true"><rect x="8" y="8" width="12" height="12" rx="2"></rect><path d="M16 8V5a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h3"></path></svg></button></div></div><pre id="trace-log">Belum ada jejak.</pre></div><div class="sidebar-heading">Status login</div><div id="login-log" class="login-log">Belum ada aktivitas login.</div></div>
        <div class="sidebar-group"><div class="sidebar-heading"><svg class="menu-icon" viewBox="0 0 24 24"><path d="M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8ZM4 13v-2l2-.7.7-1.7-1-1.8 1.4-1.4 1.8 1L11 5l.7-2h2l.7 2 1.7.7 1.8-1 1.4 1.4-1 1.8.7 1.7 2 .7v2l-2 .7-.7 1.7 1 1.8-1.4 1.4-1.8-1-1.7.7-.7 2h-2l-.7-2-1.7-.7-1.8 1-1.4-1.4 1-1.8-.7-1.7z"/></svg>Pengaturan</div><button class="sidebar-link" id="account-settings" type="button"><svg viewBox="0 0 24 24"><circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/></svg>Pengaturan akun</button></div>
        <div class="sidebar-group"><div class="sidebar-heading"><svg class="menu-icon" viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 7h.01"/></svg>Tentang DW</div><div class="about-copy">DW Terminal · Kanal komunikasi Owner dengan DW Core.</div></div>
        <button class="sidebar-link" id="logout" type="button"><svg viewBox="0 0 24 24"><path d="M10 17l5-5-5-5M15 12H3M21 4v16"/></svg>Logout</button>
      </nav>
      <div id="messages" role="log" aria-live="polite"><div class="empty">Belum ada pesan.</div></div>
      <div id="chat-status" role="status" aria-live="polite"></div>
      <div id="voice-status" role="status"></div>
      <form class="composer" id="send-form">
        <div class="composer-field">
          <textarea id="message-input" maxlength="4000" rows="1" placeholder="Tulis pesan…" aria-label="Pesan untuk DW" required></textarea>
          <button class="mic-control" id="mic" type="button" aria-label="Bicara" aria-pressed="false" title="Input suara">
            <svg viewBox="0 0 24 24" aria-hidden="true"><rect x="9" y="3" width="6" height="11" rx="3"></rect><path d="M5 11a7 7 0 0 0 14 0M12 18v3"></path></svg>
          </button>
          <button class="send" id="send-button" type="submit" aria-label="Kirim pesan" title="Kirim pesan"><svg viewBox="0 0 24 24" aria-hidden="true" style="width:16px;height:16px;fill:none;stroke:currentColor;stroke-width:2;stroke-linecap:round;stroke-linejoin:round"><path d="M22 2 11 13M22 2l-7 20-4-9-9-4z"/></svg></button>
        </div>
      </form>
    </section>
  </section>
</main>
<script nonce="__CSP_NONCE__">__ORB_SCRIPT__</script>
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
  const messageInput = $("message-input");
  let session = null;
  let activeChatSessionId = null;
  let activeChatSessionIsNew = false;
  let savedSessions = [];
  let pollHandle = null;
  let cursor = 0;
  let traceCursor = 0;
  let refreshingTraces = false;
  let traceRows = [];
  const activeMessageIds = new Set();
  const rendered = new Set();
  const optimistic = new Map();
  let refreshing = false;

  // ---------- Orb neuron: statusnya mengikuti percakapan asli ----------
  const orb = window.createNeuronOrb($("orb"));
  const LABELS = { idle: "SIAGA", listening: "MENYIMAK", thinking: "BERPIKIR", speaking: "MENJAWAB", error: "GALAT" };
  const REPLY_WAIT_MS = 180000;
  let waitingSince = 0;
  let speakingUntil = 0;
  let speakingTimer = null;
  let broken = false;

  function renderState() {
    const now = Date.now();
    let state = "idle";
    if (recognition) state = "listening";
    else if (broken) state = "error";
    else if (now < speakingUntil) state = "speaking";
    else if (waitingSince && now - waitingSince < REPLY_WAIT_MS) state = "thinking";
    else if (session && document.activeElement === messageInput && messageInput.value.trim()) state = "listening";
    if (document.body.dataset.state === state) return;
    document.body.dataset.state = state;
    orb.setState(state);
    $("status-text").textContent = LABELS[state];
  }

  function speak(text) {
    const duration = Math.min(6000, 1500 + text.length * 15);
    speakingUntil = Math.max(speakingUntil, Date.now() + duration);
    window.clearTimeout(speakingTimer);
    speakingTimer = window.setTimeout(renderState, duration + 50);
  }

  // ---------- Suara: dikte (mikrofon) dan bacakan balasan ----------
  const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  const synth = window.speechSynthesis;
  const micButton = $("mic");
  const speakToggle = $("speak-toggle");
  const sidebar = $("terminal-sidebar");
  const loginLog = $("login-log");
  function addLoginLog(label) {
    const stamp = new Date().toLocaleString("id-ID");
    const prior = loginLog.textContent === "Belum ada aktivitas login." ? "" : loginLog.textContent + "\n";
    loginLog.textContent = (prior + stamp + " · " + label).split("\n").slice(-12).join("\n");
  }
  function setConnection(connected) {
    connection.dataset.connected = String(connected);
    connection.setAttribute("aria-label", connected ? "Terhubung" : "Tidak terhubung");
    connection.title = connected ? "Terhubung" : "Tidak terhubung";
  }
  function closeSidebar() {
    sidebar.classList.remove("open");
    $("sidebar-toggle").setAttribute("aria-expanded", "false");
  }
  const voiceStatus = $("voice-status");
  let recognition = null;
  let micConsent = false;
  let readAloud = false;

  function stopListening() {
    const active = recognition;
    recognition = null;
    micButton.setAttribute("aria-pressed", "false");
    if (active) active.abort();
    renderState();
  }

  function startListening() {
    if (!Recognition) {
      voiceStatus.textContent = "Browser ini belum mendukung input suara. Coba Chrome atau Edge.";
      return;
    }
    if (!micConsent) {
      micConsent = true;
      voiceStatus.textContent = "Perhatian: pengenalan suara dijalankan browser dan audio dapat dikirim ke server pembuat browser. Ketuk mikrofon sekali lagi jika setuju.";
      return;
    }
    stopSpeaking();
    const base = messageInput.value.trim();
    const current = new Recognition();
    current.lang = "id-ID";
    current.interimResults = true;
    current.continuous = false;
    current.onresult = (event) => {
      if (recognition !== current) return;
      const heard = Array.from(event.results, (result) => result[0].transcript).join(" ").trim();
      messageInput.value = (base ? base + " " : "") + heard;
      if (messageInput.value.length > 4000) messageInput.value = messageInput.value.slice(0, 4000);
    };
    current.onerror = (event) => {
      if (recognition !== current) return;
      voiceStatus.textContent = event.error === "not-allowed" || event.error === "service-not-allowed"
        ? "Izin mikrofon ditolak. Izinkan mikrofon di pengaturan browser."
        : "Input suara gagal: " + String(event.error || "tidak diketahui");
    };
    current.onend = () => {
      if (recognition !== current) return;
      recognition = null;
      micButton.setAttribute("aria-pressed", "false");
      if (voiceStatus.textContent === "Mendengarkan…") {
        voiceStatus.textContent = messageInput.value.trim() ? "Periksa teksnya, lalu tekan Kirim." : "";
      }
      renderState();
    };
    try {
      current.start();
    } catch (_) {
      voiceStatus.textContent = "Mikrofon tidak bisa dimulai.";
      return;
    }
    recognition = current;
    broken = false;
    micButton.setAttribute("aria-pressed", "true");
    voiceStatus.textContent = "Mendengarkan…";
    renderState();
  }

  // Hanya suara yang tersimpan di perangkat, agar teks balasan tidak dikirim ke layanan luar.
  function localVoice() {
    const voices = synth ? synth.getVoices().filter((voice) => voice.localService) : [];
    return voices.find((voice) => /^(id|in)([-_]|$)/i.test(voice.lang)) || null;
  }

  function stopSpeaking() {
    if (synth) synth.cancel();
    speakingUntil = 0;
    renderState();
  }

  function setReadAloud(on) {
    readAloud = on;
    speakToggle.setAttribute("aria-pressed", String(on));
    speakToggle.setAttribute("aria-label", on ? "Suara aktif" : "Suara tidak aktif");
    speakToggle.title = on ? "Suara aktif" : "Suara tidak aktif";
    if (!on) stopSpeaking();
  }

  function readReply(text) {
    const voice = localVoice();
    if (!voice) return;
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.voice = voice;
    utterance.lang = voice.lang;
    const done = () => {
      if (synth.speaking || synth.pending) return;
      speakingUntil = 0;
      renderState();
    };
    utterance.onend = done;
    utterance.onerror = done;
    speakingUntil = Date.now() + Math.min(120000, 2000 + text.length * 100);
    synth.speak(utterance);
  }

  function resetSystem() {
    waitingSince = 0;
    speakingUntil = 0;
    broken = false;
    ["info-model", "info-provider", "info-duration", "info-event", "info-sync"].forEach((id) => {
      $(id).textContent = "-";
    });
    renderState();
  }

  function tick() {
    const now = new Date();
    $("clock").textContent = now.toLocaleTimeString("id-ID", { hour: "2-digit", minute: "2-digit" }).replace(".", ":");
    $("date").textContent = now.toLocaleDateString("id-ID", { weekday: "short", day: "numeric", month: "short" });
    renderState();
  }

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
    const canonical = [method, path, timestamp, nonce, digest, session.installationId, "installation-v1"].join("\n");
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
    activeChatSessionId = null;
    activeChatSessionIsNew = false;
    savedSessions = [];
    closeSidebar();
    cursor = 0;
    traceCursor = 0;
    refreshingTraces = false;
    traceRows = [];
    activeMessageIds.clear();
    $("trace-log").textContent = "Belum ada jejak.";
    rendered.clear();
    activeMessageIds.clear();
    optimistic.clear();
    messages.replaceChildren();
    renderTraceLog();
    chat.style.display = "none";
    login.style.display = "flex";
    document.body.classList.add("auth");
    stopListening();
    setReadAloud(false);
    micConsent = false;
    voiceStatus.textContent = "";
    setConnection(false);
    $("token").value = "";
    messageInput.value = "";
    loginError.textContent = errorText || "";
    resetSystem();
  }

  async function copyTextToClipboard(text) {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(text);
      return;
    }
    const temporary = document.createElement("textarea");
    temporary.value = text;
    temporary.setAttribute("readonly", "");
    temporary.style.position = "fixed";
    temporary.style.opacity = "0";
    document.body.append(temporary);
    temporary.select();
    const copied = document.execCommand("copy");
    temporary.remove();
    if (!copied) throw new Error("Clipboard tidak tersedia");
  }

  function messageArticle(owner, text) {
    const article = document.createElement("article");
    article.className = "message " + (owner ? "owner" : "dw");
    const who = document.createElement("div");
    who.className = "who";
    who.textContent = owner ? "KAMU" : "DW";
    const body = document.createElement("div");
    body.className = "body";
    body.textContent = text;
    const time = document.createElement("time");
    article.append(who, body);
    if (!owner) {
      const copyRow = document.createElement("div");
      copyRow.className = "message-copy-row";
      const copyButton = document.createElement("button");
      copyButton.type = "button";
      copyButton.className = "message-copy";
      copyButton.setAttribute("aria-label", "Salin jawaban DW");
      copyButton.title = "Salin jawaban";
      const copyIcon = document.createElementNS("http://www.w3.org/2000/svg", "svg");
      copyIcon.setAttribute("viewBox", "0 0 24 24");
      copyIcon.setAttribute("aria-hidden", "true");
      const copyRect = document.createElementNS("http://www.w3.org/2000/svg", "rect");
      copyRect.setAttribute("x", "8");
      copyRect.setAttribute("y", "8");
      copyRect.setAttribute("width", "12");
      copyRect.setAttribute("height", "12");
      copyRect.setAttribute("rx", "2");
      const copyPath = document.createElementNS("http://www.w3.org/2000/svg", "path");
      copyPath.setAttribute("d", "M16 8V5a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h3");
      copyIcon.append(copyRect, copyPath);
      copyButton.append(copyIcon);
      const copyStatus = document.createElement("span");
      copyStatus.className = "message-copy-status";
      copyStatus.setAttribute("role", "status");
      copyStatus.setAttribute("aria-live", "polite");
      copyButton.addEventListener("click", async () => {
        try {
          await copyTextToClipboard(text);
          copyStatus.textContent = "Tersalin";
        } catch (_) {
          copyStatus.textContent = "Gagal menyalin";
        }
      });
      copyRow.append(copyButton, copyStatus);
      article.append(copyRow);
    }
    article.append(time);
    return { article, time };
  }

  function appendMessage(message, live) {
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
      activeMessageIds.add(message.id);
      renderTraceLog();
      return;
    }
    rendered.add(message.id);
    activeMessageIds.add(message.id);
    if (messages.querySelector(".empty")) messages.replaceChildren();
    const owner = message.direction === "owner_to_dw";
    const text = typeof message.text === "string" ? message.text : "";
    const item = messageArticle(owner, text);
    const created = Number(message.created_at);
    item.time.textContent = Number.isFinite(created) ? new Date(created * 1000).toLocaleString() : "";
    messages.append(item.article);
    messages.scrollTop = messages.scrollHeight;
    if (message.id > cursor) cursor = message.id;
    renderTraceLog();
    if (!owner) {
      waitingSince = 0;
      if (live) {
        speak(text);
        if (readAloud) readReply(text);
      }
    } else if (message.status === "pending" || message.status === "claimed") {
      waitingSince = Number.isFinite(created) ? created * 1000 : Date.now();
    }
  }

  function appendOptimisticMessage(text, clientMessageId) {
    if (messages.querySelector(".empty")) messages.replaceChildren();
    const item = messageArticle(true, text);
    item.time.textContent = new Date().toLocaleString();
    const status = document.createElement("time");
    status.textContent = "Mengirim…";
    item.article.append(status);
    messages.append(item.article);
    messages.scrollTop = messages.scrollHeight;
    optimistic.set(clientMessageId, { article: item.article, time: item.time, status });
  }

  async function loadSavedSessions() {
    if (!session) return;
    try {
      const data = await signedRequest("GET", "/v1/terminal/sessions");
      savedSessions = Array.isArray(data.sessions) ? data.sessions : [];
      const list = $("session-list");
      list.replaceChildren();
      if (!savedSessions.length) {
        const empty = document.createElement("div");
        empty.className = "empty";
        empty.textContent = "Belum ada sesi tersimpan.";
        list.append(empty);
        return;
      }
      for (const item of savedSessions) {
        const button = document.createElement("button");
        button.type = "button";
        button.className = "session-row";
        button.setAttribute("aria-current", String(item.session_id === activeChatSessionId));
        const label = document.createElement("span");
        label.textContent = String(item.title || "Percakapan");
        const meta = document.createElement("small");
        meta.textContent = Number.isFinite(Number(item.updated_at))
          ? new Date(Number(item.updated_at) * 1000).toLocaleString("id-ID")
          : "";
        label.append(meta);
        button.append(label);
        button.addEventListener("click", async () => {
          if (!item.session_id || item.session_id === activeChatSessionId) {
            closeSidebar();
            return;
          }
          activeChatSessionId = item.session_id;
          activeChatSessionIsNew = false;
          cursor = 0;
          rendered.clear();
          activeMessageIds.clear();
          optimistic.clear();
          messages.replaceChildren();
          renderTraceLog();
          waitingSince = 0;
          broken = false;
          closeSidebar();
          await refreshHistory(true);
          await loadSavedSessions();
        });
        list.append(button);
      }
    } catch (_) {
      // Session list is auxiliary; the active conversation remains usable.
    }
  }

  async function createNewChatSession() {
    if (!session) return;
    activeChatSessionId = crypto.randomUUID();
    activeChatSessionIsNew = true;
    cursor = 0;
    rendered.clear();
    activeMessageIds.clear();
    optimistic.clear();
    messages.replaceChildren();
    renderTraceLog();
    waitingSince = 0;
    broken = false;
    const empty = document.createElement("div");
    empty.className = "empty";
    empty.textContent = "Belum ada pesan.";
    messages.append(empty);
    chatStatus.textContent = "Percakapan baru siap. Sesi disimpan setelah pesan pertama.";
    await loadSavedSessions();
  }

  function renderTraceLog() {
    const rows = traceRows
      .slice()
      .sort((a, b) => Number(b.created_at || 0) - Number(a.created_at || 0) || Number(b.id || 0) - Number(a.id || 0))
      .slice(0, 80);
    $("trace-log").textContent = rows.length ? rows.map((row) => {
      const stamp = Number.isFinite(Number(row.created_at))
        ? new Date(Number(row.created_at) * 1000).toLocaleString("id-ID") : "";
      return stamp + " · " + String(row.event || "event")
        + " · msg=" + String(row.message_id ?? "-")
        + " · run=" + String(row.run_id || "-")
        + " · " + String(row.status || "-")
        + " · " + String(row.provider || "-") + "/" + String(row.model || "-")
        + " · " + String(row.duration_ms ?? "-") + "ms";
    }).join("\n") : "Belum ada log eksekusi untuk sesi ini.";
  }

  async function refreshTraces() {
    if (!session || refreshingTraces) return;
    refreshingTraces = true;
    try {
      if (!activeChatSessionId || activeChatSessionIsNew) { traceRows = []; renderTraceLog(); return; }
      const data = await signedRequest("GET", "/v1/terminal/traces?after=0&limit=50&session_id=" + encodeURIComponent(activeChatSessionId));
      const rows = Array.isArray(data.traces) ? data.traces : [];
      const toolRows = Array.isArray(data.tool_traces) ? data.tool_traces.map((row) => ({
        ...row, status: row.outcome || "-", provider: row.source, model: row.operation,
      })) : [];
      traceRows = [...rows, ...toolRows];
      if (rows.length) {
        rows.forEach((row) => {
          if (row.model) $("info-model").textContent = String(row.model);
          if (row.provider) $("info-provider").textContent = String(row.provider);
          if (row.duration_ms !== null && row.duration_ms !== undefined) {
            $("info-duration").textContent = String(row.duration_ms) + " ms";
          }
          if (row.event) $("info-event").textContent = String(row.event);
        });
      }
      renderTraceLog();
    } catch (_) {
      // Trace display is diagnostic-only; it must not interrupt chat delivery.
    } finally {
      refreshingTraces = false;
    }
  }

  async function refreshHistory(initial) {
    if (!session || refreshing || activeChatSessionIsNew) return;
    if (!activeChatSessionId) return;
    refreshing = true;
    const scope = "&session_id=" + encodeURIComponent(activeChatSessionId);
    const path = initial
      ? "/v1/terminal/history?before=9007199254740991&limit=50" + scope
      : "/v1/terminal/history?after=" + String(cursor) + "&limit=50" + scope;
    try {
      const data = await signedRequest("GET", path);
      const rows = Array.isArray(data.messages) ? data.messages : [];
      rows.forEach((row) => appendMessage(row, !initial));
      if (!rows.length && initial && messages.childElementCount === 0) {
        const empty = document.createElement("div");
        empty.className = "empty";
        empty.textContent = "Belum ada percakapan. Kirim pesan pertama ke DW.";
        messages.replaceChildren(empty);
      }
      chatStatus.textContent = "";
      setConnection(true);
      $("info-sync").textContent = new Date().toLocaleTimeString("id-ID");
      broken = false;
      renderState();
      await refreshTraces();
    } catch (error) {
      if (error.status === 401 || error.status === 403) {
        showLogin("Kredensial tidak valid atau akses owner sudah dicabut.");
        return;
      }
      chatStatus.textContent = "";
      setConnection(false);
      addLoginLog("Koneksi terputus: " + String(error.message || "gangguan"));
      broken = true;
      renderState();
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
      activeChatSessionId = crypto.randomUUID();
      activeChatSessionIsNew = true;
      cursor = 0;
      traceCursor = 0;
      traceRows = [];
      rendered.clear();
      activeMessageIds.clear();
      optimistic.clear();
      messages.replaceChildren();
      const empty = document.createElement("div");
      empty.className = "empty";
      empty.textContent = "Terminal siap. Mulai percakapan baru dengan DW.";
      messages.append(empty);
      renderTraceLog();
      waitingSince = 0;
      broken = false;
      $("token").value = "";
      login.style.display = "none";
      chat.style.display = "flex";
      document.body.classList.remove("auth");
      setConnection(true);
      addLoginLog("Login berhasil");
      await loadSavedSessions();
      if (session) pollHandle = window.setInterval(() => refreshHistory(false), 3000);
    } catch (error) {
      session = null;
      loginError.textContent = error.status === 401 || error.status === 403
        ? "Kredensial tidak cocok atau instalasi tidak aktif."
        : "Tidak dapat menghubungkan: " + error.message;
      setConnection(false);
      addLoginLog("Login gagal");
      $("token").value = "";
    } finally {
      loginButton.disabled = false;
    }
  });

  $("send-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    stopListening();
    const text = messageInput.value.trim();
    if (!text || !session) return;
    voiceStatus.textContent = "";
    if (!activeChatSessionId) {
      activeChatSessionId = crypto.randomUUID();
      activeChatSessionIsNew = true;
    }
    const clientMessageId = "web:" + crypto.randomUUID();
    messageInput.value = "";
    appendOptimisticMessage(text, clientMessageId);
    sendButton.disabled = true;
    chatStatus.textContent = "Mengirim pesan ke mailbox DW…";
    broken = false;
    speakingUntil = 0;
    waitingSince = Date.now();
    renderState();
    try {
      const data = await signedRequest("POST", "/v1/terminal/messages", {
        message_id: clientMessageId,
        session_id: activeChatSessionId,
        text
      });
      if (data.message) appendMessage(data.message, true);
      activeChatSessionIsNew = false;
      chatStatus.textContent = "Pesan terkirim ke mailbox. Menunggu DW membalas…";
      await loadSavedSessions();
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
        messageInput.value = text;
        chatStatus.textContent = "Pesan belum terkirim: " + error.message + " · teks dikembalikan ke kolom pesan.";
        waitingSince = 0;
        broken = true;
        renderState();
      }
    } finally {
      sendButton.disabled = false;
    }
  });

  messageInput.addEventListener("input", () => {
    broken = false;
    renderState();
  });
  messageInput.addEventListener("blur", renderState);
  $("sidebar-toggle").addEventListener("click", async () => {
    const open = !sidebar.classList.contains("open");
    sidebar.classList.toggle("open", open);
    $("sidebar-toggle").setAttribute("aria-expanded", String(open));
    if (open) await loadSavedSessions();
  });
  $("session-new").addEventListener("click", createNewChatSession);
  $("execution-log-toggle").addEventListener("click", () => {
    const panel = $("trace-panel");
    panel.hidden = !panel.hidden;
    $("execution-log-toggle").setAttribute("aria-expanded", String(!panel.hidden));
  });
  $("trace-copy").addEventListener("click", async () => {
    const text = $("trace-log").textContent || "";
    const status = $("trace-copy-status");
    try {
      await copyTextToClipboard(text);
      status.textContent = "Tersalin";
      $("trace-copy").setAttribute("aria-label", "Log eksekusi berhasil disalin");
    } catch {
      status.textContent = "Gagal menyalin";
      $("trace-copy").setAttribute("aria-label", "Gagal menyalin log eksekusi");
    }
    window.setTimeout(() => {
      status.textContent = "";
      $("trace-copy").setAttribute("aria-label", "Salin seluruh log eksekusi");
    }, 2200);
  });
  $("account-settings").addEventListener("click", () => {
    voiceStatus.textContent = "Pengaturan akun akan tersedia pada tahap pengembangan berikutnya.";
  });
  $("logout").addEventListener("click", () => {
    addLoginLog("Logout");
    showLogin("");
  });
  micButton.addEventListener("click", () => {
    if (!recognition) {
      startListening();
      return;
    }
    recognition.stop();
  });
  speakToggle.addEventListener("click", () => {
    if (!readAloud && !localVoice()) {
      voiceStatus.textContent = "Perangkat ini tidak punya suara bahasa Indonesia lokal untuk membacakan balasan.";
      return;
    }
    voiceStatus.textContent = "";
    setReadAloud(!readAloud);
  });
  // Sebagian browser baru memuat daftar suara setelah diminta sekali.
  if (synth) synth.getVoices();
  tick();
  window.setInterval(tick, 1000);
})();
</script>
</body>
</html>`;

export function createChatPageResponse(): Response {
  const random = crypto.getRandomValues(new Uint8Array(18));
  const nonce = btoa(String.fromCharCode(...random));
  const page = PAGE.replace("__ORB_SCRIPT__", () => ORB_SCRIPT).replaceAll("__CSP_NONCE__", nonce);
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
      "permissions-policy": "camera=(), microphone=(self), geolocation=()",
    },
  });
}