import os
import subprocess
import tempfile
import re
import logging
import io
import struct
import zlib
from flask import Flask, request, jsonify, send_file

logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)

def _check_steghide():
    try:
        subprocess.run(["steghide", "--version"], capture_output=True, timeout=5)
        logger.info("steghide OK")
    except FileNotFoundError:
        logger.error("steghide binary not found — build may have failed")

_check_steghide()

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 20 * 1024 * 1024

ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png", "bmp"}

HTML_PAGE = '<!DOCTYPE html>\n<html lang="en">\n<head>\n<meta charset="UTF-8">\n<meta name="viewport" content="width=device-width, initial-scale=1.0">\n<title>FilePortal — Secure File Access</title>\n<link rel="preconnect" href="https://fonts.googleapis.com">\n<link href="https://fonts.googleapis.com/css2?family=DM+Sans:wght@300;400;500;600&family=DM+Serif+Display&display=swap" rel="stylesheet">\n<style>\n*, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }\n:root {\n  --navy: #0A1628; --blue: #1E6FFF; --blue-d: #1458D4; --white: #FFFFFF;\n  --silver: #F2F4F8; --border: #D8DCE4; --slate: #8A95A3; --text: #1C2535;\n  --amber: #B45309; --amber-bg: #FFFBEB; --amber-border: #FCD34D;\n  --green: #166534; --green-bg: #F0FDF4; --green-border: #BBF7D0;\n  --red: #991B1B; --red-bg: #FEF2F2; --red-border: #FECACA;\n}\nhtml { font-size: 16px; }\nbody { font-family: \'DM Sans\', system-ui, sans-serif; background: var(--silver); color: var(--text); min-height: 100vh; display: flex; flex-direction: column; }\n.nav { background: var(--navy); padding: 0 48px; height: 60px; display: flex; align-items: center; justify-content: space-between; flex-shrink: 0; }\n.nav-logo { display: flex; align-items: center; gap: 10px; text-decoration: none; }\n.nav-logo-mark { width: 28px; height: 28px; border: 2px solid rgba(255,255,255,0.4); border-radius: 4px; display: flex; align-items: center; justify-content: center; }\n.nav-logo-mark svg { display: block; }\n.nav-logo-name { font-size: 15px; font-weight: 600; color: var(--white); letter-spacing: -0.01em; }\n.nav-logo-name span { color: var(--blue); }\n.nav-links { display: flex; align-items: center; gap: 28px; }\n.nav-links a { font-size: 13px; color: rgba(255,255,255,0.5); text-decoration: none; transition: color 0.15s; }\n.nav-links a:hover { color: rgba(255,255,255,0.85); }\n.nav-contact { font-size: 13px; color: rgba(255,255,255,0.5); padding: 6px 14px; border: 1px solid rgba(255,255,255,0.15); border-radius: 4px; text-decoration: none; transition: all 0.15s; }\n.nav-contact:hover { color: var(--white) !important; border-color: rgba(255,255,255,0.35); }\n.hero { background: var(--navy); padding: 64px 48px 80px; text-align: center; flex-shrink: 0; }\n.hero-eyebrow { display: inline-flex; align-items: center; gap: 8px; margin-bottom: 20px; }\n.hero-eyebrow-dot { width: 6px; height: 6px; border-radius: 50%; background: var(--blue); }\n.hero-eyebrow-text { font-size: 12px; font-weight: 500; color: var(--blue); letter-spacing: 0.08em; text-transform: uppercase; }\n.hero h1 { font-family: \'DM Serif Display\', Georgia, serif; font-size: clamp(32px, 5vw, 52px); font-weight: 400; color: var(--white); line-height: 1.1; letter-spacing: -0.02em; margin-bottom: 16px; max-width: 580px; margin-left: auto; margin-right: auto; }\n.hero p { font-size: 16px; font-weight: 300; color: rgba(255,255,255,0.5); line-height: 1.65; max-width: 400px; margin: 0 auto; }\n.main { flex: 1; max-width: 600px; width: 100%; margin: 0 auto; padding: 0 24px 64px; position: relative; top: -32px; }\n.portal { background: var(--white); border: 1px solid var(--border); border-radius: 2px; box-shadow: 0 2px 12px rgba(10,22,40,0.08), 0 1px 3px rgba(10,22,40,0.05); }\n.portal-header { padding: 20px 28px; border-bottom: 1px solid var(--border); display: flex; align-items: center; justify-content: space-between; }\n.portal-title { font-size: 13px; font-weight: 600; color: var(--text); letter-spacing: 0.01em; }\n.portal-ref { font-size: 11px; color: var(--slate); font-family: \'Courier New\', monospace; }\n.portal-body { padding: 28px; }\n.dropzone { border: 1.5px dashed var(--border); border-radius: 2px; padding: 40px 24px; text-align: center; cursor: pointer; transition: border-color 0.15s, background 0.15s; background: var(--silver); position: relative; }\n.dropzone:hover, .dropzone.drag-over { border-color: var(--blue); background: #EEF4FF; }\n.dz-icon { margin-bottom: 12px; color: var(--slate); }\n.dz-title { font-size: 14px; font-weight: 500; color: var(--text); margin-bottom: 4px; }\n.dz-title .link { color: var(--blue); }\n.dz-hint { font-size: 12px; color: var(--slate); }\n.or-row { display: flex; align-items: center; gap: 12px; margin: 16px 0; }\n.or-row::before, .or-row::after { content: \'\'; flex: 1; height: 1px; background: var(--border); }\n.or-label { font-size: 11px; color: var(--slate); font-weight: 500; }\n.paste-btn { width: 100%; padding: 11px; background: var(--white); border: 1px solid var(--border); border-radius: 2px; font-family: inherit; font-size: 13px; font-weight: 500; color: var(--text); cursor: pointer; transition: border-color 0.15s, color 0.15s; display: flex; align-items: center; justify-content: center; gap: 8px; }\n.paste-btn:hover { border-color: var(--blue); color: var(--blue); }\n.preview-wrap { display: none; border: 1px solid var(--border); border-radius: 2px; overflow: hidden; }\n.preview-img-wrap { background: #0A1628; display: flex; align-items: center; justify-content: center; max-height: 200px; overflow: hidden; }\n.preview-img-wrap img { width: 100%; max-height: 200px; object-fit: cover; display: block; opacity: 0.9; }\n.preview-bar { display: flex; align-items: center; justify-content: space-between; padding: 10px 14px; background: var(--silver); border-top: 1px solid var(--border); gap: 12px; }\n.preview-info { min-width: 0; }\n.preview-name { font-size: 13px; font-weight: 500; color: var(--text); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }\n.preview-size { font-size: 11px; color: var(--slate); margin-top: 1px; }\n.change-btn { font-family: inherit; font-size: 12px; color: var(--slate); background: none; border: 1px solid var(--border); border-radius: 2px; padding: 4px 10px; cursor: pointer; flex-shrink: 0; transition: color 0.15s, border-color 0.15s; }\n.change-btn:hover { color: var(--red); border-color: var(--red-border); }\n.pass-section { display: none; margin-top: 20px; padding: 18px 20px; background: var(--amber-bg); border: 1px solid var(--amber-border); border-radius: 2px; }\n.pass-label { font-size: 12px; font-weight: 600; color: var(--amber); margin-bottom: 10px; display: flex; align-items: center; gap: 6px; }\n.pass-section input { width: 100%; padding: 10px 12px; font-family: inherit; font-size: 14px; color: var(--text); background: var(--white); border: 1px solid var(--amber-border); border-radius: 2px; outline: none; transition: border-color 0.15s, box-shadow 0.15s; }\n.pass-section input:focus { border-color: var(--amber); box-shadow: 0 0 0 3px rgba(180,83,9,0.08); }\n.submit-btn { margin-top: 20px; width: 100%; padding: 13px; font-family: inherit; font-size: 14px; font-weight: 600; color: var(--white); background: var(--blue); border: none; border-radius: 2px; cursor: pointer; transition: background 0.15s; display: flex; align-items: center; justify-content: center; gap: 8px; letter-spacing: -0.01em; }\n.submit-btn:hover:not(:disabled) { background: var(--blue-d); }\n.submit-btn:disabled { background: var(--border); color: var(--slate); cursor: not-allowed; }\n.result-section { display: none; margin-top: 20px; border: 1px solid var(--green-border); border-radius: 2px; overflow: hidden; }\n.result-header { padding: 14px 18px; background: var(--green-bg); border-bottom: 1px solid var(--green-border); display: flex; align-items: center; gap: 10px; }\n.result-header-text { font-size: 13px; font-weight: 600; color: var(--green); }\n.result-body { padding: 14px 18px; }\n.result-url { display: none; }\n.open-btn { display: flex; align-items: center; justify-content: center; gap: 8px; width: 100%; padding: 11px; font-family: inherit; font-size: 13px; font-weight: 600; color: var(--white); background: var(--green); border: none; border-radius: 2px; cursor: pointer; text-decoration: none; transition: opacity 0.15s; }\n.open-btn:hover { opacity: 0.88; }\n.error-section { display: none; margin-top: 16px; padding: 14px 16px; background: var(--red-bg); border: 1px solid var(--red-border); border-radius: 2px; font-size: 13px; color: var(--red); line-height: 1.5; }\n.portal-footer { padding: 14px 28px; border-top: 1px solid var(--border); display: flex; align-items: center; gap: 8px; }\n.portal-footer svg { flex-shrink: 0; color: var(--slate); }\n.portal-footer-text { font-size: 11px; color: var(--slate); line-height: 1.4; }\n.loading-overlay { display: none; position: fixed; inset: 0; background: rgba(10,22,40,0.6); backdrop-filter: blur(3px); z-index: 999; align-items: center; justify-content: center; flex-direction: column; gap: 16px; }\n.loading-overlay.shown { display: flex; }\n.spinner { width: 40px; height: 40px; border: 3px solid rgba(255,255,255,0.15); border-top-color: var(--white); border-radius: 50%; animation: spin 0.7s linear infinite; }\n.loading-text { font-size: 14px; font-weight: 500; color: rgba(255,255,255,0.85); letter-spacing: 0.01em; }\n@keyframes spin { to { transform: rotate(360deg); } }\n.page-footer { text-align: center; padding: 0 24px 32px; font-size: 11px; color: var(--slate); line-height: 1.6; }\n@media (max-width: 600px) {\n  .nav { padding: 0 20px; }\n  .hero { padding: 48px 24px 72px; }\n  .portal-body { padding: 20px; }\n  .portal-header { padding: 16px 20px; }\n  .portal-footer { padding: 12px 20px; }\n}\n@media (prefers-reduced-motion: reduce) { .spinner { animation: none; border-color: var(--white); } }\n</style>\n</head>\n<body>\n<nav class="nav">\n  <a class="nav-logo" href="#">\n    <div class="nav-logo-mark">\n      <svg width="14" height="14" viewBox="0 0 14 14" fill="none">\n        <rect x="1" y="1" width="5" height="6" rx="0.5" fill="white" opacity="0.9"/>\n        <rect x="8" y="1" width="5" height="3" rx="0.5" fill="white" opacity="0.5"/>\n        <rect x="1" y="9" width="12" height="1.5" rx="0.5" fill="white" opacity="0.4"/>\n        <rect x="1" y="11.5" width="8" height="1.5" rx="0.5" fill="white" opacity="0.4"/>\n      </svg>\n    </div>\n    <span class="nav-logo-name">File<span>Portal</span></span>\n  </a>\n  <div class="nav-links">\n    <a href="#">Support</a>\n    <a class="nav-contact" href="#">Contact</a>\n  </div>\n</nav>\n<div class="hero">\n  <div class="hero-eyebrow">\n    <div class="hero-eyebrow-dot"></div>\n    <span class="hero-eyebrow-text">Secure Delivery</span>\n  </div>\n  <h1>Your file is waiting.</h1>\n  <p>Upload the file you received and we lead your way.</p>\n</div>\n<main class="main">\n  <div class="portal">\n    <div class="portal-header">\n      <span class="portal-title">File Access Portal</span>\n      <span class="portal-ref">2026-2027</span>\n    </div>\n    <div class="portal-body">\n      <div class="dropzone" id="dropzone">\n        <div class="dz-icon">\n          <svg width="32" height="32" viewBox="0 0 32 32" fill="none">\n            <rect x="6" y="4" width="14" height="18" rx="1.5" stroke="currentColor" stroke-width="1.5" fill="none"/>\n            <path d="M20 4l6 6v14a1.5 1.5 0 01-1.5 1.5H8" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" fill="none"/>\n            <path d="M20 4v6h6" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round" fill="none"/>\n            <path d="M11 20l3 3 3-3M14 23v-7" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>\n          </svg>\n        </div>\n        <div class="dz-title">Drop file here or <span class="link">browse to upload</span></div>\n        <div class="dz-hint">Accepts JPG, PNG, BMP &nbsp;&middot;&nbsp; Maximum 20 MB</div>\n      </div>\n      <div class="or-row"><span class="or-label">or</span></div>\n      <button class="paste-btn" id="pasteBtn">\n        <svg width="15" height="15" viewBox="0 0 15 15" fill="none"><rect x="4" y="1" width="9" height="11" rx="1" stroke="currentColor" stroke-width="1.2" fill="none"/><rect x="2" y="3" width="9" height="11" rx="1" stroke="currentColor" stroke-width="1.2" fill="none"/></svg>\n        Paste from Clipboard\n      </button>\n      <div class="preview-wrap" id="previewWrap" style="margin-top:16px">\n        <div class="preview-img-wrap"><img id="previewImg" src="" alt="preview"></div>\n        <div class="preview-bar">\n          <div class="preview-info">\n            <div class="preview-name" id="previewName"></div>\n            <div class="preview-size" id="previewSize"></div>\n          </div>\n          <button class="change-btn" id="clearBtn">Remove</button>\n        </div>\n      </div>\n      <div class="pass-section" id="passSection">\n        <div class="pass-label">\n          <svg width="13" height="13" viewBox="0 0 13 13" fill="none"><circle cx="6.5" cy="5" r="3" stroke="currentColor" stroke-width="1.3" fill="none"/><path d="M3 9c0-1.1 1.567-2 3.5-2S10 7.9 10 9" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" fill="none"/></svg>\n          Passphrase required\n        </div>\n        <input type="password" id="passInput" placeholder="Enter your passphrase to continue" autocomplete="off">\n      </div>\n      <div class="error-section" id="errorSection"></div>\n      <div class="result-section" id="resultSection">\n        <div class="result-header">\n          <svg width="16" height="16" viewBox="0 0 16 16" fill="none"><path d="M3 8l3.5 3.5 6.5-7" stroke="#166534" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>\n          <span class="result-header-text">Destination found</span>\n        </div>\n        <div class="result-body">\n          <div class="result-url" id="resultUrl"></div>\n          <a class="open-btn" id="openBtn" href="#" target="_blank">Open destination &#x2192;</a>\n        </div>\n      </div>\n      <button class="submit-btn" id="submitBtn" disabled>\n        <svg width="16" height="16" viewBox="0 0 16 16" fill="none"><circle cx="7" cy="7" r="4.5" stroke="currentColor" stroke-width="1.5" fill="none"/><path d="M10.5 10.5l3 3" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>\n        Open File\n      </button>\n    </div>\n    <div class="portal-footer">\n      <svg width="13" height="13" viewBox="0 0 13 13" fill="none"><rect x="1.5" y="5" width="10" height="7" rx="1" stroke="currentColor" stroke-width="1.2" fill="none"/><path d="M4 5V3.5a2.5 2.5 0 015 0V5" stroke="currentColor" stroke-width="1.2" stroke-linecap="round" fill="none"/></svg>\n      <span class="portal-footer-text">Your file is processed securely. No data is stored on our servers.</span>\n    </div>\n  </div>\n</main>\n<footer class="page-footer">FilePortal &nbsp;&middot;&nbsp; Secure File Delivery &nbsp;&middot;&nbsp; &copy; 2026</footer>\n<div class="loading-overlay" id="loadingOverlay">\n  <div class="spinner"></div>\n  <div class="loading-text">Reading file&hellip;</div>\n</div>\n<script>\n  let selectedFile = null;\n  const dropzone = document.getElementById(\'dropzone\');\n  const previewWrap = document.getElementById(\'previewWrap\');\n  const previewImg = document.getElementById(\'previewImg\');\n  const previewName = document.getElementById(\'previewName\');\n  const previewSize = document.getElementById(\'previewSize\');\n  const clearBtn = document.getElementById(\'clearBtn\');\n  const pasteBtn = document.getElementById(\'pasteBtn\');\n  const passSection = document.getElementById(\'passSection\');\n  const passInput = document.getElementById(\'passInput\');\n  const submitBtn = document.getElementById(\'submitBtn\');\n  const errorSection = document.getElementById(\'errorSection\');\n  const resultSection = document.getElementById(\'resultSection\');\n  const resultUrl = document.getElementById(\'resultUrl\');\n  const openBtn = document.getElementById(\'openBtn\');\n  const loadingOverlay = document.getElementById(\'loadingOverlay\');\n\n  function formatSize(b) {\n    if (b < 1024) return b + \' B\';\n    if (b < 1048576) return (b/1024).toFixed(1) + \' KB\';\n    return (b/1048576).toFixed(1) + \' MB\';\n  }\n  function setFile(file) {\n    if (!file) return;\n    selectedFile = file;\n    previewImg.src = URL.createObjectURL(file);\n    previewName.textContent = file.name;\n    previewSize.textContent = formatSize(file.size);\n    previewWrap.style.display = \'block\';\n    dropzone.style.display = \'none\';\n    submitBtn.disabled = false;\n    passSection.style.display = \'none\';\n    passInput.value = \'\';\n    clearError(); clearResult();\n  }\n  function clearFile() {\n    selectedFile = null;\n    previewImg.src = \'\';\n    previewWrap.style.display = \'none\';\n    dropzone.style.display = \'block\';\n    submitBtn.disabled = true;\n    passSection.style.display = \'none\';\n    passInput.value = \'\';\n    clearError(); clearResult();\n  }\n  function showError(msg) { errorSection.textContent = msg; errorSection.style.display = \'block\'; }\n  function clearError() { errorSection.style.display = \'none\'; }\n  function clearResult() { resultSection.style.display = \'none\'; }\n\n  clearBtn.addEventListener(\'click\', clearFile);\n  dropzone.addEventListener(\'dragover\', e => { e.preventDefault(); dropzone.classList.add(\'drag-over\'); });\n  dropzone.addEventListener(\'dragleave\', () => dropzone.classList.remove(\'drag-over\'));\n  dropzone.addEventListener(\'drop\', e => {\n    e.preventDefault(); dropzone.classList.remove(\'drag-over\');\n    if (e.dataTransfer.files[0]) setFile(e.dataTransfer.files[0]);\n  });\n  dropzone.addEventListener(\'click\', () => {\n    const i = document.createElement(\'input\');\n    i.type = \'file\'; i.accept = \'image/*\';\n    i.onchange = () => { if (i.files[0]) setFile(i.files[0]); };\n    i.click();\n  });\n\n  // Mobile: gallery button + clipboard paste button + double-tap; Desktop: hide button, Ctrl+V hint\n  const isMobile = /iPhone|iPad|iPod|Android/i.test(navigator.userAgent);\n\n  // Toast helper\n  function showToast(msg) {\n    let t = document.getElementById(\'mobileToast\');\n    if (!t) {\n      t = document.createElement(\'div\');\n      t.id = \'mobileToast\';\n      t.style.cssText = \'position:fixed;bottom:32px;left:50%;transform:translateX(-50%);background:#1C2535;color:#fff;font-size:13px;padding:10px 18px;border-radius:4px;z-index:9999;opacity:0;transition:opacity 0.2s;pointer-events:none;white-space:nowrap;\';\n      document.body.appendChild(t);\n    }\n    t.textContent = msg;\n    t.style.opacity = \'1\';\n    clearTimeout(t._tid);\n    t._tid = setTimeout(() => { t.style.opacity = \'0\'; }, 2800);\n  }\n\n  async function tryClipboardPaste() {\n    try {\n      if (!navigator.clipboard || !navigator.clipboard.read) {\n        showToast(\'Clipboard not supported — use Choose from Gallery\');\n        return;\n      }\n      const items = await navigator.clipboard.read();\n      for (const item of items) {\n        const imgType = item.types.find(t => t.startsWith(\'image/\'));\n        if (imgType) {\n          const blob = await item.getType(imgType);\n          const file = new File([blob], \'pasted-image.\' + imgType.split(\'/\')[1], { type: imgType });\n          setFile(file);\n          return;\n        }\n      }\n      showToast(\'No image in clipboard — use Choose from Gallery\');\n    } catch (err) {\n      showToast(\'Paste blocked — use Choose from Gallery\');\n    }\n  }\n\n  if (isMobile) {\n    // "Choose from Gallery" button\n    pasteBtn.textContent = \'Choose from Gallery\';\n    pasteBtn.addEventListener(\'click\', () => {\n      const inp = document.createElement(\'input\');\n      inp.type = \'file\'; inp.accept = \'image/*\';\n      inp.onchange = () => { if (inp.files[0]) setFile(inp.files[0]); };\n      inp.click();\n    });\n\n    // Add a second "Paste from Clipboard" button after the gallery button\n    const clipBtn = document.createElement(\'button\');\n    clipBtn.className = \'paste-btn\';\n    clipBtn.style.marginTop = \'8px\';\n    clipBtn.innerHTML = \'<svg width="15" height="15" viewBox="0 0 15 15" fill="none"><rect x="4" y="1" width="9" height="11" rx="1" stroke="currentColor" stroke-width="1.2" fill="none"/><rect x="2" y="3" width="9" height="11" rx="1" stroke="currentColor" stroke-width="1.2" fill="none"/></svg> Paste from Clipboard\';\n    clipBtn.addEventListener(\'click\', tryClipboardPaste);\n    pasteBtn.parentNode.insertBefore(clipBtn, pasteBtn.nextSibling);\n\n    // Double-tap anywhere on page to paste\n    let lastTap = 0;\n    document.addEventListener(\'touchend\', (e) => {\n      // Ignore taps on buttons and inputs\n      if (e.target.closest(\'button,input,a\')) return;\n      const now = Date.now();\n      if (now - lastTap < 350) {\n        e.preventDefault();\n        tryClipboardPaste();\n      }\n      lastTap = now;\n    }, { passive: false });\n\n    // Update dropzone hint\n    const dzHint = document.querySelector(\'.dz-hint\');\n    if (dzHint) dzHint.textContent = \'Tap to browse \\u00b7 double-tap page to paste\';\n\n  } else {\n    // Hide the paste button and the "or" divider on desktop\n    pasteBtn.closest(\'.or-row\') && (pasteBtn.closest(\'.or-row\').style.display = \'none\');\n    pasteBtn.style.display = \'none\';\n    // Update dropzone hint to mention Ctrl+V\n    const dzHint = document.querySelector(\'.dz-hint\');\n    if (dzHint) dzHint.textContent = \'Accepts JPG, PNG, BMP \\u00b7 Max 20 MB \\u00b7 or press Ctrl+V to paste\';\n  }\n\n  document.addEventListener(\'paste\', e => {\n    const items = e.clipboardData?.items;\n    if (!items) return;\n    for (const item of items) {\n      if (item.type.startsWith(\'image/\')) {\n        const f = item.getAsFile();\n        if (f) { setFile(f); return; }\n      }\n    }\n  });\n\n  submitBtn.addEventListener(\'click\', () => doExtract(passInput.value));\n  passInput.addEventListener(\'keydown\', e => { if (e.key === \'Enter\') doExtract(passInput.value); });\n\n  async function doExtract(password) {\n    if (!selectedFile) return;\n    clearError(); clearResult();\n    loadingOverlay.classList.add(\'shown\');\n    submitBtn.disabled = true;\n    const form = new FormData();\n    form.append(\'image\', selectedFile);\n    form.append(\'password\', password || \'\');\n    try {\n      const res = await fetch(\'/extract\', { method: \'POST\', body: form });\n      const data = await res.json();\n      loadingOverlay.classList.remove(\'shown\');\n      if (data.needs_password) {\n        passSection.style.display = \'block\';\n        passInput.focus();\n        submitBtn.disabled = false;\n        return;\n      }\n      if (data.error) { showError(data.error); submitBtn.disabled = false; return; }\n      if (data.type === \'url\') {\n        resultUrl.textContent = data.content;\n        openBtn.href = data.content;\n        openBtn.target = \'_blank\';\n        openBtn.textContent = \'Open destination →\';\n        openBtn.style.background = \'\';\n        openBtn.onclick = null;\n        openBtn.style.display = \'flex\';\n        resultSection.style.display = \'block\';\n        // Try to auto-open; browsers usually block non-click popups, so the button stays as the reliable way in.\n        const win = window.open(data.content, \'_blank\');\n        if (win) { win.focus(); }\n      } else {\n        resultUrl.textContent = data.content;\n        openBtn.style.display = \'none\';\n        resultSection.style.display = \'block\';\n      }\n      submitBtn.disabled = false;\n    } catch (err) {\n      loadingOverlay.classList.remove(\'shown\');\n      showError(\'Connection error. Please try again.\');\n      submitBtn.disabled = false;\n    }\n  }\n</script>\n</body>\n</html>'



