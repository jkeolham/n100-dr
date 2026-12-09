#!/usr/bin/env python3
"""
Hojak N100-DR Encrypted Page Builder
src.html의 평문 대시보드 본문(<div id="main-app">...</div>)을 추출하여
PBKDF2-HMAC-SHA256 (600,000회) + AES-256-GCM으로 암호화한 index.html을 생성합니다.
소스 파일(src.html)과 비밀번호는 GitHub 공개 저장소에 절대 올라가지 않습니다.
"""
import os
import re
import json
import base64
import getpass
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_HTML = os.path.join(BASE_DIR, "src.html")
OUT_HTML = os.path.join(BASE_DIR, "index.html")
ITERATIONS = 600_000


def encrypt_payload(plaintext: str, password: str) -> dict:
    salt = os.urandom(16)
    iv = os.urandom(12)
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        iterations=ITERATIONS,
    )
    key = kdf.derive(password.encode("utf-8"))
    aesgcm = AESGCM(key)
    ciphertext = aesgcm.encrypt(iv, plaintext.encode("utf-8"), None)
    return {
        "v": 1,
        "iter": ITERATIONS,
        "salt": base64.b64encode(salt).decode("ascii"),
        "iv": base64.b64encode(iv).decode("ascii"),
        "data": base64.b64encode(ciphertext).decode("ascii"),
    }


def extract_parts(html: str) -> tuple[str, str]:
    head_match = re.search(r"(<!doctype html>.*?)(?=</style>)", html, re.IGNORECASE | re.DOTALL)
    if not head_match:
        raise ValueError("src.html에서 <head>/<style> 영역을 찾을 수 없습니다.")
    head_prefix = head_match.group(1)

    main_match = re.search(
        r'(<div id="main-app">.*?</div>)\s*<script>',
        html,
        re.DOTALL,
    )
    if not main_match:
        raise ValueError("src.html에서 <div id=\"main-app\"> 본문을 찾을 수 없습니다.")
    main_html = main_match.group(1)

    # <div id="main-app"> 내부 컨텐츠만 추출
    inner_match = re.match(r'^<div id="main-app">(.*)</div>$', main_html, re.DOTALL)
    if not inner_match:
        raise ValueError("main-app 내부 추출 실패")
    return head_prefix, inner_match.group(1).strip()


