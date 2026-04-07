"""
AI-THON 1.0 — Certificate Generator v2
Flask backend  |  © UMK 2026
Gmail OAuth2 — fully manual flow (no PKCE issues)
"""

import os, io, json, zipfile, base64, re, secrets, time
import urllib.parse
from email.mime.multipart import MIMEMultipart
from email.mime.text      import MIMEText
from email.mime.base      import MIMEBase
from email                import encoders

import requests as http
import pandas as pd
from PIL import Image, ImageDraw, ImageFont
from flask import (Flask, request, jsonify, send_file,
                   render_template, send_from_directory, redirect)
from werkzeug.utils import secure_filename

PDF_SUPPORT = None
try:
    import fitz
    PDF_SUPPORT = 'fitz'
except ImportError:
    try:
        from pdf2image import convert_from_bytes
        PDF_SUPPORT = 'pdf2image'
    except ImportError:
        PDF_SUPPORT = None

# ── Gmail (optional) ──────────────────────────────
try:
    from google.oauth2.credentials      import Credentials
    from google.auth.transport.requests import Request as GRequest
    from googleapiclient.discovery      import build
    GMAIL_AVAILABLE = True
except ImportError:
    GMAIL_AVAILABLE = False

# ── App config ────────────────────────────────────
app = Flask(__name__)
app.secret_key = 'aithon2026-umk-secret'

BASE_DIR      = os.path.dirname(os.path.abspath(__file__))
UPLOAD_DIR    = os.path.join(BASE_DIR, 'uploads')
GENERATED_DIR = os.path.join(BASE_DIR, 'generated')
FONT_DIR      = os.path.join(BASE_DIR, 'fonts')
CREDS_FILE    = os.path.join(BASE_DIR, 'google_credentials.json')
TOKEN_FILE    = os.path.join(BASE_DIR, 'token.json')
STATE_FILE    = os.path.join(UPLOAD_DIR, '_oauth_state.json')
TEMPLATE_PATH = os.path.join(UPLOAD_DIR, 'certificate_template.png')

GMAIL_SCOPES     = ['https://www.googleapis.com/auth/gmail.send']
GOOGLE_AUTH_URL  = 'https://accounts.google.com/o/oauth2/v2/auth'
GOOGLE_TOKEN_URL = 'https://oauth2.googleapis.com/token'
REDIRECT_URI     = os.environ.get('REDIRECT_URI', 'http://localhost:5000/gmail/callback')

for d in [UPLOAD_DIR, GENERATED_DIR, FONT_DIR]:
    os.makedirs(d, exist_ok=True)


# ══════════════════════════════════════════════════
# Font helpers
# ══════════════════════════════════════════════════
def get_font(size, bold=False):
    candidates = (
        [
            os.path.join(FONT_DIR, 'OpenSans-Bold.ttf'),
            'C:/Windows/Fonts/arialbd.ttf',
            'C:/Windows/Fonts/calibrib.ttf',
            'C:/Windows/Fonts/verdanab.ttf',
            '/usr/share/fonts/truetype/crosextra/Caladea-Bold.ttf',
            '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',
        ] if bold else [
            os.path.join(FONT_DIR, 'OpenSans-Regular.ttf'),
            'C:/Windows/Fonts/arial.ttf',
            'C:/Windows/Fonts/calibri.ttf',
            'C:/Windows/Fonts/verdana.ttf',
            '/usr/share/fonts/truetype/crosextra/Caladea-Regular.ttf',
            '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',
        ]
    )
    for p in candidates:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                continue
    try:
        return ImageFont.load_default(size=size)
    except Exception:
        return ImageFont.load_default()


