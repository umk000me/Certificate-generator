# AI-THON 1.0 — Certificate Generator v2
### © UMK · Amrutvahini College of Engineering, Sangamner · 2026

---

## 🚀 Quick Start (3 commands)

```bash
cd aithon_v2
pip install -r requirements.txt
python app.py
```
Open → **http://localhost:5000**

---

## 📁 Folder Structure

```
aithon_v2/
├── app.py                       ← Flask backend
├── requirements.txt             ← Python packages
├── README.md                    ← This file
├── google_credentials.json      ← [YOU ADD THIS] for Gmail (optional)
│
├── templates/
│   └── index.html               ← Web UI
│
├── static/
│   ├── css/style.css
│   └── js/app.js
│
├── fonts/                       ← Drop OpenSans-Bold.ttf here (optional)
├── uploads/                     ← Auto-created
└── generated/                   ← Auto-created · certificates saved here
```

---

## � Gmail Setup (Optional)

To enable email sending:

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Create a new project or select existing
3. Enable Gmail API
4. Create OAuth 2.0 credentials (Web application)
5. Download the JSON file and rename it to `google_credentials.json`
6. Place it in the `aithon_v2/` folder
7. Add your domain to authorized redirect URIs: `https://yourdomain.com/gmail/callback`

**⚠️ Important:** Never commit `google_credentials.json` or `token.json` to GitHub!

---

## �📊 Excel Format

| Name         | Email              |
|--------------|--------------------|
| Aarav Sharma | aarav@gmail.com    |
| Priya Patel  | priya@gmail.com    |

- Email column is **optional** — only needed for sending emails
- Supports `.xlsx`, `.xls`, `.csv`
- No row limit

---

## 🖼 How Certificate Generation Works

1. You upload the certificate template image
2. The app **automatically**:
   - Covers "Certificate of Achievement" → writes **"Certificate of Participation"**
   - Covers "For Securing ___ in Aithon 1.0" → writes **"For actively participating in Aithon 1.0"**
   - Places each participant's name on the underline, properly centered
3. Each certificate is saved as a PNG in `generated/`
4. Download all as ZIP with one click

### Adjusting Name Position
Use the **Preview tab → X/Y sliders** to fine-tune where the name appears.
The same offset is used for all certificates.

---

## 📧 Gmail API Setup (FREE email sending)

**Why Gmail API and not SMTP?**
- No SMTP host/port configuration
- No app passwords needed
- More secure (OAuth2 token)
- Free: 500 emails/day with personal Gmail, 2000/day with Google Workspace

### Step-by-Step

**Step 1:** Go to [https://console.cloud.google.com](https://console.cloud.google.com)
- Sign in with your Google account
- Click "Create Project" → give it any name → Create

**Step 2:** Enable Gmail API
- Left menu → "APIs & Services" → "Library"
- Search "Gmail API" → Click it → Click "Enable"

**Step 3:** Configure OAuth Consent Screen
- Left menu → "APIs & Services" → "OAuth consent screen"
- Choose "External" → Fill in App Name (e.g. "Certificate Generator") → Save

**Step 4:** Create Credentials
- Left menu → "APIs & Services" → "Credentials"
- Click "+ Create Credentials" → "OAuth 2.0 Client IDs"
- Application type: **Desktop app**
- Name: anything → Click "Create"
- Click "Download JSON" → save the file

**Step 5:** Place credentials file
- Rename the downloaded file to exactly: `google_credentials.json`
- Copy it into the `aithon_v2/` folder (same level as `app.py`)

**Step 6:** Connect Gmail in the app
- Run `python app.py`
- Go to the **Gmail tab** in the web interface
- Click "Connect Gmail Account"
- A browser window opens → Sign in → Allow access
- Done! Gmail is now connected.

**Step 7:** Send certificates
- Go to **Generate tab**
- Click "Generate + Email All"

---

## 🔤 Better Font Quality (Optional)

For a more professional certificate font:
1. Download **Open Sans Bold** from [https://fonts.google.com/specimen/Open+Sans](https://fonts.google.com/specimen/Open+Sans)
2. Extract and copy `OpenSans-Bold.ttf` to the `fonts/` folder
3. Restart the app — it will auto-detect the font

---

## ⚙ Troubleshooting

| Problem | Solution |
|---------|----------|
| `ModuleNotFoundError` | Run `pip install -r requirements.txt` |
| Name position is off | Use X/Y sliders in Preview tab |
| Gmail "not installed" | Uncomment the 3 google lines in requirements.txt and reinstall |
| Gmail auth error | Delete `token.json` and reconnect via Gmail tab |
| Port in use | Change `port=5000` to `port=5001` in `app.py` |
| Template not showing | Try PNG format instead of JPG |

---

## 💡 Tips

- Always **preview** one certificate before generating all 50+
- Clear `generated/` folder manually to start fresh
- Gmail OAuth token (`token.json`) is saved locally — safe to share the rest of the code
- For 100+ participants, be patient — generation takes ~1-2 sec per certificate

---

*AI-THON 1.0 · Dept. of AI & Data Science · AVCOE Sangamner*
*© UMK · All Rights Reserved · 2026*
