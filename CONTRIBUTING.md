# Contributing to PT Tabbed Device Manager (PT-Tabs)

Thank you for considering contributing to PT-Tabs! Community contributions help make this tool better for networking students, educators, and engineers worldwide.

---

## 🛠️ Development Setup

1. **Fork and Clone the Repository:**
   ```powershell
   git clone https://github.com/furrkanyasar/pt-tab-manager.git
   cd pt-tab-manager
   ```

2. **Create a Virtual Environment:**
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

3. **Install Dependencies:**
   ```powershell
   pip install -r requirements.txt
   ```

4. **Run the Application in Development Mode:**
   ```powershell
   python main.py
   ```

---

## 🧪 Running Tests

Before submitting any pull request, ensure the entire test suite passes:

```powershell
python -m unittest discover -s tests -p "test_*.py" -v
```

To run a specific test module:
```powershell
python -m unittest tests.test_settings -v
python -m unittest tests.test_filters_and_hostname -v
python -m unittest tests.test_window_manager -v
python -m unittest tests.test_lifecycle_and_focus -v
```

---

## 📝 Coding Guidelines

- **Windows & 64-Bit `ctypes` Safety:** Never mutate shared `ctypes.windll.*` prototypes globally. Use module-private `ctypes.WinDLL(..., use_last_error=True)` instances with explicit `argtypes` and `restype` declarations.
- **Non-Blocking Win32 Messaging:** Never send blocking cross-process `SendMessage` calls to Packet Tracer windows; always guard with `is_hung_window()` and use `SendMessageTimeoutW` with `SMTO_ABORTIFHUNG`.
- **Resource Management:** Never perform tight polling loops without PID caching or sleeps. Keep idle CPU usage near 0%.
- **Internationalization (i18n):** Never hardcode user-facing strings in `app.py`, `tab_container.py`, or other modules. Add keys to both `LANG_TR` and `LANG_EN` in `i18n.py` and access them via `tr("key_name")`.
- **Formatting:** Follow PEP 8 conventions and use type annotations where helpful.
- **Security:** Do not install OS-wide low-level keyboard/mouse hooks (`WH_KEYBOARD_LL`, `WH_MOUSE_LL`) or add outbound network telemetry.

---

## 📬 Submitting a Pull Request

1. Create a feature branch (`git checkout -b feature/my-improvement`).
2. Commit your changes with clear, descriptive commit messages.
3. Verify all unit tests pass on Windows.
4. Open a Pull Request on GitHub describing what your PR changes and why.