def get_title_font(size):
    """Get font for certificate title text."""
    candidates = [
        os.path.join(FONT_DIR, 'OpenSans-Bold.ttf'),
        'C:/Windows/Fonts/arialbd.ttf',
        'C:/Windows/Fonts/calibrib.ttf',
        'C:/Windows/Fonts/verdanab.ttf',
        '/usr/share/fonts/truetype/crosextra/Caladea-Bold.ttf',
        '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',
    ]
    for p in candidates:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                continue
    try:
        return ImageFont.load_default(size=size)
    except Exception:
        return ImageFont.load_default()


# ══════════════════════════════════════════════════
# Certificate auto-detection helpers
# ══════════════════════════════════════════════════
def detect_underline(arr, W, H):
    """
    Find the Mr./Miss name underline.

    From pixel analysis of the template:
    - "Mr. / Miss" text is at y≈406 (53% of H) in the LEFT zone
    - The underline is on the SAME row as "Mr. / Miss" but in the RIGHT zone (x=22%-88%)
    - It is a dark horizontal line at y≈406

    Strategy:
      1. Scan LEFT zone (x=3%-25%) for the "Mr. / Miss" text row (y=42%-60%)
      2. On those rows, scan the RIGHT zone (x=22%-88%) for the densest
         dark horizontal segment — that is the name underline.
      3. Hard fallback: y=53%, x=22%-88%.
    """
    import numpy as np

    bg_bright = float(arr[int(H*0.28):int(H*0.40),
                          int(W*0.25):int(W*0.75)].mean())
    threshold = bg_bright * 0.60

    # ── Pass 1: find "Mr. / Miss" row in LEFT zone (x=3%-25%, y=42%-62%) ────
    left_x1, left_x2 = int(W * 0.03), int(W * 0.25)
    mr_rows = []
    for y in range(int(H * 0.42), int(H * 0.62)):
        if (arr[y, left_x1:left_x2].mean(axis=1) < threshold).sum() >= 4:
            mr_rows.append(y)

    if len(mr_rows) >= 2:
        # Search for underline within the Mr./Miss y-band
        search_ys = mr_rows[0]
        search_ye = min(H - 1, mr_rows[-1] + int(H * 0.03))
    else:
        search_ys = int(H * 0.44)
        search_ye = int(H * 0.60)

    # ── Pass 2: find densest dark row in RIGHT zone within that band ──────────
    ul_x1 = int(W * 0.22)
    ul_x2 = int(W * 0.88)

    best_y    = -1
    best_dark = 0

    for y in range(search_ys, search_ye):
        row_bright = arr[y, ul_x1:ul_x2].mean(axis=1)
        dark_px    = (row_bright < threshold).sum()
        if dark_px > best_dark:
            best_dark = dark_px
            best_y    = y

    # If no good underline found near Mr./Miss, search the bottom half for any horizontal line
    if best_y < 0 or best_dark < 30:
        search_ys = int(H * 0.50)
        search_ye = int(H * 0.90)
        for y in range(search_ys, search_ye):
            row_bright = arr[y, ul_x1:ul_x2].mean(axis=1)
            dark_px    = (row_bright < threshold).sum()
            if dark_px > best_dark:
                best_dark = dark_px
                best_y    = y

    if best_y < 0 or best_dark < 30:
        # No underline found: use a standard position in the bottom center
        fallback_y = int(H * 0.70)
        return fallback_y, int(W * 0.25), int(W * 0.75)

    # ── Refine x-extents ─────────────────────────────────────────────────────
    row  = arr[best_y, ul_x1:ul_x2]
    mask = row.mean(axis=1) < threshold
    idxs = np.where(mask)[0] + ul_x1
    if len(idxs) < 2:
        return best_y, ul_x1, ul_x2

    return best_y, int(idxs[0]), int(idxs[-1])

def detect_title_band(arr, W, H):
    import numpy as np
    B = (arr[:,:,2]>100)&(arr[:,:,0]<80)&(arr[:,:,1]<120)
    ss, se = int(H*.15), int(H*.42)
    by, bc = -1, 0
    for y in range(ss, se):
        c = B[y, int(W*.1):int(W*.9)].sum()
        if c > bc: bc=c; by=y
    if by<0: return int(H*.17), int(H*.38)
    t=by
    while t>ss and B[t, int(W*.1):int(W*.9)].sum()>5: t-=1
    b=by
    while b<se and B[b, int(W*.1):int(W*.9)].sum()>5: b+=1
    return max(0,t-10), min(H,b+20)

