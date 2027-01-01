"""Start the connected development stack on Linux. Run from the project root."""
import os
import secrets
import shutil
import signal
import socket
import subprocess as sp
import sys
import tempfile
import time
from pathlib import Path
from urllib.request import urlopen

PROJECT = 'linkedin'
PORTS = [8765, 18434]
OPEN_PATH = '/'
ROOT = Path(__file__).resolve().parents[1]
HOST = '127.0.0.1'
STATE = Path.home() / '.local/share/zead-local' / PROJECT
STATE.mkdir(mode=0o700, parents=True, exist_ok=True)
children = []
containers = []
environment = {k:v for k,v in os.environ.items() if not k.startswith(('VITE_', 'ASPNETCORE_', 'PRODUCTION_API_URL'))}
environment.update(PYTHONDONTWRITEBYTECODE='1', DOTNET_ENVIRONMENT='Development', ASPNETCORE_ENVIRONMENT='Development')

def url(port):
    return f'http://{HOST}:{port}'

def start(args, cwd=ROOT, **env):
    child = sp.Popen(args, cwd=cwd, env={**environment, **env}, start_new_session=True)
    children.append(child)
    return child

def check():
    for child in children:
        if child.poll() is not None:
            raise RuntimeError(f'{child.args[0]} stopped unexpectedly ({child.returncode})')

def wait(port, path='/', timeout=120):
    until = time.monotonic() + timeout
    while time.monotonic() < until:
        check()
        try:
            if path is None:
                with socket.create_connection((HOST,port), timeout=1):
                    return
            with urlopen(url(port)+path, timeout=3) as response:
                if response.status == 200:
                    return
        except OSError:
            time.sleep(.4)
    raise TimeoutError(f'Service unavailable on {port} {path}')

def stop():
    for child in reversed(children):
        if child.poll() is None:
            try:
                os.killpg(child.pid, signal.SIGTERM)
                child.wait(timeout=8)
            except sp.TimeoutExpired:
                os.killpg(child.pid, signal.SIGKILL)
                child.wait()
            except ProcessLookupError:
                pass
    for cid in containers:
        sp.run(['docker','stop','-t','10',cid], stdout=sp.DEVNULL)

def interrupt(*_):
    raise KeyboardInterrupt

def launch():
    start(['bash','start.sh'])
    wait(18434,'/api/tags')
    wait(8765,'/api/status')

DEMO_PORT = 4863


def launch_demo():
    # Keep the demo and its public credentials on a separate origin.
    start([sys.executable, 'front-deploy/run.py'], TMPDIR=str(TEMP))
    wait(DEMO_PORT, timeout=300)
    print('DEMO zead ' + url(DEMO_PORT) + '/', flush=True)


if __name__ == '__main__':
    with_demo = sys.argv[1:] == ['--with-demo']
    if sys.argv[1:] and not with_demo:
        sys.exit('Usage: python3 ops/local.py [--with-demo]')
    os.chdir(ROOT)
    os.umask(0o077)
    signal.signal(signal.SIGTERM, interrupt)
    with tempfile.TemporaryDirectory(prefix=PROJECT+'-local-') as temp:
        TEMP = Path(temp)
        try:
            for port in PORTS + ([DEMO_PORT] if with_demo else []):
                with socket.socket() as sock:
                    sock.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
                    sock.bind((HOST,port))
            launch()
            if with_demo:
                launch_demo()
            print('READY '+url(PORTS[0])+OPEN_PATH, flush=True)
            while True:
                check()
                time.sleep(1)
        except KeyboardInterrupt:
            pass
        finally:
            stop()