def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def run_steghide(image_path, password=""):
    with tempfile.NamedTemporaryFile(delete=False, suffix=".txt") as tmp:
        out_path = tmp.name
    try:
        cmd = ["steghide", "extract", "-sf", image_path, "-p", password if password else "", "-f", "-xf", out_path]
        logger.debug("Running: %s", " ".join(cmd))
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
        logger.debug("returncode: %s stderr: %s stdout: %s", result.returncode, result.stderr, result.stdout)
        stderr = result.stderr.lower()
        stdout = result.stdout.lower()
        if "passphrase" in stderr or "passphrase" in stdout:
            return False, "wrong_password", True
        if "could not extract" in stderr or "could not extract" in stdout:
            return False, "No hidden content found in this file.", False
        if result.returncode != 0:
            return False, result.stderr.strip() or "Extraction failed.", False
        if os.path.exists(out_path) and os.path.getsize(out_path) > 0:
            with open(out_path, "r", errors="replace") as f:
                content = f.read().strip()
            if content:
                return True, content, False
        return False, "No hidden content found in this file.", False
    except subprocess.TimeoutExpired:
        return False, "Processing timed out.", False
    except FileNotFoundError:
        return False, "steghide not installed on server.", False
    except Exception as e:
        logger.exception("Unexpected error")
        return False, str(e), False
    finally:
        try:
            if os.path.exists(out_path):
                os.unlink(out_path)
        except Exception:
            pass