def detect_securing_band(arr, W, H, uy):
    import numpy as np
    B = (arr[:,:,2]>100)&(arr[:,:,0]<80)&(arr[:,:,1]<120)
    ss, se = uy+2, min(H, uy+int(H*.12))
    by, bc = -1, 0
    for y in range(ss, se):
        c = B[y, int(W*.2):int(W*.8)].sum()
        if c > bc: bc=c; by=y
    if by<0: return uy+5, uy+int(H*.07)
    return max(0,by-8), min(H,by+int(H*.05))

def sample_bg(arr, W, H):
    import numpy as np
    p = arr[int(H*.44):int(H*.47), int(W*.45):int(W*.55)]
    return tuple(int(v) for v in np.median(p.reshape(-1,3), axis=0))

def load_template_image(file_stream, filename):
    ext = filename.rsplit('.', 1)[-1].lower()
    if ext == 'pdf':
        if PDF_SUPPORT == 'fitz':
            data = file_stream.read()
            doc = fitz.open(stream=data, filetype='pdf')
            if doc.page_count < 1:
                raise ValueError('PDF contains no pages.')
            page = doc.load_page(0)
            mat = fitz.Matrix(2, 2)
            pix = page.get_pixmap(matrix=mat, alpha=False)
            img = Image.frombytes('RGB', [pix.width, pix.height], pix.samples)
            return img
        if PDF_SUPPORT == 'pdf2image':
            data = file_stream.read()
            pages = convert_from_bytes(data, dpi=200)
            if not pages:
                raise ValueError('PDF contains no renderable pages.')
            return pages[0].convert('RGB')
        raise RuntimeError(
            'PDF support requires pymupdf or pdf2image. Install one of them to upload PDF templates.'
        )
    img = Image.open(file_stream)
    return img.convert('RGB')

# ══════════════════════════════════════════════════
# Certificate generation
# ══════════════════════════════════════════════════


def detect_name_color(arr, W, H, uy, ulx, urx):
    """
    Auto-detect the correct text color for the participant name.

    Priority:
      1. Sample the underline pixels — the underline is always the same color
         as the body text on this template (navy blue).
      2. Fall back to scanning Mr./Miss text pixels in the left zone.
      3. Final fallback: dark navy (13, 71, 161).
    """
    import numpy as np

    bg = arr[int(H * 0.28):int(H * 0.38),
             int(W * 0.25):int(W * 0.75)].mean(axis=(0, 1))
    threshold = float(bg.mean()) * 0.58

    # ── Priority 1: underline pixel color ────────────────────────────────────
    ul_row  = arr[uy, ulx:urx]
    dark_px = ul_row[ul_row.mean(axis=1) < threshold]
    if len(dark_px) >= 10:
        color = tuple(int(v) for v in np.median(dark_px, axis=0))
        # Accept any non-white color
        if not (color[0] > 200 and color[1] > 200 and color[2] > 200):
            return color

    # ── Priority 2: Mr./Miss text pixels (left zone above underline) ─────────
    scan_top = max(0, uy - int(H * 0.20))
    pxs = []
    for y in range(scan_top, uy):
        row = arr[y, int(W * 0.03):int(W * 0.28)]
        for px in row:
            if float(px.mean()) < threshold:
                pxs.append(px)
    if len(pxs) >= 10:
        med = np.median(np.array(pxs), axis=0)
        color = tuple(int(v) for v in med)
        if not (color[0] > 200 and color[1] > 200 and color[2] > 200):
            return color

    # ── Fallback: black text for maximum compatibility ────────────────────────
    return (0, 0, 0)


