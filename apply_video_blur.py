"""Apply the subtitle blur band as a standalone video stage."""
import argparse
import os
import subprocess

from utils.video_profiles import get_blur_filter_params
from utils.ffmpeg import get_codec_config


def apply_blur(source, output, start, end, intensity, quality="p4", device="auto"):
    params = get_blur_filter_params(start, end, intensity)
    tmp = output + ".part.mp4"
    graph = (f"[0:v]split[m][s];[s]crop={params['crop']},{params['blur']}[sb];"
             f"[m][sb]overlay={params['overlay']}[vout]")
    def _command(codec):
        return ["ffmpeg", "-y", "-i", source, "-filter_complex", graph,
                "-map", "[vout]", "-map", "0:a?", "-c:v", codec["codec"],
                "-preset", codec["preset"], "-cq", codec["cq"], "-b:v", codec["b:v"],
                "-maxrate", codec["maxrate"], "-c:a", "copy", tmp]

    codec = get_codec_config(quality, device)
    try:
        try:
            subprocess.run(_command(codec), check=True)
        except subprocess.CalledProcessError:
            if codec["codec"] != "h264_nvenc":
                raise
            if os.path.exists(tmp):
                os.remove(tmp)
            print("[BLUR] NVENC thất bại; thử lại bằng libx264.")
            subprocess.run(_command(get_codec_config(quality, "cpu")), check=True)
        os.replace(tmp, output)
        return True
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--start", type=int, default=80)
    parser.add_argument("--end", type=int, default=95)
    parser.add_argument("--intensity", type=int, default=10)
    parser.add_argument("--quality", default="p4")
    parser.add_argument("--device", default="auto")
    args = parser.parse_args()
    apply_blur(args.input, args.output, args.start, args.end, args.intensity, args.quality, args.device)