def build():
    if not os.path.exists(SRC_HTML):
        raise FileNotFoundError(f"{SRC_HTML} 파일이 없습니다.")

    password = os.environ.get("DR_WEB_PASS", "").strip()
    if not password:
        password = getpass.getpass("런북 웹앱 암호화 비밀번호 입력 (8자 이상 권장): ").strip()
    if len(password) < 4:
        raise ValueError("비밀번호는 최소 4자 이상이어야 합니다.")

    with open(SRC_HTML, "r", encoding="utf-8") as f:
        src_content = f.read()

    head_prefix, main_inner_html = extract_parts(src_content)
    payload = encrypt_payload(main_inner_html, password)
    payload_json = json.dumps(payload, ensure_ascii=False)

    extra_css = """
  /* ---------------- 암호화 잠금 입력 폼 ---------------- */
  .pass-form {
    display: flex;
    flex-direction: column;
    gap: 12px;
    margin-top: 8px;
  }
  .pass-input {
    width: 100%;
    background: rgba(9, 13, 19, 0.9);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 14px 16px;
    color: var(--text-bright);
    font-size: 16px;
    font-family: var(--font-mono);
    text-align: center;
    letter-spacing: 0.12em;
    outline: none;
    transition: border-color 0.2s, box-shadow 0.2s;
  }
  .pass-input:focus {
    border-color: var(--blue);
    box-shadow: 0 0 0 3px rgba(88, 166, 255, 0.25);
  }
  .unlock-btn {
    width: 100%;
    background: linear-gradient(135deg, #2f81f7, #1f6feb);
    color: #fff;
    border: none;
    border-radius: 12px;
    padding: 13px 18px;
    font-size: 15px;
    font-weight: 700;
    cursor: pointer;
    transition: transform 0.12s, opacity 0.2s;
  }
  .unlock-btn:hover { opacity: 0.92; }
  .unlock-btn:active { transform: scale(0.98); }
  .unlock-btn:disabled { opacity: 0.55; cursor: wait; }
  .enc-badge {
    display: inline-block;
    margin-top: 14px;
    font-size: 11px;
    font-family: var(--font-mono);
    color: var(--green);
    background: rgba(63, 185, 80, 0.1);
    border: 1px solid rgba(63, 185, 80, 0.3);
    padding: 4px 10px;
    border-radius: 999px;
  }
"""

    output_html = f"""{head_prefix}
{extra_css}
</style>
</head>
<body>

<!-- AES-256-GCM 암호화 잠금 화면 -->
<div id="pin-screen">
  <div class="pin-card" id="pin-card">
    <div class="pin-icon">🔐</div>
    <h1 class="pin-title">N100 재해복구(DR) 관제실</h1>
    <p class="pin-sub">복호화 비밀번호를 입력하세요</p>

    <form class="pass-form" onsubmit="handleUnlock(event)">
      <input
        type="password"
        id="pass-input"
        class="pass-input"
        placeholder="••••••••"
        autocomplete="current-password"
        autofocus
        required
      >
      <button type="submit" id="unlock-btn" class="unlock-btn">🔓 복호화 및 잠금 해제</button>
    </form>

    <div class="pin-err-msg" id="pin-err"></div>
    <div class="enc-badge">AES-256-GCM · PBKDF2-SHA256</div>
  </div>
</div>

<!-- 복호화된 본문이 동적으로 마운트되는 영역 -->
<div id="main-app"></div>

<script>
  const ENCRYPTED_PAYLOAD = {payload_json};

  function b64ToBytes(b64) {{
    const bin = atob(b64);
    const bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    return bytes;
  }}

  async function decryptHtml(password) {{
    const enc = new TextEncoder();
    const keyMaterial = await crypto.subtle.importKey(
      "raw",
      enc.encode(password),
      {{ name: "PBKDF2" }},
      false,
      ["deriveKey"]
    );
    const key = await crypto.subtle.deriveKey(
      {{
        name: "PBKDF2",
        salt: b64ToBytes(ENCRYPTED_PAYLOAD.salt),
        iterations: ENCRYPTED_PAYLOAD.iter,
        hash: "SHA-256"
      }},
      keyMaterial,
      {{ name: "AES-GCM", length: 256 }},
      false,
      ["decrypt"]
    );
    const decryptedBuf = await crypto.subtle.decrypt(
      {{ name: "AES-GCM", iv: b64ToBytes(ENCRYPTED_PAYLOAD.iv) }},
      key,
      b64ToBytes(ENCRYPTED_PAYLOAD.data)
    );
    return new TextDecoder().decode(decryptedBuf);
  }}

  async function handleUnlock(e) {{
    e.preventDefault();
    const input = document.getElementById("pass-input");
    const btn = document.getElementById("unlock-btn");
    const errEl = document.getElementById("pin-err");
    const card = document.getElementById("pin-card");
    const password = input.value;

    if (!password) return;
    btn.disabled = true;
    btn.innerText = "복호화 중...";
    errEl.innerText = "";

    try {{
      const html = await decryptHtml(password);
      const mainApp = document.getElementById("main-app");
      mainApp.innerHTML = html;
      document.getElementById("pin-screen").classList.add("hidden");
      mainApp.classList.add("visible");
      input.value = "";
    }} catch (err) {{
      card.classList.add("shake");
      errEl.innerText = "비밀번호가 올바르지 않습니다.";
      setTimeout(() => card.classList.remove("shake"), 500);
    }} finally {{
      btn.disabled = false;
      btn.innerText = "🔓 복호화 및 잠금 해제";
    }}
  }}

  function lockScreen() {{
    const mainApp = document.getElementById("main-app");
    mainApp.classList.remove("visible");
    mainApp.innerHTML = "";
    document.getElementById("pin-err").innerText = "";
    document.getElementById("pin-screen").classList.remove("hidden");
    setTimeout(() => document.getElementById("pass-input").focus(), 100);
  }}

  function switchTab(tabId) {{
    document.querySelectorAll(".tab-pane").forEach(p => p.classList.remove("active"));
    document.querySelectorAll(".tab-btn").forEach(b => b.classList.remove("active"));
    document.getElementById("tab-" + tabId).classList.add("active");
    if (typeof event !== "undefined" && event && event.currentTarget) {{
      event.currentTarget.classList.add("active");
    }}
  }}

  function copyCode(btn) {{
    const code = btn.closest(".code-block").querySelector("pre code").innerText;
    navigator.clipboard.writeText(code).then(() => {{
      const originalText = btn.innerText;
      btn.innerText = "✓ 복사됨!";
      btn.style.background = "#238636";
      setTimeout(() => {{
        btn.innerText = originalText;
        btn.style.background = "";
      }}, 2000);
    }});
  }}

  function copyAutoDrRestore() {{
    const cmd = 'bash /home/ttolmany/scripts/auto-dr/bootstrap-restore.sh /home/ttolmany/gdrive/DR_Vault/latest';
    navigator.clipboard.writeText(cmd).then(() => {{
      alert("Hojak Auto-DR 클라우드 원클릭 복구 명령어가 복사되었습니다!\\n(N100 로컬 키 자동 인식)\\n\\n" + cmd);
    }});
  }}

  function copyMigrationOneLiner() {{
    const cmd = 'mkdir -p /tmp/dr_migration && rclone copy jkGdrive:DR_Vault/latest /tmp/dr_migration && bash /tmp/dr_migration/bootstrap-restore.sh /tmp/dr_migration';
    navigator.clipboard.writeText(cmd).then(() => {{
      alert("신규 백업 서버 원클릭 마이그레이션 명령어가 복사되었습니다!\\n\\n💡 팁: 새 머신에서 최초 1회 아래 키 등록 후 실행하시면 단 한 줄로 완료됩니다:\\nmkdir -p ~/.config/auto-dr && echo \\"<마스터키>\\" > ~/.config/auto-dr/dr_vault.key && chmod 600 ~/.config/auto-dr/dr_vault.key\\n\\n" + cmd);
    }});
  }}

  function copyRebootRestore() {{
    navigator.clipboard.writeText("bash /home/ttolmany/scripts/n100-reboot-restore.sh").then(() => {{
      alert("원클릭 복구 명령어가 클립보드에 복사되었습니다!\\n\\nbash /home/ttolmany/scripts/n100-reboot-restore.sh");
    }});
  }}
</script>
</body>
</html>
"""

    with open(OUT_HTML, "w", encoding="utf-8") as f:
        f.write(output_html)
    print(f"[OK] Encrypted index.html generated ({os.path.getsize(OUT_HTML):,} bytes)")


if __name__ == "__main__":
    build()