def generate_certificate(name, x_off=0, y_off=0):
    """
    Place participant name on any certificate template.
    - detect_underline()   : finds the name line (any color, any template)
    - detect_name_color()  : reads body text color from the template
    - Lora Bold Italic font, auto-sized to underline width
    """
    import numpy as np
    if not os.path.exists(TEMPLATE_PATH):
        raise FileNotFoundError("Template not found — upload it first.")

    img  = Image.open(TEMPLATE_PATH).convert('RGB')
    arr  = np.array(img)
    draw = ImageDraw.Draw(img)
    W, H = img.size

    # ── Step 1.5: replace title text if needed ────────────────────────────────
    title_top, title_bottom = detect_title_band(arr, W, H)
    if title_bottom > title_top:
        # Set title to "Certificate of Participation"
        title_text = "Certificate of Participation"
        title_font_size = int(H * 0.04)
        title_font = get_title_font(title_font_size)
        bb = draw.textbbox((0, 0), title_text, font=title_font)
        tw = bb[2] - bb[0]
        th = bb[3] - bb[1]
        # If title is too wide, shrink font
        while tw > W * 0.8 and title_font_size > 20:
            title_font_size -= 2
            title_font = get_title_font(title_font_size)
            bb = draw.textbbox((0, 0), title_text, font=title_font)
            tw = bb[2] - bb[0]
            th = bb[3] - bb[1]
        # Draw white rectangle over title area
        draw.rectangle([int(W*0.1), title_top, int(W*0.9), title_bottom], fill=(255, 255, 255))
        # Draw new title centered
        tx = (W - tw) // 2
        ty = title_top + (title_bottom - title_top - th) // 2
        draw.text((tx, ty), title_text, font=title_font, fill=(0, 0, 0))

    # Update arr after drawing title
    arr = np.array(img)

    # ── Step 1: detect underline using the proper universal function ──────────
    uy, ulx, urx = detect_underline(arr, W, H)
    span = urx - ulx

    # ── Step 2: detect text color from the template body ─────────────────────
    text_color = detect_name_color(arr, W, H, uy, ulx, urx)

    # ── Step 3: pick font (Lora Italic preferred, Windows/Linux fallbacks) ────
    NAME_FONTS = [
        '/usr/share/fonts/truetype/google-fonts/Lora-Italic-Variable.ttf',
        os.path.join(FONT_DIR, 'Lora-BoldItalic.ttf'),
        os.path.join(FONT_DIR, 'GreatVibes-Regular.ttf'),
        os.path.join(FONT_DIR, 'PlayfairDisplay-BoldItalic.ttf'),
        'C:/Windows/Fonts/georgiab.ttf',
        'C:/Windows/Fonts/timesbd.ttf',
        'C:/Windows/Fonts/calibrib.ttf',
        '/usr/share/fonts/truetype/crosextra/Caladea-BoldItalic.ttf',
        '/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf',
    ]
    font_path = next((p for p in NAME_FONTS if os.path.exists(p)), None)

    # ── Step 4: measure "Mr. / Miss" pixel cap-height to match font size ────────
    # Find the LAST contiguous band of dark text rows in the left zone
    # just above the underline — that's the Mr./Miss text
    bg_bright   = float(arr[int(H*0.28):int(H*0.40), int(W*0.25):int(W*0.75)].mean())
    thresh      = bg_bright * 0.60
    lx1, lx2   = int(W * 0.03), int(W * 0.28)
    scan_top    = max(0, uy - int(H * 0.20))

    # Collect all dark rows in left zone from scan_top to uy
    dark_ys = [ry for ry in range(scan_top, uy)
               if (arr[ry, lx1:lx2].mean(axis=1) < thresh).sum() >= 8]

    # Find the last contiguous group (gap > 5 px resets the group)
    last_group = []
    if dark_ys:
        group = [dark_ys[0]]
        for ry in dark_ys[1:]:
            if ry - group[-1] <= 5:
                group.append(ry)
            else:
                group = [ry]
        last_group = group

    if len(last_group) >= 4:
        mr_px_h      = int(last_group[-1] - last_group[0])
        target_fsize = max(16, min(int(mr_px_h / 0.68), int(H * 0.042)))
    else:
        target_fsize = int(H * 0.032)

    # ── Step 5: load font — shrink only if name wider than underline ──────────
    MAX_W = int(span * 0.92)
    nf    = None
    for fsize in range(target_fsize, 14, -1):
        try:
            candidate = ImageFont.truetype(font_path, fsize) if font_path else get_font(fsize, bold=True)
        except Exception:
            candidate = get_font(fsize, bold=True)
        bb = draw.textbbox((0, 0), name, font=candidate)
        if (bb[2] - bb[0]) <= MAX_W:
            nf = candidate
            break
    if nf is None:
        try:
            nf = ImageFont.truetype(font_path, 16) if font_path else get_font(16, bold=True)
        except Exception:
            nf = get_font(16, bold=True)

    # ── Step 6: place name ON the underline, horizontally centred ─────────────
    bb  = draw.textbbox((0, 0), name, font=nf)
    nw  = bb[2] - bb[0]
    # Horizontal: centre across the full underline span and apply offset
    nx  = (ulx + urx - nw) // 2 + x_off
    # Allow negative offset to shift left properly while staying inside the image
    nx  = max(0, min(nx, W - nw))
    # Vertical: text baseline sits exactly ON the underline
    # textbbox returns (left, top, right, bottom) relative to draw origin
    # We want bb[3] (bottom of text) == uy  →  ny = uy - bb[3]
    ny  = uy - bb[3] + y_off
    ny  = max(int(H * 0.30), ny)

    draw.text((nx, ny), name, font=nf, fill=text_color)

    # ── Save ──────────────────────────────────────────────────────────────────
    safe = re.sub(r'[^A-Za-z0-9 _-]', '_', name).strip().replace(' ', '_')[:60]
    out  = os.path.join(GENERATED_DIR, f'{safe}.png')
    c = 1
    while os.path.exists(out):
        out = os.path.join(GENERATED_DIR, f'{safe}_{c}.png')
        c += 1
    img.save(out, 'PNG')
    return out