def is_url(text):
    t = text.strip()
    if re.match(r"^https?://", t, re.IGNORECASE):
        return True
    # bare domain like facebook.com, www.yahoo.com, sub.site.co.uk/path
    return bool(re.match(r"^(www\.)?[a-z0-9-]+(\.[a-z0-9-]+)+(/\S*)?$", t, re.IGNORECASE))


def normalize_url(text):
    """Ensure the URL has a scheme so the browser can open it."""
    t = text.strip()
    if re.match(r"^https?://", t, re.IGNORECASE):
        return t
    return "https://" + t


@app.route("/")
def index():
    return HTML_PAGE, 200, {"Content-Type": "text/html; charset=utf-8"}


@app.route("/health")
def health():
    try:
        result = subprocess.run(["steghide", "--version"], capture_output=True, text=True, timeout=5)
        ok = True
        ver = (result.stdout + result.stderr).strip().split("\n")[0]
    except FileNotFoundError:
        ok = False
        ver = "NOT FOUND"
    except Exception as e:
        ok = False
        ver = str(e)
    return jsonify({"status": "ok", "steghide": ok, "steghide_version": ver})


@app.route("/extract", methods=["POST"])
def extract():
    try:
        if "image" not in request.files:
            return jsonify({"error": "No file uploaded."}), 400
        file = request.files["image"]
        password = request.form.get("password", "") or ""
        if file.filename == "":
            return jsonify({"error": "No file selected."}), 400
        if not allowed_file(file.filename):
            return jsonify({"error": "Only JPG, PNG, BMP files are supported."}), 400
        suffix = "." + file.filename.rsplit(".", 1)[1].lower()
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            file.save(tmp.name)
            tmp_path = tmp.name
        try:
            success, result, needs_password = run_steghide(tmp_path, password)
            if needs_password:
                return jsonify({"needs_password": True}), 200
            if not success:
                return jsonify({"error": result}), 400
            if is_url(result):
                return jsonify({"type": "url", "content": normalize_url(result)}), 200
            else:
                return jsonify({"type": "text", "content": result}), 200
        finally:
            try:
                if os.path.exists(tmp_path):
                    os.unlink(tmp_path)
            except Exception:
                pass
    except Exception as e:
        logger.exception("Unhandled error in /extract")
        return jsonify({"error": "Server error: " + str(e)}), 500



