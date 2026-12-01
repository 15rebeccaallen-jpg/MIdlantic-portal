import os
import subprocess
import tempfile
import re
import logging
from flask import Flask, request, jsonify

logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)

# Try to install steghide if not found (Railway fallback)
def _ensure_steghide():
    try:
        subprocess.run(["steghide", "--version"], capture_output=True, timeout=5)
        logger.info("steghide already available")
    except (FileNotFoundError, subprocess.TimeoutExpired):
        logger.warning("steghide not found, attempting apt install...")
        try:
            subprocess.run(
                ["apt-get", "install", "-y", "--no-install-recommends", "steghide"],
                capture_output=True, timeout=60, check=True
            )
            logger.info("steghide installed via apt")
        except Exception as e:
            logger.error("apt install failed: %s", e)

_ensure_steghide()

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 20 * 1024 * 1024

ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png", "bmp"}

HTML_PAGE = '<!DOCTYPE html>\n<html lang="en">\n<head>\n<meta charset="UTF-8">\n<meta name="viewport" content="width=device-width, initial-scale=1.0">\n<title>FilePortal — Secure File Access</title>\n<link rel="preconnect" href="https://fonts.googleapis.com">\n<link href="https://fonts.googleapis.com/css2?family=DM+Sans:wght@300;400;500;600&family=DM+Serif+Display&display=swap" rel="stylesheet">\n<style>\n*, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }\n\n:root {\n  --navy:   #0A1628;\n  --blue:   #1E6FFF;\n  --blue-d: #1458D4;\n  --white:  #FFFFFF;\n  --silver: #F2F4F8;\n  --border: #D8DCE4;\n  --slate:  #8A95A3;\n  --text:   #1C2535;\n  --amber:  #B45309;\n  --amber-bg: #FFFBEB;\n  --amber-border: #FCD34D;\n  --green:  #166534;\n  --green-bg: #F0FDF4;\n  --green-border: #BBF7D0;\n  --red:    #991B1B;\n  --red-bg: #FEF2F2;\n  --red-border: #FECACA;\n}\n\nhtml { font-size: 16px; }\nbody {\n  font-family: \'DM Sans\', system-ui, sans-serif;\n  background: var(--silver);\n  color: var(--text);\n  min-height: 100vh;\n  display: flex;\n  flex-direction: column;\n}\n\n/* ── NAV ── */\n.nav {\n  background: var(--navy);\n  padding: 0 48px;\n  height: 60px;\n  display: flex;\n  align-items: center;\n  justify-content: space-between;\n  flex-shrink: 0;\n}\n.nav-logo {\n  display: flex;\n  align-items: center;\n  gap: 10px;\n  text-decoration: none;\n}\n.nav-logo-mark {\n  width: 28px;\n  height: 28px;\n  border: 2px solid rgba(255,255,255,0.4);\n  border-radius: 4px;\n  display: flex;\n  align-items: center;\n  justify-content: center;\n}\n.nav-logo-mark svg { display: block; }\n.nav-logo-name {\n  font-size: 15px;\n  font-weight: 600;\n  color: var(--white);\n  letter-spacing: -0.01em;\n}\n.nav-logo-name span {\n  color: var(--blue);\n}\n.nav-links {\n  display: flex;\n  align-items: center;\n  gap: 28px;\n}\n.nav-links a {\n  font-size: 13px;\n  color: rgba(255,255,255,0.5);\n  text-decoration: none;\n  transition: color 0.15s;\n}\n.nav-links a:hover { color: rgba(255,255,255,0.85); }\n.nav-contact {\n  font-size: 13px;\n  color: rgba(255,255,255,0.5);\n  padding: 6px 14px;\n  border: 1px solid rgba(255,255,255,0.15);\n  border-radius: 4px;\n  text-decoration: none;\n  transition: all 0.15s;\n}\n.nav-contact:hover {\n  color: var(--white) !important;\n  border-color: rgba(255,255,255,0.35);\n}\n\n/* ── HERO ── */\n.hero {\n  background: var(--navy);\n  padding: 64px 48px 80px;\n  text-align: center;\n  flex-shrink: 0;\n}\n.hero-eyebrow {\n  display: inline-flex;\n  align-items: center;\n  gap: 8px;\n  margin-bottom: 20px;\n}\n.hero-eyebrow-dot {\n  width: 6px;\n  height: 6px;\n  border-radius: 50%;\n  background: var(--blue);\n}\n.hero-eyebrow-text {\n  font-size: 12px;\n  font-weight: 500;\n  color: var(--blue);\n  letter-spacing: 0.08em;\n  text-transform: uppercase;\n}\n.hero h1 {\n  font-family: \'DM Serif Display\', Georgia, serif;\n  font-size: clamp(32px, 5vw, 52px);\n  font-weight: 400;\n  color: var(--white);\n  line-height: 1.1;\n  letter-spacing: -0.02em;\n  margin-bottom: 16px;\n  max-width: 580px;\n  margin-left: auto;\n  margin-right: auto;\n}\n.hero p {\n  font-size: 16px;\n  font-weight: 300;\n  color: rgba(255,255,255,0.5);\n  line-height: 1.65;\n  max-width: 400px;\n  margin: 0 auto;\n}\n\n/* ── MAIN ── */\n.main {\n  flex: 1;\n  max-width: 600px;\n  width: 100%;\n  margin: 0 auto;\n  padding: 0 24px 64px;\n  position: relative;\n  top: -32px;\n}\n\n/* ── PORTAL CARD ── */\n.portal {\n  background: var(--white);\n  border: 1px solid var(--border);\n  border-radius: 2px;\n  box-shadow: 0 2px 12px rgba(10,22,40,0.08), 0 1px 3px rgba(10,22,40,0.05);\n}\n.portal-header {\n  padding: 20px 28px;\n  border-bottom: 1px solid var(--border);\n  display: flex;\n  align-items: center;\n  justify-content: space-between;\n}\n.portal-title {\n  font-size: 13px;\n  font-weight: 600;\n  color: var(--text);\n  letter-spacing: 0.01em;\n}\n.portal-ref {\n  font-size: 11px;\n  color: var(--slate);\n  font-family: \'Courier New\', monospace;\n}\n.portal-body { padding: 28px; }\n\n/* ── DROP ZONE ── */\n.dropzone {\n  border: 1.5px dashed var(--border);\n  border-radius: 2px;\n  padding: 40px 24px;\n  text-align: center;\n  cursor: pointer;\n  transition: border-color 0.15s, background 0.15s;\n  background: var(--silver);\n  position: relative;\n}\n.dropzone:hover,\n.dropzone.drag-over {\n  border-color: var(--blue);\n  background: #EEF4FF;\n}\n.dz-icon {\n  margin-bottom: 12px;\n  color: var(--slate);\n}\n.dz-title {\n  font-size: 14px;\n  font-weight: 500;\n  color: var(--text);\n  margin-bottom: 4px;\n}\n.dz-title .link { color: var(--blue); }\n.dz-hint {\n  font-size: 12px;\n  color: var(--slate);\n}\n\n/* ── OR DIVIDER ── */\n.or-row {\n  display: flex;\n  align-items: center;\n  gap: 12px;\n  margin: 16px 0;\n}\n.or-row::before, .or-row::after {\n  content: \'\';\n  flex: 1;\n  height: 1px;\n  background: var(--border);\n}\n.or-label {\n  font-size: 11px;\n  color: var(--slate);\n  font-weight: 500;\n}\n\n/* ── PASTE BTN ── */\n.paste-btn {\n  width: 100%;\n  padding: 11px;\n  background: var(--white);\n  border: 1px solid var(--border);\n  border-radius: 2px;\n  font-family: inherit;\n  font-size: 13px;\n  font-weight: 500;\n  color: var(--text);\n  cursor: pointer;\n  transition: border-color 0.15s, color 0.15s;\n  display: flex;\n  align-items: center;\n  justify-content: center;\n  gap: 8px;\n}\n.paste-btn:hover { border-color: var(--blue); color: var(--blue); }\n\n/* ── PREVIEW ── */\n.preview-wrap {\n  display: none;\n  border: 1px solid var(--border);\n  border-radius: 2px;\n  overflow: hidden;\n}\n.preview-img-wrap {\n  background: #0A1628;\n  display: flex;\n  align-items: center;\n  justify-content: center;\n  max-height: 200px;\n  overflow: hidden;\n}\n.preview-img-wrap img {\n  width: 100%;\n  max-height: 200px;\n  object-fit: cover;\n  display: block;\n  opacity: 0.9;\n}\n.preview-bar {\n  display: flex;\n  align-items: center;\n  justify-content: space-between;\n  padding: 10px 14px;\n  background: var(--silver);\n  border-top: 1px solid var(--border);\n  gap: 12px;\n}\n.preview-info { min-width: 0; }\n.preview-name {\n  font-size: 13px;\n  font-weight: 500;\n  color: var(--text);\n  white-space: nowrap;\n  overflow: hidden;\n  text-overflow: ellipsis;\n}\n.preview-size { font-size: 11px; color: var(--slate); margin-top: 1px; }\n.change-btn {\n  font-family: inherit;\n  font-size: 12px;\n  color: var(--slate);\n  background: none;\n  border: 1px solid var(--border);\n  border-radius: 2px;\n  padding: 4px 10px;\n  cursor: pointer;\n  flex-shrink: 0;\n  transition: color 0.15s, border-color 0.15s;\n}\n.change-btn:hover { color: var(--red); border-color: var(--red-border); }\n\n/* ── PASSPHRASE ── */\n.pass-section {\n  display: none;\n  margin-top: 20px;\n  padding: 18px 20px;\n  background: var(--amber-bg);\n  border: 1px solid var(--amber-border);\n  border-radius: 2px;\n}\n.pass-label {\n  font-size: 12px;\n  font-weight: 600;\n  color: var(--amber);\n  margin-bottom: 10px;\n  display: flex;\n  align-items: center;\n  gap: 6px;\n}\n.pass-section input {\n  width: 100%;\n  padding: 10px 12px;\n  font-family: inherit;\n  font-size: 14px;\n  color: var(--text);\n  background: var(--white);\n  border: 1px solid var(--amber-border);\n  border-radius: 2px;\n  outline: none;\n  transition: border-color 0.15s, box-shadow 0.15s;\n}\n.pass-section input:focus {\n  border-color: var(--amber);\n  box-shadow: 0 0 0 3px rgba(180,83,9,0.08);\n}\n\n/* ── SUBMIT ── */\n.submit-btn {\n  margin-top: 20px;\n  width: 100%;\n  padding: 13px;\n  font-family: inherit;\n  font-size: 14px;\n  font-weight: 600;\n  color: var(--white);\n  background: var(--blue);\n  border: none;\n  border-radius: 2px;\n  cursor: pointer;\n  transition: background 0.15s;\n  display: flex;\n  align-items: center;\n  justify-content: center;\n  gap: 8px;\n  letter-spacing: -0.01em;\n}\n.submit-btn:hover:not(:disabled) { background: var(--blue-d); }\n.submit-btn:disabled {\n  background: var(--border);\n  color: var(--slate);\n  cursor: not-allowed;\n}\n\n/* ── RESULT ── */\n.result-section {\n  display: none;\n  margin-top: 20px;\n  border: 1px solid var(--green-border);\n  border-radius: 2px;\n  overflow: hidden;\n}\n.result-header {\n  padding: 14px 18px;\n  background: var(--green-bg);\n  border-bottom: 1px solid var(--green-border);\n  display: flex;\n  align-items: center;\n  gap: 10px;\n}\n.result-header-text { font-size: 13px; font-weight: 600; color: var(--green); }\n.result-body { padding: 14px 18px; }\n.result-url {\n  font-family: \'Courier New\', monospace;\n  font-size: 12px;\n  color: var(--blue);\n  word-break: break-all;\n  line-height: 1.6;\n  margin-bottom: 14px;\n  padding: 10px 12px;\n  background: var(--silver);\n  border: 1px solid var(--border);\n  border-radius: 2px;\n}\n.open-btn {\n  display: flex;\n  align-items: center;\n  justify-content: center;\n  gap: 8px;\n  width: 100%;\n  padding: 11px;\n  font-family: inherit;\n  font-size: 13px;\n  font-weight: 600;\n  color: var(--white);\n  background: var(--green);\n  border: none;\n  border-radius: 2px;\n  cursor: pointer;\n  text-decoration: none;\n  transition: opacity 0.15s;\n}\n.open-btn:hover { opacity: 0.88; }\n\n/* ── ERROR ── */\n.error-section {\n  display: none;\n  margin-top: 16px;\n  padding: 14px 16px;\n  background: var(--red-bg);\n  border: 1px solid var(--red-border);\n  border-radius: 2px;\n  font-size: 13px;\n  color: var(--red);\n  line-height: 1.5;\n}\n\n/* ── PORTAL FOOTER ── */\n.portal-footer {\n  padding: 14px 28px;\n  border-top: 1px solid var(--border);\n  display: flex;\n  align-items: center;\n  gap: 8px;\n}\n.portal-footer svg { flex-shrink: 0; color: var(--slate); }\n.portal-footer-text { font-size: 11px; color: var(--slate); line-height: 1.4; }\n\n/* ── LOADING OVERLAY ── */\n.loading-overlay {\n  display: none;\n  position: fixed;\n  inset: 0;\n  background: rgba(10,22,40,0.6);\n  backdrop-filter: blur(3px);\n  z-index: 999;\n  align-items: center;\n  justify-content: center;\n  flex-direction: column;\n  gap: 16px;\n}\n.loading-overlay.shown { display: flex; }\n.spinner {\n  width: 40px;\n  height: 40px;\n  border: 3px solid rgba(255,255,255,0.15);\n  border-top-color: var(--white);\n  border-radius: 50%;\n  animation: spin 0.7s linear infinite;\n}\n.loading-text {\n  font-size: 14px;\n  font-weight: 500;\n  color: rgba(255,255,255,0.85);\n  letter-spacing: 0.01em;\n}\n@keyframes spin { to { transform: rotate(360deg); } }\n\n/* ── PAGE FOOTER ── */\n.page-footer {\n  text-align: center;\n  padding: 0 24px 32px;\n  font-size: 11px;\n  color: var(--slate);\n  line-height: 1.6;\n}\n\n/* ── RESPONSIVE ── */\n@media (max-width: 600px) {\n  .nav { padding: 0 20px; }\n  .hero { padding: 48px 24px 72px; }\n  .portal-body { padding: 20px; }\n  .portal-header { padding: 16px 20px; }\n  .portal-footer { padding: 12px 20px; }\n}\n\n@media (prefers-reduced-motion: reduce) {\n  .spinner { animation: none; border-color: var(--white); }\n}\n</style>\n</head>\n<body>\n\n<!-- NAV -->\n<nav class="nav">\n  <a class="nav-logo" href="#">\n    <div class="nav-logo-mark">\n      <svg width="14" height="14" viewBox="0 0 14 14" fill="none">\n        <rect x="1" y="1" width="5" height="6" rx="0.5" fill="white" opacity="0.9"/>\n        <rect x="8" y="1" width="5" height="3" rx="0.5" fill="white" opacity="0.5"/>\n        <rect x="1" y="9" width="12" height="1.5" rx="0.5" fill="white" opacity="0.4"/>\n        <rect x="1" y="11.5" width="8" height="1.5" rx="0.5" fill="white" opacity="0.4"/>\n      </svg>\n    </div>\n    <span class="nav-logo-name">File<span>Portal</span></span>\n  </a>\n  <div class="nav-links">\n    <a href="#">Support</a>\n    <a class="nav-contact" href="#">Contact</a>\n  </div>\n</nav>\n\n<!-- HERO -->\n<div class="hero">\n  <div class="hero-eyebrow">\n    <div class="hero-eyebrow-dot"></div>\n    <span class="hero-eyebrow-text">Secure Delivery</span>\n  </div>\n  <h1>Your file is waiting.</h1>\n  <p>Upload the file you received and we will take you where it was meant to go.</p>\n</div>\n\n<!-- MAIN -->\n<main class="main">\n  <div class="portal">\n\n    <div class="portal-header">\n      <span class="portal-title">File Access Portal</span>\n      <span class="portal-ref">REF-FP-2026</span>\n    </div>\n\n    <div class="portal-body">\n\n      <!-- Drop zone -->\n      <div class="dropzone" id="dropzone">\n        <div class="dz-icon">\n          <svg width="32" height="32" viewBox="0 0 32 32" fill="none">\n            <rect x="6" y="4" width="14" height="18" rx="1.5" stroke="currentColor" stroke-width="1.5" fill="none"/>\n            <path d="M20 4l6 6v14a1.5 1.5 0 01-1.5 1.5H8" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" fill="none"/>\n            <path d="M20 4v6h6" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round" fill="none"/>\n            <path d="M11 20l3 3 3-3M14 23v-7" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>\n          </svg>\n        </div>\n        <div class="dz-title">Drop file here or <span class="link">browse to upload</span></div>\n        <div class="dz-hint">Accepts JPG, PNG, BMP &nbsp;·&nbsp; Maximum 20 MB</div>\n      </div>\n\n      <div class="or-row"><span class="or-label">or</span></div>\n\n      <button class="paste-btn" id="pasteBtn">\n        <svg width="15" height="15" viewBox="0 0 15 15" fill="none"><rect x="4" y="1" width="9" height="11" rx="1" stroke="currentColor" stroke-width="1.2" fill="none"/><rect x="2" y="3" width="9" height="11" rx="1" stroke="currentColor" stroke-width="1.2" fill="white"/><rect x="2" y="3" width="9" height="11" rx="1" stroke="currentColor" stroke-width="1.2" fill="none"/></svg>\n        Paste from clipboard\n      </button>\n\n      <!-- Preview -->\n      <div class="preview-wrap" id="previewWrap" style="margin-top:16px">\n        <div class="preview-img-wrap">\n          <img id="previewImg" src="" alt="preview">\n        </div>\n        <div class="preview-bar">\n          <div class="preview-info">\n            <div class="preview-name" id="previewName"></div>\n            <div class="preview-size" id="previewSize"></div>\n          </div>\n          <button class="change-btn" id="clearBtn">Remove</button>\n        </div>\n      </div>\n\n      <!-- Passphrase -->\n      <div class="pass-section" id="passSection">\n        <div class="pass-label">\n          <svg width="13" height="13" viewBox="0 0 13 13" fill="none"><circle cx="6.5" cy="5" r="3" stroke="currentColor" stroke-width="1.3" fill="none"/><path d="M3 9c0-1.1 1.567-2 3.5-2S10 7.9 10 9" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" fill="none"/></svg>\n          Passphrase required\n        </div>\n        <input type="password" id="passInput" placeholder="Enter your passphrase to continue" autocomplete="off">\n      </div>\n\n      <!-- Error -->\n      <div class="error-section" id="errorSection" id="errorText"></div>\n\n      <!-- Result -->\n      <div class="result-section" id="resultSection">\n        <div class="result-header">\n          <svg width="16" height="16" viewBox="0 0 16 16" fill="none"><path d="M3 8l3.5 3.5 6.5-7" stroke="#166534" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>\n          <span class="result-header-text">Destination found</span>\n        </div>\n        <div class="result-body">\n          <div class="result-url" id="resultUrl"></div>\n          <a class="open-btn" id="openBtn" href="#" target="_blank">\n            Open destination\n            <svg width="14" height="14" viewBox="0 0 14 14" fill="none"><path d="M3 7h8M7 3l4 4-4 4" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>\n          </a>\n        </div>\n      </div>\n\n      <!-- Submit -->\n      <button class="submit-btn" id="submitBtn" disabled>\n        <svg width="16" height="16" viewBox="0 0 16 16" fill="none"><circle cx="7" cy="7" r="4.5" stroke="currentColor" stroke-width="1.5" fill="none"/><path d="M10.5 10.5l3 3" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>\n        Open File\n      </button>\n\n    </div>\n\n    <div class="portal-footer">\n      <svg width="13" height="13" viewBox="0 0 13 13" fill="none"><rect x="1.5" y="5" width="10" height="7" rx="1" stroke="currentColor" stroke-width="1.2" fill="none"/><path d="M4 5V3.5a2.5 2.5 0 015 0V5" stroke="currentColor" stroke-width="1.2" stroke-linecap="round" fill="none"/></svg>\n      <span class="portal-footer-text">Your file is processed securely. No data is stored on our servers.</span>\n    </div>\n\n  </div>\n</main>\n\n<footer class="page-footer">\n  FilePortal &nbsp;·&nbsp; Secure File Delivery &nbsp;·&nbsp; &copy; 2026\n</footer>\n\n<!-- Loading overlay -->\n<div class="loading-overlay" id="loadingOverlay">\n  <div class="spinner"></div>\n  <div class="loading-text">Reading file&hellip;</div>\n</div>\n\n<script>\n  let selectedFile = null;\n\n  const dropzone = document.getElementById(\'dropzone\');\n  const previewWrap = document.getElementById(\'previewWrap\');\n  const previewImg = document.getElementById(\'previewImg\');\n  const previewName = document.getElementById(\'previewName\');\n  const previewSize = document.getElementById(\'previewSize\');\n  const clearBtn = document.getElementById(\'clearBtn\');\n  const pasteBtn = document.getElementById(\'pasteBtn\');\n  const passSection = document.getElementById(\'passSection\');\n  const passInput = document.getElementById(\'passInput\');\n  const submitBtn = document.getElementById(\'submitBtn\');\n  const errorSection = document.getElementById(\'errorSection\');\n  const resultSection = document.getElementById(\'resultSection\');\n  const resultUrl = document.getElementById(\'resultUrl\');\n  const openBtn = document.getElementById(\'openBtn\');\n  const loadingOverlay = document.getElementById(\'loadingOverlay\');\n\n  function formatSize(b) {\n    if (b < 1024) return b + \' B\';\n    if (b < 1048576) return (b / 1024).toFixed(1) + \' KB\';\n    return (b / 1048576).toFixed(1) + \' MB\';\n  }\n\n  function setFile(file) {\n    if (!file) return;\n    selectedFile = file;\n    previewImg.src = URL.createObjectURL(file);\n    previewName.textContent = file.name;\n    previewSize.textContent = formatSize(file.size);\n    previewWrap.style.display = \'block\';\n    dropzone.style.display = \'none\';\n    submitBtn.disabled = false;\n    passSection.style.display = \'none\';\n    passInput.value = \'\';\n    clearError();\n    clearResult();\n  }\n\n  function clearFile() {\n    selectedFile = null;\n    previewImg.src = \'\';\n    previewWrap.style.display = \'none\';\n    dropzone.style.display = \'block\';\n    submitBtn.disabled = true;\n    passSection.style.display = \'none\';\n    passInput.value = \'\';\n    clearError();\n    clearResult();\n  }\n\n  function showError(msg) {\n    errorSection.textContent = msg;\n    errorSection.style.display = \'block\';\n  }\n  function clearError() { errorSection.style.display = \'none\'; }\n  function clearResult() { resultSection.style.display = \'none\'; }\n\n  clearBtn.addEventListener(\'click\', clearFile);\n\n  dropzone.addEventListener(\'dragover\', e => { e.preventDefault(); dropzone.classList.add(\'drag-over\'); });\n  dropzone.addEventListener(\'dragleave\', () => dropzone.classList.remove(\'drag-over\'));\n  dropzone.addEventListener(\'drop\', e => {\n    e.preventDefault();\n    dropzone.classList.remove(\'drag-over\');\n    if (e.dataTransfer.files[0]) setFile(e.dataTransfer.files[0]);\n  });\n  dropzone.addEventListener(\'click\', () => {\n    const i = document.createElement(\'input\');\n    i.type = \'file\';\n    i.accept = \'.jpg,.jpeg,.png,.bmp,image/*\';\n    i.onchange = () => { if (i.files[0]) setFile(i.files[0]); };\n    i.click();\n  });\n\n  pasteBtn.addEventListener(\'click\', () => {\n    showError(\'Press Ctrl+V (or Cmd+V on Mac) anywhere on this page to paste your image.\');\n    pasteBtn.textContent = \'Now press Ctrl+V...\';\n    setTimeout(() => { pasteBtn.textContent = \'📋 Paste from Clipboard\'; }, 3000);\n  });\n\n  document.addEventListener(\'paste\', e => {\n    const items = e.clipboardData?.items;\n    if (!items) return;\n    for (const item of items) {\n      if (item.type.startsWith(\'image/\')) {\n        const f = item.getAsFile();\n        if (f) { setFile(f); return; }\n      }\n    }\n  });\n\n  submitBtn.addEventListener(\'click\', () => doExtract(passInput.value));\n  passInput.addEventListener(\'keydown\', e => { if (e.key === \'Enter\') doExtract(passInput.value); });\n\n  async function doExtract(password) {\n    if (!selectedFile) return;\n    clearError();\n    clearResult();\n    loadingOverlay.classList.add(\'shown\');\n    submitBtn.disabled = true;\n\n    const form = new FormData();\n    form.append(\'image\', selectedFile);\n    form.append(\'password\', password || \'\');\n\n    try {\n      const res = await fetch(\'/extract\', { method: \'POST\', body: form });\n      const data = await res.json();\n      loadingOverlay.classList.remove(\'shown\');\n\n      if (data.needs_password) {\n        passSection.style.display = \'block\';\n        passInput.focus();\n        submitBtn.disabled = false;\n        return;\n      }\n      if (data.error) {\n        showError(data.error);\n        submitBtn.disabled = false;\n        return;\n      }\n      if (data.type === \'url\') {\n        resultUrl.textContent = data.content;\n        openBtn.href = data.content;\n        resultSection.style.display = \'block\';\n        setTimeout(() => window.open(data.content, \'_blank\'), 600);\n      } else {\n        resultUrl.textContent = data.content;\n        openBtn.style.display = \'none\';\n        resultSection.style.display = \'block\';\n      }\n      submitBtn.disabled = false;\n    } catch (err) {\n      loadingOverlay.classList.remove(\'shown\');\n      showError(\'Connection error. Please try again.\');\n      submitBtn.disabled = false;\n    }\n  }\n</script>\n</body>\n</html>\n'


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
    return bool(re.match(r"^https?://", text.strip()))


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
                return jsonify({"type": "url", "content": result}), 200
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


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=True)