# ══════════════════════════════════════════════════
# Excel parser
# ══════════════════════════════════════════════════
def parse_excel(path):
    ext = path.rsplit('.',1)[-1].lower()
    df  = pd.read_csv(path) if ext=='csv' else pd.read_excel(path)
    df.columns = [c.strip().lower() for c in df.columns]
    if 'name' not in df.columns:
        raise ValueError("Missing 'Name' column.")
    has_email = 'email' in df.columns
    rows = []
    for _, r in df.iterrows():
        name = str(r.get('name','')).strip()
        if not name or name.lower()=='nan': continue
        email = ''
        if has_email:
            email = str(r.get('email','')).strip()
            if email.lower()=='nan': email=''
        rows.append({'name':name,'email':email})
    return rows


# ══════════════════════════════════════════════════
# Gmail helpers
# ══════════════════════════════════════════════════
def load_client_config():
    """Load client_id and client_secret from credentials file."""
    with open(CREDS_FILE) as f:
        data = json.load(f)
    cfg = data.get('installed') or data.get('web')
    if not cfg:
        raise ValueError("Invalid google_credentials.json format.")
    return cfg

def get_gmail_service():
    if not GMAIL_AVAILABLE:
        return None, 'Install: pip install google-auth google-api-python-client'
    if not os.path.exists(CREDS_FILE):
        return None, 'google_credentials.json not found.'
    if not os.path.exists(TOKEN_FILE):
        return None, 'Not signed in. Click Connect Gmail Account first.'

    creds = Credentials.from_authorized_user_file(TOKEN_FILE, GMAIL_SCOPES)
    if not creds.valid:
        if creds.expired and creds.refresh_token:
            creds.refresh(GRequest())
            with open(TOKEN_FILE,'w') as f: f.write(creds.to_json())
        else:
            return None, 'Token expired. Reconnect Gmail.'

    from google.auth.transport.requests import AuthorizedSession
    import socket
    socket.setdefaulttimeout(120)
    return build('gmail','v1',credentials=creds), None

