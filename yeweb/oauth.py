"""Desktop OAuth. Browser consent, loopback callback, PKCE and local file picker."""
import base64,hashlib,http.server as localhost,json,re,secrets,time,webbrowser
import urllib.parse as url
from pathlib import Path
from ye_youtube import TOKEN,SCOPES,request,require,Problem
AUTH='https://accounts.google.com/o/oauth2/v2/auth'

def select_file():
    try:
        import tkinter as tk
        from tkinter import filedialog
        window = tk.Tk()
        window.withdraw()
        try:
            window.attributes('-topmost', True)
            chosen = filedialog.askopenfilename(
                parent=window, title='Select the Desktop app JSON you just downloaded from Google',
                initialdir=str(Path.home() / 'Downloads'),
                filetypes=[('Google OAuth client JSON', '*.json')])
        finally:
            window.destroy()
    except (ImportError, RuntimeError, OSError):
        raise Problem('Windows file picker unavailable. Install Python with Tcl/Tk.')
    require(chosen, 'File selection cancelled. No sign-in started.')
    return Path(chosen)


def read_client(path):
    require(path.suffix.casefold() == '.json' and path.is_file() and path.stat().st_size < 64000,
            'Select the JSON downloaded after creating the Desktop OAuth client.')
    doc = json.loads(path.read_text(encoding='utf-8-sig'))
    require(isinstance(doc, dict) and isinstance(doc.get('installed'), dict),
            'Expected a Desktop app OAuth client. Check the Google Cloud client type.')
    info = doc['installed']
    ident = info.get('client_id')
    require(isinstance(ident, str) and re.fullmatch(r'[0-9A-Za-z_-]{5,200}\.apps\.googleusercontent\.com', ident),
            'This file does not look like a Google OAuth desktop client.')
    key = info.get('client_secret')
    require(isinstance(key, str) and 6 < len(key) < 1024 and '*' not in key and not any(c.isspace() for c in key),
            'A complete Google OAuth client JSON is required. Use the download from client creation.')
    require(info.get('token_uri', TOKEN) == TOKEN, 'Unexpected token endpoint. Select the original Google JSON.')
    # Do not let a selected JSON file control URLs or redirect destinations.
    return {'client_id': ident, 'client_secret': key}


class Receiver(localhost.HTTPServer):
    def handle_error(self, request, client_address):
        pass  # callback URLs must never be logged


class Callback(localhost.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def setup(self):
        self.request.settimeout(5)
        super().setup()

    def reply(self, status, message):
        body = ('<!doctype html><html lang="en"><meta charset="utf-8">'
                '<title>Your Emotion</title><h2>Your Emotion</h2><p>'+message+'</p></html>').encode()
        self.send_response(status)
        self.send_header('Content-Type','text/html; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Content-Security-Policy',"default-src 'none'; frame-ancestors 'none'")
        self.send_header('Content-Length',str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        server = self.server
        parts = url.urlsplit(self.path)
        if self.headers.get('Host') != server.authority or parts.path != '/' or parts.netloc or parts.scheme:
            return self.reply(404, 'Invalid callback.')
        params = url.parse_qs(parts.query, keep_blank_values=True, max_num_fields=30)
        values = params.get('state', [])
        if len(values) != 1 or not secrets.compare_digest(values[0].encode(), server.state.encode()):
            return self.reply(400, 'Invalid request. Return to the sign-in you started.')
        codes = params.get('code', [])
        if 'error' in params or len(codes) != 1 or not codes[0]:
            server.result = False
            return self.reply(400, 'Authorization was not granted. Return to Your Emotion Studio.')
        server.result = codes[0]
        self.reply(200, 'Google replied. Return to Your Emotion Studio to check the channel. You can close this tab.')


def browser_login(client, scopes=SCOPES, analytics=False):
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode('ascii')).digest()).decode().rstrip('=')
    with Receiver(('127.0.0.1', 0), Callback) as server:
        server.result = None
        server.state = secrets.token_urlsafe(32)
        server.authority = '127.0.0.1:%d' % server.server_port
        redirect = 'http://'+server.authority+'/'
        args = dict(client_id=client['client_id'], redirect_uri=redirect, scope=" ".join(scopes),
                    state=server.state, response_type='code', access_type='offline',
                    prompt='select_account consent', code_challenge_method='S256', code_challenge=challenge)
        print('Choose the selected channel using its owning Google account in your browser.')
        if analytics:print('Requested access: view your YouTube account and non-monetary Analytics reports. No upload permission requested.')
        else:print('Requested access: view your YouTube account. Google will ask to manage your YouTube videos. No video is sent during sign-in.')
        print('After Google responds, return here to verify the channel.', flush=True)
        require(webbrowser.open(AUTH+'?'+url.urlencode(args), new=2), 'Could not launch the system browser.')
        deadline = time.monotonic()+300
        server.timeout = 1
        while server.result is None and time.monotonic()<deadline:
            server.handle_request()
        require(server.result is not None, 'Sign-in timed out after five minutes. Run the command again.')
        require(server.result, 'Sign-in cancelled or denied. Check the test user and permission.')
        code = server.result
    return request(TOKEN, form={**client, 'grant_type':'authorization_code', 'code':code,
                                'redirect_uri':redirect, 'code_verifier':verifier})


