"""tools.workers_without_the_script: a tool's spawn workers (TFOpt's pool) do not run a plain script again."""
import subprocess
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "src"
SCRIPT = f"""
import multiprocessing as mp, sys
sys.path.insert(0, {str(SRC)!r})
from pktmodels import tools
print("top level", flush=True)
with tools.workers_without_the_script():
    with mp.get_context("spawn").Pool(2) as pool:
        print(pool.map(abs, [-1, -2, -3]), flush=True)
print("file kept:", hasattr(sys.modules["__main__"], "__file__"), flush=True)
"""


def _run(tmp_path, script):
    f = tmp_path / "plain.py"
    f.write_text(script)
    return subprocess.run([sys.executable, str(f)], cwd=tmp_path, capture_output=True, text=True, timeout=120)


def test_spawn_workers_do_not_rerun_a_plain_script(tmp_path):
    r = _run(tmp_path, SCRIPT)
    assert r.returncode == 0, r.stderr
    assert r.stdout.splitlines() == ["top level", "[1, 2, 3]", "file kept: True"]


def test_without_it_they_do(tmp_path):
    """What the guard is for: Python's spawn runs the main script again in each worker (here the run then hangs)."""
    f = tmp_path / "plain.py"
    f.write_text(SCRIPT.replace("with tools.workers_without_the_script():", "if True:"))
    p = subprocess.Popen([sys.executable, str(f)], cwd=tmp_path, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         text=True, start_new_session=True)
    try:
        out, _ = p.communicate(timeout=20)
    except subprocess.TimeoutExpired:
        import os, signal
        os.killpg(p.pid, signal.SIGKILL)
        out, _ = p.communicate()
    assert out.count("top level") > 1