def send_gmail(service, sender, to, name, cert_path):
    msg = MIMEMultipart()
    msg['To']      = to
    msg['From']    = sender
    msg['Subject'] = 'Your Certificate is Attached'
    body = f"""Dear {name},

Congratulations!

Please find your certificate attached.

If you have any questions, feel free to reply to this email.

Best regards,
Certificate Generator Team

This is an automated message, please do not reply.
"""
    msg.attach(MIMEText(body,'plain'))
    with open(cert_path,'rb') as f:
        p = MIMEBase('application','octet-stream')
        p.set_payload(f.read())
    encoders.encode_base64(p)
    p.add_header('Content-Disposition', f'attachment; filename="{os.path.basename(cert_path)}"')
    msg.attach(p)
    raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
    # Retry up to 3 times on timeout / transient errors
    for attempt in range(3):
        try:
            service.users().messages().send(userId='me', body={'raw':raw}).execute()
            return
        except Exception as e:
            if attempt < 2 and ('timed out' in str(e).lower() or 'timeout' in str(e).lower()
                                or 'broken pipe' in str(e).lower()):
                time.sleep(2 * (attempt + 1))
                continue
            raise


# ══════════════════════════════════════════════════
# Routes — pages
# ══════════════════════════════════════════════════
@app.route('/')
def index():
    return render_template('index.html', gmail_ready=os.path.exists(TOKEN_FILE))


# ══════════════════════════════════════════════════
# Routes — API
# ══════════════════════════════════════════════════
@app.route('/api/upload-template', methods=['POST'])
def upload_template():
    f = request.files.get('file')
    if not f: return jsonify({'error':'No file'}), 400
    ext = f.filename.rsplit('.',1)[-1].lower()
    if ext not in {'png','jpg','jpeg','pdf'}:
        return jsonify({'error':'Must be PNG, JPG, or PDF'}), 400
    try:
        img = load_template_image(f.stream, f.filename)
    except Exception as e:
        return jsonify({'error':str(e)}), 400
    img.save(TEMPLATE_PATH,'PNG')
    return jsonify({'message':f'Template saved ({img.width}x{img.height} px)',
                    'width':img.width,'height':img.height})

@app.route('/api/upload-excel', methods=['POST'])
def upload_excel():
    f = request.files.get('file')
    if not f: return jsonify({'error':'No file'}), 400
    if f.filename.rsplit('.',1)[-1].lower() not in {'xlsx','xls','csv'}:
        return jsonify({'error':'Must be .xlsx/.xls/.csv'}), 400
    path = os.path.join(UPLOAD_DIR, secure_filename(f.filename))
    f.save(path)
    try:
        rows = parse_excel(path)
    except ValueError as e:
        return jsonify({'error':str(e)}), 400
    except Exception as e:
        return jsonify({'error':f'Parse error: {e}'}), 500
    return jsonify({'count':len(rows),'participants':rows,
                    'message':f'{len(rows)} participants loaded'})

@app.route('/api/template-preview')
def template_preview():
    if not os.path.exists(TEMPLATE_PATH):
        return jsonify({'error':'No template'}), 404
    return send_file(TEMPLATE_PATH, mimetype='image/png')

@app.route('/api/preview', methods=['POST'])
def preview():
    data = request.json or {}
    name = data.get('name','Sample Name').strip() or 'Sample Name'
    if not os.path.exists(TEMPLATE_PATH):
        return jsonify({'error':'Template not uploaded yet'}), 400
    try:
        generate_certificate(name, int(data.get('x_offset',0)), int(data.get('y_offset',0)))
        return jsonify({'message':'Preview ready'})
    except Exception as e:
        return jsonify({'error':str(e)}), 500

