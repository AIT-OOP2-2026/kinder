"""Demucs を使って曲をボーカルと伴奏に分離する。

動作確認環境は Python 3.11。仮想環境で以下をインストールする。
python -m pip install demucs==4.0.1 torch==2.5.1 torchaudio==2.5.1 numpy==1.26.4 soundfile==0.14.0
初回の分離時に Demucs の学習済みモデルが取得される。
"""

from collections import deque
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
import os
import re
import subprocess
import sys
import tempfile


# 生成AI（ChatGPT）による実装。実機での Demucs 動作確認は別途実施する。
_progress_callback = ContextVar("separation_progress_callback", default=None)
_ansi_escape = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
_percentage = re.compile(r"(?:^|\s)(\d{1,3})%")


@contextmanager
def separation_progress(callback):
    """現在の処理に進捗通知先を設定する。通知値は 0〜99。"""
    token = _progress_callback.set(callback)
    try:
        yield
    finally:
        _progress_callback.reset(token)


def _run_demucs(source: Path, output: Path) -> None:
    command = [
        sys.executable, "-m", "demucs.separate", "-n", "htdemucs",
        "--two-stems", "vocals", "--out", str(output), str(source),
    ]
    environment = os.environ.copy()
    if sys.prefix != sys.base_prefix:
        # 仮想環境を使う場合はモデルもプロジェクト側に保持する。
        environment.setdefault("TORCH_HOME", str(Path(sys.prefix) / "torch"))
    try:
        process = subprocess.Popen(
            command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            bufsize=0, env=environment,
        )
    except OSError as exc:
        raise RuntimeError(f"Demucs を起動できませんでした: {exc}") from exc

    # tqdm は改行ではなく復帰文字で進捗を更新する。
    tail = deque(maxlen=12)
    pending = ""
    callback = _progress_callback.get()
    try:
        with process.stdout:
            while chunk := process.stdout.read(4096):
                pending += chunk.decode("utf-8", errors="replace")
                lines = re.split(r"[\r\n]", pending)
                pending = lines.pop()[-8192:]
                for line in lines:
                    line = _ansi_escape.sub("", line).strip()
                    if line:
                        tail.append(line[-1000:])
                    match = _percentage.search(line)
                    if match and callback:
                        callback(min(int(match.group(1)), 99))
        if pending.strip():
            tail.append(_ansi_escape.sub("", pending).strip()[-1000:])
        returncode = process.wait()
    finally:
        if process.poll() is None:
            process.terminate()
            process.wait()

    if returncode:
        detail = "\n".join(tail)
        if re.search(r"No module named ['\"]?demucs\b", detail):
            detail = "実行中の Python 環境に Demucs がありません。Demucs をインストールしてください。"
        raise RuntimeError(f"Demucs の分離に失敗しました（終了コード {returncode}）。\n{detail}")


def separate(input_path: str, out_dir: str) -> tuple[str, str]:
    """分離した WAV のパスをボーカル、伴奏の順に返す。"""
    source = Path(input_path).expanduser().resolve()
    if not source.is_file():
        raise FileNotFoundError(f"入力音源が見つかりません: {source}")
    if source.suffix.lower() not in {".mp3", ".wav"}:
        raise ValueError("入力音源には MP3 または WAV を指定してください。")

    destination = Path(out_dir).expanduser().resolve()
    vocals = destination / "vocals.wav"
    accompaniment = destination / "accompaniment.wav"
    if source in {vocals, accompaniment}:
        raise ValueError("入力音源と出力先のファイルが重複しています。")
    destination.mkdir(parents=True, exist_ok=True)

    # 一時ディレクトリに出力し、分離に成功してから結果を配置する。
    with tempfile.TemporaryDirectory(prefix=".demucs-", dir=destination) as temp:
        temporary = Path(temp)
        _run_demucs(source, temporary)
        candidates = list(temporary.rglob("vocals.wav"))
        if len(candidates) != 1:
            raise RuntimeError("Demucs のボーカル出力を特定できませんでした。")
        vocal_result = candidates[0]
        accompaniment_result = next(
            (path for name in ("no_vocals.wav", "accompaniment.wav")
             if (path := vocal_result.with_name(name)).is_file()),
            None,
        )
        if accompaniment_result is None:
            raise RuntimeError("Demucs の伴奏出力が見つかりませんでした。")
        os.replace(vocal_result, vocals)
        os.replace(accompaniment_result, accompaniment)

    return str(vocals), str(accompaniment)