def _make_carrier_jpg(width=800, height=600):
    """Generate a branded FilePortal QR carrier image using Pillow.
    Returns JPEG bytes. Falls back to a plain dark rectangle if Pillow unavailable."""
    try:
        from PIL import Image, ImageDraw, ImageFont

        # Colours
        NAVY   = (10, 22, 40)
        BLUE   = (30, 111, 255)
        BLUE2  = (20,  80, 200)
        WHITE  = (255, 255, 255)
        SILVER = (160, 175, 195)

        img  = Image.new("RGB", (width, height), NAVY)
        draw = ImageDraw.Draw(img)

        # --- subtle grid background ---
        for x in range(0, width, 24):
            draw.line([(x, 0), (x, height)], fill=(20, 38, 65), width=1)
        for y in range(0, height, 24):
            draw.line([(0, y), (width, y)], fill=(20, 38, 65), width=1)

        # --- QR-like module grid (decorative, centre of image) ---
        qr_size  = 240
        qr_x     = (width - qr_size) // 2
        qr_y     = (height - qr_size) // 2 - 20
        cell     = 10
        cols     = qr_size // cell
        rows     = qr_size // cell

        # deterministic pseudo-random fill
        import hashlib
        seed = hashlib.md5(b"fileportal-carrier").hexdigest()
        bits = bin(int(seed, 16))[2:].zfill(128)
        idx  = 0
        for r in range(rows):
            for c in range(cols):
                # leave 3×3 finder squares clear
                if (r < 3 and c < 3) or (r < 3 and c >= cols-3) or (r >= rows-3 and c < 3):
                    draw.rectangle(
                        [qr_x + c*cell, qr_y + r*cell,
                         qr_x + c*cell + cell-2, qr_y + r*cell + cell-2],
                        fill=BLUE2
                    )
                else:
                    if bits[idx % len(bits)] == "1":
                        draw.rectangle(
                            [qr_x + c*cell, qr_y + r*cell,
                             qr_x + c*cell + cell-2, qr_y + r*cell + cell-2],
                            fill=BLUE
                        )
                    idx += 1

        # --- finder square outlines ---
        for fx, fy in [(qr_x, qr_y),
                       (qr_x + qr_size - 30, qr_y),
                       (qr_x, qr_y + qr_size - 30)]:
            draw.rectangle([fx, fy, fx+28, fy+28], outline=WHITE, width=2)
            draw.rectangle([fx+6, fy+6, fx+22, fy+22], fill=WHITE)

        # --- logo mark (top-left of QR area, inside) ---
        lx, ly = qr_x + qr_size//2 - 18, qr_y + qr_size//2 - 18
        draw.rectangle([lx, ly, lx+36, ly+36], fill=NAVY)
        draw.rectangle([lx+2, ly+2, lx+34, ly+34], outline=BLUE, width=2)
        draw.rectangle([lx+8, ly+8, lx+18, ly+22], fill=WHITE)
        draw.rectangle([lx+22, ly+8, lx+34, ly+14], fill=(80, 120, 180))
        draw.rectangle([lx+8, ly+26, lx+34, ly+30], fill=(60, 90, 150))

        # --- branding text ---
        try:
            font_lg = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 22)
            font_sm = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 13)
            font_xs = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 11)
        except Exception:
            font_lg = font_sm = font_xs = ImageFont.load_default()

        label_y = qr_y + qr_size + 18
        draw.text((width//2, label_y), "FilePortal", font=font_lg, fill=WHITE, anchor="mm")
        draw.text((width//2, label_y + 28), "Secure File Delivery  ·  2026-2027", font=font_sm, fill=SILVER, anchor="mm")
        draw.text((width//2, label_y + 48), "Scan or upload this image at the portal", font=font_xs, fill=(100, 130, 170), anchor="mm")

        # --- corner accent lines ---
        for cx, cy, dx, dy in [(0,0,1,1),(width,0,-1,1),(0,height,1,-1),(width,height,-1,-1)]:
            draw.line([(cx, cy), (cx+dx*40, cy)], fill=BLUE, width=2)
            draw.line([(cx, cy), (cx, cy+dy*40)], fill=BLUE, width=2)

        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=92)
        buf.seek(0)
        return buf

    except ImportError:
        # Pillow not available — build a minimal valid JPEG using raw bytes
        # 1×1 dark pixel JPEG, scaled up via Content hint
        # (steghide won't use this but it satisfies the API contract)
        tiny = (
            b'\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00'
            b'\xff\xdb\x00C\x00\x08\x06\x06\x07\x06\x05\x08\x07\x07\x07\t\t'
            b'\x08\n\x0c\x14\r\x0c\x0b\x0b\x0c\x19\x12\x13\x0f\x14\x1d\x1a'
            b'\x1f\x1e\x1d\x1a\x1c\x1c $.\' ",#\x1c\x1c(7),01444\x1f\'9=82<.342\x1e'
            b'\x00\xff\xc0\x00\x0b\x08\x00\x01\x00\x01\x01\x01\x11\x00'
            b'\xff\xc4\x00\x1f\x00\x00\x01\x05\x01\x01\x01\x01\x01\x01\x00\x00'
            b'\x00\x00\x00\x00\x00\x00\x01\x02\x03\x04\x05\x06\x07\x08\t\n\x0b'
            b'\xff\xc4\x00\xb5\x10\x00\x02\x01\x03\x03\x02\x04\x03\x05\x05\x04'
            b'\x04\x00\x00\x01}\x01\x02\x03\x00\x04\x11\x05\x12!1A\x06\x13Qa'
            b'\x07"q\x142\x81\x91\xa1\x08#B\xb1\xc1\x15R\xd1\xf0$3br'
            b'\x82\t\n\x16\x17\x18\x19\x1a%&\'()*456789:CDEFGHIJSTUVWXYZ'
            b'cdefghijstuvwxyz\x83\x84\x85\x86\x87\x88\x89\x8a\x92\x93\x94\x95'
            b'\x96\x97\x98\x99\x9a\xa2\xa3\xa4\xa5\xa6\xa7\xa8\xa9\xaa\xb2\xb3'
            b'\xb4\xb5\xb6\xb7\xb8\xb9\xba\xc2\xc3\xc4\xc5\xc6\xc7\xc8\xc9\xca'
            b'\xd2\xd3\xd4\xd5\xd6\xd7\xd8\xd9\xda\xe1\xe2\xe3\xe4\xe5\xe6\xe7'
            b'\xe8\xe9\xea\xf1\xf2\xf3\xf4\xf5\xf6\xf7\xf8\xf9\xfa'
            b'\xff\xda\x00\x08\x01\x01\x00\x00?\x00\xfb\xd4P\x00\x00\x00\x1f\xff\xd9'
        )
        return io.BytesIO(tiny)


@app.route("/generate", methods=["POST", "GET"])
def generate():
    """Return a branded FilePortal carrier JPEG.
    POST form fields (optional):
      url        — the secret URL to embed later (not embedded here, just for logging)
      use_steghide — ignored; embedding is done client-side by steghide_ui.ps1
    """
    try:
        buf = _make_carrier_jpg(width=800, height=600)
        return send_file(
            buf,
            mimetype="image/jpeg",
            as_attachment=True,
            download_name="fileportal_carrier.jpg"
        )
    except Exception as e:
        logger.exception("Error in /generate")
        return jsonify({"error": str(e)}), 500


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=True)