@app.route('/api/preview-image')
def preview_image():
    files = sorted([f for f in os.listdir(GENERATED_DIR) if f.endswith('.png')],
                   key=lambda x: os.path.getmtime(os.path.join(GENERATED_DIR,x)), reverse=True)
    if not files: return jsonify({'error':'No preview'}), 404
    return send_from_directory(GENERATED_DIR, files[0])

@app.route('/api/generate-all', methods=['POST'])
def generate_all():
    data         = request.json or {}
    participants = data.get('participants',[])
    x_off        = int(data.get('x_offset',0))
    y_off        = int(data.get('y_offset',0))
    clear        = data.get('clear', True)
    if not os.path.exists(TEMPLATE_PATH): return jsonify({'error':'Upload template first'}), 400
    if not participants:                  return jsonify({'error':'No participants'}), 400
    if clear:
        for f in os.listdir(GENERATED_DIR):
            if f.endswith('.png'):
                try: os.remove(os.path.join(GENERATED_DIR,f))
                except: pass
    results=[]
    for p in participants:
        pname = str(p.get('name','')).strip()
        if not pname: continue
        try:
            path = generate_certificate(pname, x_off, y_off)
            results.append({'name':pname,'email':p.get('email',''),'status':'done','path':os.path.basename(path)})
        except Exception as e:
            results.append({'name':pname,'email':p.get('email',''),'status':'error','error':str(e)})
    ok = sum(1 for r in results if r['status']=='done')
    return jsonify({'message':f'{ok}/{len(participants)} generated','results':results})

@app.route('/api/send-gmail', methods=['POST'])
def send_gmail_route():
    data         = request.json or {}
    participants = data.get('participants',[])
    sender_email = data.get('sender_email','').strip()
    x_off        = int(data.get('x_offset',0))
    y_off        = int(data.get('y_offset',0))
    if not participants:                  return jsonify({'error':'No participants'}), 400
    if not os.path.exists(TEMPLATE_PATH): return jsonify({'error':'Upload template first'}), 400
    service, err = get_gmail_service()
    if err: return jsonify({'error':err}), 400
    results=[]
    for p in participants:
        log={'name':p['name'],'email':p.get('email','')}
        try:
            if not p.get('email'): raise ValueError('No email address')
            cert = generate_certificate(p['name'], x_off, y_off)
            send_gmail(service, sender_email or 'me', p['email'], p['name'], cert)
            log['status']='sent'
        except Exception as e:
            log['status']='error'; log['error']=str(e)
        results.append(log)
    sent=sum(1 for r in results if r['status']=='sent')
    errs=sum(1 for r in results if r['status']=='error')
    return jsonify({'message':f'Sent {sent} | Errors {errs}','results':results})

@app.route('/api/download-zip')
def download_zip():
    files=[f for f in os.listdir(GENERATED_DIR) if f.endswith('.png')]
    if not files: return jsonify({'error':'No certificates generated yet'}), 404
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,'w',zipfile.ZIP_DEFLATED) as zf:
        for fn in files: zf.write(os.path.join(GENERATED_DIR,fn), fn)
    buf.seek(0)
    return send_file(buf, mimetype='application/zip',
                     as_attachment=True, download_name='AITHON1.0_Certificates.zip')

@app.route('/api/generated-count')
def generated_count():
    return jsonify({'count':len([f for f in os.listdir(GENERATED_DIR) if f.endswith('.png')])})


# ══════════════════════════════════════════════════
# Gmail OAuth — fully manual (no Flow, no PKCE issues)
# ══════════════════════════════════════════════════

