import http.server
import socketserver
import subprocess
import os
import sys
import time
import json
import socket
import re
from threading import Lock, RLock, Thread
from datetime import datetime

# Performance Constants
PORT = 9999
IPC_SOCKET = "/tmp/meetshare-mpv.sock"
MAX_LOGS = 25

# Global State
state = {
    "mic_active": True,
    "logs": [],
    "last_sync": 0,
    "mode": "idle",
    "links": 0,
    "sink": None,
    "source": None
}
state_lock = Lock()
_throttle_state = {}

def add_log(msg):
    timestamp = datetime.now().strftime("%H:%M:%S")
    entry = f"[{timestamp}] {msg}"
    with state_lock:
        state["logs"].append(entry)
        if len(state["logs"]) > MAX_LOGS:
            state["logs"].pop(0)
    print(entry)

def add_log_throttled(msg, key=None, interval=30):
    now = time.monotonic()
    k = key or msg
    with state_lock:
        if now - _throttle_state.get(k, 0.0) < interval:
            return
        _throttle_state[k] = now
    add_log(msg)

def get_logs():
    with state_lock:
        return list(state["logs"])

class FastAPIHandler(http.server.SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type, Access-Control-Allow-Private-Network')
        self.send_header('Access-Control-Allow-Private-Network', 'true')
        super().end_headers()

    def do_OPTIONS(self):
        self.send_response(204); self.end_headers()

    def serve_file(self, filename, content_type):
        try:
            base_dir = os.path.dirname(os.path.abspath(__file__))
            with open(os.path.join(base_dir, filename), 'rb') as f:
                self.send_response(200); self.send_header('Content-type', content_type); self.end_headers()
                self.wfile.write(f.read())
        except: self.send_error(404)

    def json_resp(self, data):
        self.send_response(200); self.send_header('Content-type', 'application/json'); self.end_headers()
        self.wfile.write(json.dumps(data).encode())

    def do_GET(self):
        path = self.path
        if path == '/': self.serve_file('index.html', 'text/html')
        elif path == '/api/link_audio': self.json_resp(self.server.engine.sync())
        elif path == '/api/launch_mpv': self.json_resp(self.server.engine.launch())
        elif path == '/api/toggle_mic': self.json_resp(self.server.engine.toggle_mic())
        elif path == '/api/logs': self.json_resp({"logs": get_logs()})
        elif path == '/api/status': self.json_resp(self.server.engine.status())
        elif path == '/api/get_volume': self.json_resp({"volume": self.server.engine.query_mpv("volume")})
        elif '/api/vol_' in path: self.json_resp(self.server.engine.change_volume(5 if 'up' in path else -5))
        elif '/api/set_volume' in path: self.json_resp(self.server.engine.set_volume(path.split('=')[-1]))
        else: super().do_GET()

class MeetEngine:
    def __init__(self):
        self._sync_lock = RLock()
        self._launch_lock = Lock()
        self._launching = False

    @staticmethod
    def _run_cmd(args, timeout=3):
        try:
            return subprocess.run(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=timeout).returncode
        except Exception:
            return -1

    def query_mpv(self, prop):
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
                s.settimeout(0.2); s.connect(IPC_SOCKET)
                s.sendall(json.dumps({"command": ["get_property", prop]}).encode() + b'\n')
                data = json.loads(s.recv(1024).decode()).get('data', 100)
                return 100 if data is None else data
        except Exception:
            return 100

    def status(self):
        with state_lock:
            logs = list(state["logs"])
            mic_active = state["mic_active"]
            mode = state["mode"]
            links = state["links"]
            sink = state["sink"]
            source = state["source"]
        volume = self.query_mpv("volume") if os.path.exists(IPC_SOCKET) else 100
        return {"logs": logs, "mic_active": mic_active, "volume": volume,
                "mode": mode, "links": links, "sink": sink, "source": source}

    def _remember_plan(self, plan):
        with state_lock:
            if plan.get('switches'):
                state["mode"] = "Switching profile"
                state["links"] = 0
            else:
                state["mode"] = plan.get('mode', '')
                state["links"] = plan.get('total', 0)
                state["sink"] = plan.get('sink')
                state["source"] = plan.get('source')

    def set_volume(self, vol):
        try:
            vol = int(vol)
        except Exception:
            return {"status": "error"}
        return self.send_mpv_cmd(["set_property", "volume", vol], f"Volume: {vol}%")

    def change_volume(self, delta):
        return self.send_mpv_cmd(["add", "volume", delta], "Volume adjusted")

    def send_mpv_cmd(self, cmd_list, log_msg):
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
                s.settimeout(0.5)
                s.connect(IPC_SOCKET)
                s.sendall(json.dumps({"command": cmd_list}).encode() + b'\n')
            add_log(log_msg); return {"status": "ok"}
        except Exception:
            return {"status": "error"}

    def toggle_mic(self):
        with self._sync_lock:
            with state_lock:
                state["mic_active"] = not state["mic_active"]
                active = state["mic_active"]
            add_log(f"Mic: {'ENABLED' if active else 'MUTED'}")
            return self.sync()

    BROWSER_KEYS = {'chrome', 'chromium', 'google-chrome', 'firefox', 'brave',
                    'helium', 'opera', 'vivaldi', 'msedge', 'edge', 'chrome-browser'}

    @staticmethod
    def _channel(port):
        return port['name'].rsplit('_', 1)[-1] if '_' in port['name'] else 'MONO'

    @staticmethod
    def _profile_classes(obj):
        return {c[0] for c in (obj.get('classes') or []) if isinstance(c, list) and c}

    def _read_graph(self):
        dump = json.loads(subprocess.check_output(['pw-dump'], stderr=subprocess.DEVNULL, timeout=3))
        devices, raw_nodes, ports, links = {}, {}, {}, []
        defaults = {'sink': None, 'source': None}

        for obj in dump:
            typ = obj.get('type')
            info = obj.get('info', {})
            props = info.get('props', {})
            if typ == 'PipeWire:Interface:Device':
                params = info.get('params', {})
                cur = (params.get('Profile') or [{}])[0]
                profiles = []
                for p in (params.get('EnumProfile') or []):
                    profiles.append({
                        'name': p.get('name') or '',
                        'priority': p.get('priority') or 0,
                        'available': str(p.get('available', 'yes')).lower() != 'no',
                        'classes': self._profile_classes(p),
                    })
                api = (props.get('device.api') or '').lower()
                bus = (props.get('device.bus') or '').lower()
                name = props.get('device.name') or ''
                devices[obj['id']] = {
                    'id': obj['id'],
                    'name': name,
                    'desc': props.get('device.description') or name,
                    'api': api,
                    'bus': bus,
                    'form': (props.get('device.form-factor') or props.get('device.form_factor') or '').lower(),
                    'profile': cur.get('name') or '',
                    'profile_classes': self._profile_classes(cur),
                    'profiles': profiles,
                    'bluetooth': api == 'bluez5' or bus == 'bluetooth' or name.startswith('bluez_card'),
                }
            elif typ == 'PipeWire:Interface:Node':
                raw_nodes[obj['id']] = {
                    'id': obj['id'],
                    'name': props.get('node.name') or '',
                    'desc': props.get('node.description') or props.get('device.description') or '',
                    'class': props.get('media.class') or '',
                    'media': props.get('media.name') or '',
                    'app': props.get('application.name') or '',
                    'binary': props.get('application.process.binary') or '',
                    'device_id': props.get('device.id'),
                    'device_api': (props.get('device.api') or '').lower(),
                    'device_bus': (props.get('device.bus') or '').lower(),
                    'virtual': bool(props.get('node.virtual', False)),
                    'priority': props.get('priority.session') or props.get('priority.driver') or 0,
                }
            elif typ == 'PipeWire:Interface:Port':
                if 'audio.channel' not in props:
                    continue
                ports[obj['id']] = {
                    'id': obj['id'],
                    'node': props.get('node.id'),
                    'name': props.get('port.name') or '',
                    'dir': info.get('direction'),
                    'monitor': bool(props.get('port.monitor', False)),
                }
            elif typ == 'PipeWire:Interface:Link':
                links.append({
                    'id': obj['id'],
                    'out': info.get('output-port-id'),
                    'in': info.get('input-port-id'),
                })
            elif typ == 'PipeWire:Interface:Metadata':
                if obj.get('props', {}).get('metadata.name') != 'default':
                    continue
                for item in (obj.get('metadata') or []):
                    key = item.get('key')
                    if key in ('default.audio.sink', 'default.audio.source'):
                        val = item.get('value')
                        name = val.get('name') if isinstance(val, dict) else val
                        if name:
                            defaults[key.rsplit('.', 1)[-1]] = name

        nodes = {}
        for nid, n in raw_nodes.items():
            dev = devices.get(n['device_id'])
            if dev:
                n['device_api'] = n['device_api'] or dev['api']
                n['device_bus'] = n['device_bus'] or dev['bus']
                n['device_desc'] = dev['desc']
                n['device_form'] = dev['form']
                n['device_profile'] = dev['profile']
                n['device_profile_classes'] = dev['profile_classes']
            else:
                n['device_desc'] = ''
                n['device_form'] = ''
                n['device_profile'] = ''
                n['device_profile_classes'] = set()
            n['bluetooth'] = (n['device_api'] == 'bluez5' or n['device_bus'] == 'bluetooth'
                              or n['name'].startswith('bluez_') or bool(dev and dev['bluetooth']))
            nodes[nid] = n
        return devices, nodes, ports, links, defaults

    @staticmethod
    def _device_profile(dev_id):
        try:
            dump = json.loads(subprocess.check_output(
                ['pw-dump', str(dev_id)], stderr=subprocess.DEVNULL, timeout=2))
        except Exception:
            return ''
        for obj in dump:
            if obj.get('id') == dev_id and obj.get('type') == 'PipeWire:Interface:Device':
                params = obj.get('info', {}).get('params', {})
                cur = (params.get('Profile') or [{}])[0]
                return cur.get('name') or ''
        return ''

    def _wait_profiles(self, expected, timeout=1.5):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            time.sleep(0.05)
            try:
                if all(self._device_profile(dev_id) == profile for dev_id, profile in expected):
                    return
            except Exception:
                return

    @staticmethod
    def _pick_profile(dev, need_sink, need_source):
        cands = []
        for p in dev['profiles']:
            if not p['available']:
                continue
            if need_sink and 'Audio/Sink' not in p['classes']:
                continue
            if need_source and 'Audio/Source' not in p['classes']:
                continue
            if need_sink and not need_source and 'Audio/Source' in p['classes']:
                continue
            cands.append(p)
        if not cands:
            return None
        return max(cands, key=lambda p: p['priority'])['name']

    def _build_plan(self):
        devices, nodes, ports, links, defaults = self._read_graph()
        all_nodes = list(nodes.values())
        with state_lock:
            mic_active = state["mic_active"]

        def is_browser(n):
            binary = (n['binary'] or '').lower().rsplit('/', 1)[-1]
            if binary in self.BROWSER_KEYS:
                return True
            tokens = set()
            for value in (n['app'], n['name'], binary):
                tokens.update(t for t in re.split(r'[^a-z0-9]+', value.lower()) if t)
            return bool(tokens & self.BROWSER_KEYS)

        def ports_of(node_list, direction, include_monitor=False):
            ids = {n['id'] for n in node_list if n}
            return [p for p in ports.values()
                    if p['node'] in ids and p['dir'] == direction
                    and (include_monitor or not p['monitor'])]

        def default_of(items, key):
            for n in items:
                if n['name'] == defaults[key]:
                    return n
            return None

        sinks = [n for n in all_nodes if n['class'] == 'Audio/Sink'
                 and not n['name'].endswith('.monitor') and not n['virtual']]
        bt_sinks = [n for n in sinks if n['bluetooth']]
        selected_sink = default_of(bt_sinks, 'sink')
        if selected_sink is None:
            if bt_sinks:
                selected_sink = max(bt_sinks, key=lambda n: n['priority'])
            else:
                selected_sink = default_of(sinks, 'sink') or (max(sinks, key=lambda n: n['priority']) if sinks else None)

        raw_sources = [n for n in all_nodes if n['class'] == 'Audio/Source'
                       and not n['name'].endswith('.monitor') and not n['virtual']]
        external_mics = [n for n in raw_sources if not n['bluetooth']]
        has_external_mic = bool(external_mics)
        bt_devices = {d['id']: d for d in devices.values() if d['bluetooth']}

        def device_has_source(d):
            return any(p['available'] and 'Audio/Source' in p['classes'] for p in d['profiles'])

        target_bt_mic_dev = None
        if not has_external_mic:
            if selected_sink and selected_sink['bluetooth']:
                d = bt_devices.get(selected_sink['device_id'])
                if d and device_has_source(d):
                    target_bt_mic_dev = d
            if target_bt_mic_dev is None:
                cands = [d for d in bt_devices.values() if device_has_source(d)]
                with_src = [d for d in cands
                            if any(n['bluetooth'] and n['device_id'] == d['id'] for n in raw_sources)]
                target_bt_mic_dev = (with_src or cands or [None])[0]

        switches = []

        def plan_switch(dev, profile, label):
            if profile and profile != dev['profile']:
                switches.append((dev, profile, label))

        handled = set()
        if selected_sink and selected_sink['bluetooth']:
            d = bt_devices.get(selected_sink['device_id'])
            if d:
                handled.add(d['id'])
                cur = d['profile_classes']
                if has_external_mic:
                    if 'Audio/Sink' not in cur or 'Audio/Source' in cur:
                        plan_switch(d, self._pick_profile(d, True, False), 'A2DP output')
                elif target_bt_mic_dev and target_bt_mic_dev['id'] == d['id']:
                    if 'Audio/Source' not in cur or 'Audio/Sink' not in cur:
                        profile = self._pick_profile(d, True, True) or self._pick_profile(d, False, True)
                        plan_switch(d, profile, 'HFP microphone')
                elif 'Audio/Sink' not in cur:
                    plan_switch(d, self._pick_profile(d, True, False), 'playback')
        if target_bt_mic_dev and target_bt_mic_dev['id'] not in handled:
            d = target_bt_mic_dev
            if 'Audio/Source' not in d['profile_classes']:
                profile = self._pick_profile(d, True, True) or self._pick_profile(d, False, True)
                plan_switch(d, profile, 'HFP microphone')

        if switches:
            return {'switches': switches, 'to_remove': [], 'to_add': [], 'mode': 'profile', 'total': 0,
                    'sink': None, 'source': None,
                    'default_sink': defaults['sink'], 'default_source': defaults['source']}

        def source_usable(n):
            if n['bluetooth']:
                return 'Audio/Source' in n.get('device_profile_classes', set())
            return True

        usable_sources = [n for n in raw_sources if source_usable(n)]
        ext_usable = [n for n in usable_sources if not n['bluetooth']]
        selected_mic = None
        if ext_usable:
            selected_mic = default_of(ext_usable, 'source') or max(ext_usable, key=lambda n: n['priority'])
        else:
            bt_usable = [n for n in usable_sources if n['bluetooth']]
            if selected_sink and selected_sink['bluetooth']:
                same = [n for n in bt_usable if n['device_id'] == selected_sink['device_id']]
                if same:
                    selected_mic = max(same, key=lambda n: n['priority'])
            if selected_mic is None and bt_usable:
                selected_mic = max(bt_usable, key=lambda n: n['priority'])
            if selected_mic is None and usable_sources:
                selected_mic = default_of(usable_sources, 'source') or max(usable_sources, key=lambda n: n['priority'])

        mpv_nodes = [n for n in all_nodes
                     if n['class'] == 'Stream/Output/Audio'
                     and ('mpv' in n['name'].lower() or 'mpv' in n['app'].lower() or 'meetshare' in n['media'].lower())]
        br_play_nodes = [n for n in all_nodes if n['class'] == 'Stream/Output/Audio' and is_browser(n)]
        br_cap_nodes = [n for n in all_nodes if n['class'] == 'Stream/Input/Audio' and is_browser(n)]

        mic_outs = ports_of([selected_mic], 'output') if selected_mic else []
        mpv_outs = ports_of(mpv_nodes, 'output')
        br_outs = ports_of(br_play_nodes, 'output')
        br_ins = ports_of(br_cap_nodes, 'input')
        user_ins = ports_of([selected_sink], 'input') if selected_sink else []
        echo_outs = ports_of(br_cap_nodes, 'output', include_monitor=True)

        purge_out = {p['id'] for p in mic_outs + mpv_outs + br_outs + echo_outs}
        purge_in = {p['id'] for p in br_ins}
        desired = set()

        def connect(srcs, dsts):
            if not srcs or not dsts:
                return
            by_channel = {}
            for s in srcs:
                by_channel.setdefault(self._channel(s), s)
            for d in dsts:
                dch = self._channel(d)
                src = by_channel.get(dch) or srcs[0]
                desired.add((src['id'], d['id']))

        if mic_active:
            connect(mic_outs, br_ins)
        connect(mpv_outs, br_ins)
        connect(mpv_outs, user_ins)
        connect(br_outs, user_ins)

        seen = set()
        to_remove = []
        for l in links:
            pair = (l['out'], l['in'])
            if pair in desired and pair not in seen:
                seen.add(pair)
                continue
            if l['out'] in purge_out or l['in'] in purge_in:
                to_remove.append(l['id'])
        to_add = sorted(desired - seen)

        sink_desc = (selected_sink['desc'] or selected_sink['name']) if selected_sink else 'No output'
        mic_desc = 'no mic'
        if selected_mic:
            mic_desc = 'Bluetooth mic' if selected_mic['bluetooth'] else 'external mic'
        return {'switches': [], 'to_remove': to_remove, 'to_add': to_add, 'mode': f"{sink_desc} + {mic_desc}",
                'total': len(desired),
                'sink': selected_sink['name'] if selected_sink else None,
                'source': selected_mic['name'] if selected_mic else None,
                'default_sink': defaults['sink'], 'default_source': defaults['source']}

    def sync(self, quiet=False, only_if_changed=False):
        with self._sync_lock:
            try:
                changed = False
                plan = None
                for attempt in range(2):
                    plan = self._build_plan()
                    if plan['switches'] and attempt == 0:
                        settled = []
                        for dev, profile, label in plan['switches']:
                            if self._run_cmd(['pactl', 'set-card-profile', dev['name'], profile]) == 0:
                                add_log(f"{dev['desc'] or 'Bluetooth'}: profile -> {profile} ({label})")
                                settled.append((dev['id'], profile))
                                changed = True
                            else:
                                add_log_throttled(f"Profile switch failed: {dev['name']} -> {profile}",
                                                  f"profile:{dev['name']}:{profile}")
                        if not settled:
                            break
                        self._wait_profiles(settled)
                        continue
                    break

                self._remember_plan(plan)
                with state_lock:
                    mic_active = state["mic_active"]

                if plan['switches']:
                    return {"status": "success", "changed": changed, "links": 0, "mic_active": mic_active}

                sink_name = plan['sink']
                source_name = plan['source']
                if sink_name and sink_name != plan['default_sink']:
                    if self._run_cmd(['pactl', 'set-default-sink', sink_name]) == 0:
                        add_log(f"Default Output: {sink_name}")
                        changed = True
                    else:
                        add_log_throttled(f"Default Output failed: {sink_name}", f"defsink:{sink_name}")

                if source_name and source_name != plan['default_source']:
                    if self._run_cmd(['pactl', 'set-default-source', source_name]) == 0:
                        add_log(f"Default Mic: {source_name}")
                        changed = True
                    else:
                        add_log_throttled(f"Default Mic failed: {source_name}", f"defsrc:{source_name}")

                to_remove, to_add = plan['to_remove'], plan['to_add']
                if to_remove or to_add:
                    changed = True
                if only_if_changed and not changed:
                    return {"status": "unchanged", "changed": False, "links": plan['total'], "mic_active": mic_active}

                failed = 0
                for link_id in to_remove:
                    if self._run_cmd(['pw-link', '-d', str(link_id)]) != 0:
                        failed += 1
                for out_id, in_id in to_add:
                    if self._run_cmd(['pw-link', str(out_id), str(in_id)]) != 0:
                        failed += 1
                if failed:
                    add_log_throttled(f"Audio link operation failed ({failed})", "link-op", 30)

                if not quiet or changed:
                    add_log(f"Matrix Synced ({plan['mode']}). Links: {plan['total']}")
                if not quiet:
                    self._run_cmd(['notify-send', '-t', '1500', 'MeetShare Pro',
                                   f'Audio Synced: {plan["mode"]} ({plan["total"]} links)'])
                return {"status": "success", "changed": changed, "links": plan['total'], "mic_active": mic_active}
            except Exception as e:
                add_log_throttled(f"Sync Error: {str(e)}", "sync-error", 30)
                return {"status": "error", "changed": False}

    def prepare_virtual_cam(self):
        dev = '/dev/video2'
        try:
            devs = subprocess.check_output(['v4l2-ctl', '--list-devices'], stderr=subprocess.DEVNULL, timeout=3).decode()
        except Exception:
            devs = ''

        if "MPV Virtual Cam" not in devs:
            try:
                r = subprocess.run(['sudo', '-n', 'modprobe', 'v4l2loopback', 'devices=1', 'exclusive_caps=1,1,1,1', 'card_label=MPV Virtual Cam', 'video_nr=2'], timeout=5, capture_output=True)
                if r.returncode != 0:
                    add_log("Virtual cam unavailable (one-time root setup needed). Window sharing still works.")
                    return None
            except Exception as e:
                add_log(f"v4l2 setup skipped: {e}")
                return None
            time.sleep(0.5)
            try:
                devs = subprocess.check_output(['v4l2-ctl', '--list-devices'], stderr=subprocess.DEVNULL, timeout=3).decode()
            except Exception:
                devs = ''

        if "MPV Virtual Cam" not in devs:
            return None

        if not os.access(dev, os.W_OK):
            try:
                subprocess.run(['sudo', '-n', 'chmod', '666', dev], timeout=5, capture_output=True)
            except Exception:
                pass
        if not os.access(dev, os.W_OK):
            add_log(f"{dev} not writable; skipping virtual cam. Window sharing still works.")
            return None
        return dev

    def launch(self):
        with self._launch_lock:
            if self._launching:
                return {"status": "busy"}
            self._launching = True
        Thread(target=self._run_launch, daemon=True).start()
        return {"status": "launching"}

    def _run_launch(self):
        try:
            self._launch()
        except Exception as e:
            add_log_throttled(f"Launch Error: {e}", "launch-error", 5)
        finally:
            with self._launch_lock:
                self._launching = False

    def _launch(self):
        try:
            file = subprocess.check_output(['zenity', '--file-selection']).decode().strip()
            if not file:
                return {"status": "cancelled"}

            if os.path.exists(IPC_SOCKET): os.remove(IPC_SOCKET)

            proc = subprocess.Popen(['mpv', f'--input-ipc-server={IPC_SOCKET}', '--title=MeetShare_MPV', '--ao=pipewire', '--sub-auto=fuzzy', file])
            add_log(f"Launched: {os.path.basename(file)}")

            wf_proc = None
            time.sleep(1.5)
            cam_dev = self.prepare_virtual_cam()
            if cam_dev:
                try:
                    clients = json.loads(subprocess.check_output(
                        ['hyprctl', 'clients', '-j'], stderr=subprocess.DEVNULL, timeout=3).decode())
                    for c in clients:
                        if 'MeetShare_MPV' in c.get('title', ''):
                            x, y = c['at'][0], c['at'][1]
                            w = (c['size'][0] // 2) * 2
                            h = (c['size'][1] // 2) * 2
                            geom_str = f"{x},{y} {w}x{h}"
                            add_log(f"Streaming MeetShare_MPV ({geom_str}) to MPV Virtual Cam...")
                            wf_proc = subprocess.Popen(['wf-recorder', '-r', '30', '--geometry', geom_str, '-c', 'rawvideo', '--pixel-format', 'yuv420p', '-m', 'v4l2', '-f', cam_dev])
                            break
                except Exception as e:
                    add_log(f"wf-recorder launch error: {e}")

            def monitor():
                proc.wait()
                if wf_proc:
                    try:
                        wf_proc.terminate()
                        wf_proc.wait(timeout=2)
                    except Exception:
                        try:
                            wf_proc.kill()
                        except Exception:
                            pass
                add_log("MPV Closed. Auto-Cleanup...")
                self.sync()

            Thread(target=monitor, daemon=True).start()
            return self.sync()
        except Exception as e:
            add_log(f"Launch Error: {e}")
            return {"status": "error"}

class MeetServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    def __init__(self, addr, handler):
        self.engine = MeetEngine()
        super().__init__(addr, handler)

def auto_reconcile(engine):
    delay = 2.0
    while True:
        time.sleep(delay)
        try:
            result = engine.sync(quiet=True, only_if_changed=True)
            delay = 2.0 if result.get('changed') else min(4.0, delay + 0.5)
        except Exception as e:
            add_log_throttled(f"Reconcile Error: {e}", "reconcile", 60)
            delay = min(4.0, delay + 0.5)

if __name__ == "__main__":
    add_log("MeetShare Engine Fixed")
    with MeetServer(("127.0.0.1", PORT), FastAPIHandler) as httpd:
        Thread(target=auto_reconcile, args=(httpd.engine,), daemon=True).start()
        httpd.serve_forever()
