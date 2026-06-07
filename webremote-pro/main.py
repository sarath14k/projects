import http.server
import json
import os
import subprocess
import urllib.parse
import socketserver
import socket

PORT = 5000
SOCKET_PATH = "/run/user/1000/.ydotool_socket"

class WebRemoteHandler(http.server.SimpleHTTPRequestHandler):
    def end_headers(self):
        # Allow CORS and private networks
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.send_header('Access-Control-Allow-Private-Network', 'true')
        super().end_headers()

    def do_OPTIONS(self):
        self.send_response(204)
        self.end_headers()

    def do_POST(self):
        parsed_path = urllib.parse.urlparse(self.path)
        if parsed_path.path.startswith('/api/'):
            content_length = int(self.headers.get('Content-Length', 0))
            post_data = self.rfile.read(content_length) if content_length > 0 else b''
            
            if parsed_path.path == '/api/files/upload':
                response = self.handle_upload(parsed_path, post_data)
            else:
                try:
                    data = json.loads(post_data.decode('utf-8')) if post_data else {}
                except json.JSONDecodeError:
                    data = {}
                response = self.handle_api(parsed_path.path, data)
                
            response_bytes = json.dumps(response).encode('utf-8')
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(response_bytes)))
            self.end_headers()
            self.wfile.write(response_bytes)
        else:
            self.send_error(404, "Not Found")

    def handle_upload(self, parsed_path, post_data):
        try:
            query = urllib.parse.parse_qs(parsed_path.query)
            dir_rel_path = query.get('dir', ['Downloads'])[0]
            root_dir = os.path.expanduser('~')
            target_dir = os.path.abspath(os.path.join(root_dir, dir_rel_path))
            
            if not target_dir.startswith(root_dir):
                return {"status": "error", "message": "Access Denied"}
                
            os.makedirs(target_dir, exist_ok=True)
            
            content_type = self.headers.get('Content-Type', '')
            import email.parser
            import email.policy
            
            msg_bytes = f"Content-Type: {content_type}\r\n\r\n".encode('utf-8') + post_data
            msg = email.parser.BytesParser(policy=email.policy.default).parsebytes(msg_bytes)
            
            if not msg.is_multipart():
                return {"status": "error", "message": "Not a multipart request"}
                
            uploaded_count = 0
            for part in msg.iter_parts():
                filename = part.get_filename()
                if filename:
                    file_content = part.get_payload(decode=True)
                    dest_path = os.path.join(target_dir, filename)
                    if not os.path.abspath(dest_path).startswith(target_dir):
                        continue
                    with open(dest_path, 'wb') as f:
                        f.write(file_content)
                    uploaded_count += 1
                    
            return {"status": "ok", "message": f"Uploaded {uploaded_count} files successfully"}
        except Exception as e:
            return {"status": "error", "message": str(e)}

    def handle_api(self, path, data):
        env = os.environ.copy()
        if 'YDOTOOL_SOCKET' not in env:
            env['YDOTOOL_SOCKET'] = SOCKET_PATH

        if path == '/api/mouse/move':
            x = int(data.get('x', 0))
            y = int(data.get('y', 0))
            subprocess.run(['ydotool', 'mousemove', '--', str(x), str(y)], env=env)
            return {"status": "ok"}

        elif path == '/api/mouse/click':
            btn = data.get('button', 'left')
            code = "0xC0" # left
            if btn == 'right': code = "0xC1"
            elif btn == 'middle': code = "0xC2"
            subprocess.run(['ydotool', 'click', code], env=env)
            return {"status": "ok"}

        elif path == '/api/mouse/scroll':
            y = int(data.get('y', 0))
            subprocess.run(['ydotool', 'mousemove', '-w', '-y', str(y)], env=env)
            return {"status": "ok"}

        elif path == '/api/keyboard/key':
            key = data.get('key', '')
            key_map = {
                'enter': '28',
                'backspace': '14',
                'space': '57',
                'esc': '1',
                'tab': '15',
                'super': '125',
                'up': '103',
                'down': '108',
                'left': '105',
                'right': '106'
            }
            code = key_map.get(key)
            if code:
                subprocess.run(['ydotool', 'key', f"{code}:1", f"{code}:0"], env=env)
                return {"status": "ok"}
            return {"status": "error", "message": f"Unknown key {key}"}

        elif path == '/api/keyboard/type':
            text = data.get('text', '')
            if text:
                subprocess.run(['ydotool', 'type', text], env=env)
            return {"status": "ok"}

        elif path == '/api/keyboard/shortcut':
            keys = data.get('keys', [])
            key_map = {
                'enter': '28',
                'backspace': '14',
                'space': '57',
                'esc': '1',
                'tab': '15',
                'super': '125',
                'q': '16',
                'd': '32',
                'e': '18',
                'b': '48',
                's': '31',
                'f': '33',
                'return': '28',
                'shift': '42',
                'ctrl': '29',
                'alt': '56'
            }
            args = []
            for k in keys:
                code = key_map.get(k.lower())
                if code:
                    args.append(f"{code}:1")
            for k in reversed(keys):
                code = key_map.get(k.lower())
                if code:
                    args.append(f"{code}:0")
            if args:
                subprocess.run(['ydotool', 'key'] + args, env=env)
                return {"status": "ok"}
            return {"status": "error", "message": "No valid keys"}

        elif path == '/api/media/control':
            action = data.get('action', '')
            key_map = {
                'mute': '113',
                'volume_down': '114',
                'volume_up': '115',
                'play_pause': '164',
                'next': '163',
                'prev': '165'
            }
            code = key_map.get(action)
            if code:
                subprocess.run(['ydotool', 'key', f"{code}:1", f"{code}:0"], env=env)
                return {"status": "ok"}
            return {"status": "error", "message": f"Unknown media action {action}"}

        elif path == '/api/system/control':
            action = data.get('action', '')
            if action == 'lock':
                subprocess.run(['loginctl', 'lock-session'])
                return {"status": "ok"}
            elif action == 'suspend':
                subprocess.run(['systemctl', 'suspend'])
                return {"status": "ok"}
            elif action == 'poweroff':
                subprocess.run(['systemctl', 'poweroff'])
                return {"status": "ok"}
            elif action == 'reboot':
                subprocess.run(['systemctl', 'reboot'])
                return {"status": "ok"}
            return {"status": "error", "message": "Unknown action"}

        elif path == '/api/status':
            try:
                vol_out = subprocess.check_output(['wpctl', 'get-volume', '@DEFAULT_AUDIO_SINK@']).decode('utf-8').strip()
            except:
                vol_out = "Unknown"
            return {"status": "ok", "volume": vol_out}

        elif path == '/api/files/list':
            dir_rel_path = data.get('path', 'Downloads')
            root_dir = os.path.expanduser('~')
            target_dir = os.path.abspath(os.path.join(root_dir, dir_rel_path))
            
            if not target_dir.startswith(root_dir):
                return {"status": "error", "message": "Access Denied"}
                
            if not os.path.exists(target_dir):
                if dir_rel_path == 'Downloads':
                    os.makedirs(target_dir, exist_ok=True)
                else:
                    return {"status": "error", "message": "Directory does not exist"}
                    
            items = []
            try:
                for name in os.listdir(target_dir):
                    if name.startswith('.'):
                        continue
                    full_path = os.path.join(target_dir, name)
                    rel_path = os.path.relpath(full_path, root_dir)
                    is_dir = os.path.isdir(full_path)
                    
                    size = 0
                    if not is_dir:
                        size = os.path.getsize(full_path)
                        
                    mtime = os.path.getmtime(full_path)
                    
                    items.append({
                        "name": name,
                        "path": rel_path,
                        "is_dir": is_dir,
                        "size": size,
                        "modified": mtime
                    })
                items.sort(key=lambda x: (not x['is_dir'], x['name'].lower()))
                return {"status": "ok", "path": dir_rel_path, "items": items}
            except Exception as e:
                return {"status": "error", "message": str(e)}

        elif path == '/api/files/delete':
            file_rel_path = data.get('path', '')
            root_dir = os.path.expanduser('~')
            target_path = os.path.abspath(os.path.join(root_dir, file_rel_path))
            
            if not target_path.startswith(root_dir) or target_path == root_dir:
                return {"status": "error", "message": "Access Denied"}
                
            if not os.path.exists(target_path):
                return {"status": "error", "message": "File or folder does not exist"}
                
            try:
                if os.path.isdir(target_path):
                    import shutil
                    shutil.rmtree(target_path)
                else:
                    os.remove(target_path)
                return {"status": "ok", "message": "Deleted successfully"}
            except Exception as e:
                return {"status": "error", "message": str(e)}

        return {"status": "error", "message": "Unknown API path"}

    def do_GET(self):
        parsed_path = urllib.parse.urlparse(self.path)
        if parsed_path.path == '/api/files/download':
            query = urllib.parse.parse_qs(parsed_path.query)
            file_rel_path = query.get('file', [''])[0]
            files_rel_param = query.get('files', [''])[0]
            
            root_dir = os.path.expanduser('~')
            import zipfile
            import io
            
            def zip_dir(zip_file, dir_path, arc_prefix=""):
                for root, dirs, files in os.walk(dir_path):
                    for f in files:
                        file_path = os.path.join(root, f)
                        rel_path = os.path.relpath(file_path, dir_path)
                        arcname = os.path.join(arc_prefix, rel_path) if arc_prefix else rel_path
                        zip_file.write(file_path, arcname)

            try:
                if files_rel_param:
                    paths = [p.strip() for p in files_rel_param.split(',') if p.strip()]
                    if len(paths) > 1:
                        zip_buffer = io.BytesIO()
                        with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zip_file:
                            for rel_path in paths:
                                abs_path = os.path.abspath(os.path.join(root_dir, rel_path))
                                if not abs_path.startswith(root_dir) or not os.path.exists(abs_path):
                                    continue
                                if os.path.isdir(abs_path):
                                    zip_dir(zip_file, abs_path, os.path.basename(abs_path))
                                else:
                                    zip_file.write(abs_path, os.path.basename(abs_path))
                        
                        zip_buffer.seek(0)
                        zip_data = zip_buffer.getvalue()
                        
                        self.send_response(200)
                        self.send_header('Content-Type', 'application/zip')
                        self.send_header('Content-Disposition', 'attachment; filename="selected_files.zip"')
                        self.send_header('Content-Length', str(len(zip_data)))
                        self.end_headers()
                        self.wfile.write(zip_data)
                        return
                    elif len(paths) == 1:
                        file_rel_path = paths[0]

                abs_path = os.path.abspath(os.path.join(root_dir, file_rel_path))
                if not abs_path.startswith(root_dir) or not os.path.exists(abs_path):
                    self.send_error(403, "Access Denied or Not Found")
                    return
                
                if os.path.isdir(abs_path):
                    zip_buffer = io.BytesIO()
                    with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zip_file:
                        zip_dir(zip_file, abs_path)
                    
                    zip_buffer.seek(0)
                    zip_data = zip_buffer.getvalue()
                    
                    self.send_response(200)
                    self.send_header('Content-Type', 'application/zip')
                    self.send_header('Content-Disposition', f'attachment; filename="{os.path.basename(abs_path)}.zip"')
                    self.send_header('Content-Length', str(len(zip_data)))
                    self.end_headers()
                    self.wfile.write(zip_data)
                    return
                else:
                    self.send_response(200)
                    self.send_header('Content-Type', 'application/octet-stream')
                    self.send_header('Content-Disposition', f'attachment; filename="{os.path.basename(abs_path)}"')
                    self.send_header('Content-Length', str(os.path.getsize(abs_path)))
                    self.end_headers()
                    with open(abs_path, 'rb') as f:
                        while chunk := f.read(64 * 1024):
                            self.wfile.write(chunk)
                    return
            except Exception as e:
                self.send_error(500, f"Error processing download: {str(e)}")
            return
            
        elif parsed_path.path == '/':
            self.path = '/index.html'
        return super().do_GET()

class ThreadingHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True

def get_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(('10.255.255.255', 1))
        IP = s.getsockname()[0]
    except Exception:
        IP = '127.0.0.1'
    finally:
        s.close()
    return IP

if __name__ == "__main__":
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    print(f"Starting Web Remote Pro on http://{get_ip()}:{PORT}")
    with ThreadingHTTPServer(("0.0.0.0", PORT), WebRemoteHandler) as httpd:
        httpd.serve_forever()