@app.route('/gmail/auth')
def gmail_auth():
    """Step 1 — redirect user to Google sign-in."""
    if not GMAIL_AVAILABLE:
        return 'Install: pip install google-auth google-api-python-client', 400
    if not os.path.exists(CREDS_FILE):
        return 'Place google_credentials.json in the aithon_v2 folder first.', 400

    try:
        cfg = load_client_config()
    except Exception as e:
        return f'Credentials file error: {e}', 400

    # Generate a random state token for CSRF protection
    state = secrets.token_urlsafe(32)

    # Save state + client info for the callback
    with open(STATE_FILE,'w') as f:
        json.dump({
            'state':         state,
            'client_id':     cfg['client_id'],
            'client_secret': cfg['client_secret']
        }, f)

    # Build Google OAuth URL manually — NO PKCE, guaranteed to work
    params = {
        'client_id':     cfg['client_id'],
        'redirect_uri':  REDIRECT_URI,
        'response_type': 'code',
        'scope':         ' '.join(GMAIL_SCOPES),
        'state':         state,
        'access_type':   'offline',
        'prompt':        'consent',
    }
    auth_url = GOOGLE_AUTH_URL + '?' + urllib.parse.urlencode(params)
    return redirect(auth_url)


@app.route('/gmail/callback')
def gmail_callback():
    """Step 2 — Google redirects back here with a code."""
    error = request.args.get('error')
    if error:
        return f'Google sign-in was cancelled or denied: {error}. <a href="/">Go back</a>', 400

    code  = request.args.get('code')
    state = request.args.get('state')

    if not code:
        return 'No authorisation code received. <a href="/">Go back</a>', 400

    # Load saved state
    if not os.path.exists(STATE_FILE):
        return 'Session expired. <a href="/gmail/auth">Try again</a>', 400

    with open(STATE_FILE) as f:
        saved = json.load(f)

    # CSRF check
    if saved.get('state') != state:
        return 'State mismatch — possible CSRF. <a href="/">Go back</a>', 400

    client_id     = saved['client_id']
    client_secret = saved['client_secret']

    # Exchange code for tokens — plain HTTP POST, no PKCE
    resp = http.post(GOOGLE_TOKEN_URL, data={
        'code':          code,
        'client_id':     client_id,
        'client_secret': client_secret,
        'redirect_uri':  REDIRECT_URI,
        'grant_type':    'authorization_code',
    })

    if not resp.ok:
        return f'Token exchange failed: {resp.text}. <a href="/">Go back</a>', 400

    token_data = resp.json()

    if 'error' in token_data:
        return f'Token error: {token_data["error_description"]}. <a href="/">Go back</a>', 400

    # Build and save Credentials object
    creds = Credentials(
        token         = token_data.get('access_token'),
        refresh_token = token_data.get('refresh_token'),
        token_uri     = GOOGLE_TOKEN_URL,
        client_id     = client_id,
        client_secret = client_secret,
        scopes        = GMAIL_SCOPES,
    )
    with open(TOKEN_FILE,'w') as f:
        f.write(creds.to_json())

    # Clean up state file
    try: os.remove(STATE_FILE)
    except: pass

    return redirect('/?gmail=connected')


@app.route('/api/gmail-status')
def gmail_status():
    if not GMAIL_AVAILABLE:
        return jsonify({'connected':False,'message':'Install google-auth & google-api-python-client'})
    connected = os.path.exists(TOKEN_FILE)
    return jsonify({'connected':connected,
                    'message':'Gmail connected ✓' if connected else 'Not connected'})

@app.route('/api/gmail-disconnect')
def gmail_disconnect():
    if os.path.exists(TOKEN_FILE):
        try: os.remove(TOKEN_FILE)
        except: pass
    return jsonify({'message':'Disconnected'})


# ══════════════════════════════════════════════════
if __name__ == '__main__':
    host = os.environ.get('HOST', 'localhost')
    port = int(os.environ.get('PORT', 5000))
    print()
    print('  AI-THON 1.0 Certificate Generator  |  © UMK 2026')
    print(f'  Open -> http://localhost:{port}')
    print()
    app.run(debug=True, host=host, port=port)
