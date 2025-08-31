import os
import boto3
import logging
import subprocess

# ---------- Config ----------
OUTPUT_BUCKET = "input-videos-1"
FFMPEG_PATH = "/opt/bin/ffmpeg"
FFMPEG_LOGLEVEL = "warning"
APPLY_DEINTERLACE = False
SCALE_HEIGHT = None

# ---------- Setup ----------
logger = logging.getLogger()
logger.setLevel(logging.INFO)
s3 = boto3.client("s3")

# ---------- Lambda Entrypoint ----------
def lambda_handler(event, context):
    record = event["Records"][0]["s3"]
    in_bucket = record["bucket"]["name"]
    in_key = record["object"]["key"]
    video_name = os.path.splitext(os.path.basename(in_key))[0] + "4K"

    logger.info(f"Started FFmpeg cleaning: s3://{in_bucket}/{in_key}")

    os.makedirs("/tmp", exist_ok=True)
    src_path = "/tmp/src.mp4"
    clean_path = "/tmp/clean.mp4"

    s3.download_file(in_bucket, in_key, src_path)
    logger.info("Downloaded source video")

    run_ffmpeg_clean(src_path, clean_path, deinterlace=APPLY_DEINTERLACE, scale_height=SCALE_HEIGHT)

    # Upload cleaned video
    s3.upload_file(clean_path, OUTPUT_BUCKET, f"enhanced/{video_name}.mp4")
    logger.info(f"Uploaded cleaned video to s3://{OUTPUT_BUCKET}/enhanced/{video_name}.mp4")
    return {"status": "ok"}


def run_ffmpeg_clean(in_path, out_path, deinterlace=False, scale_height=None):
    if not os.path.exists(FFMPEG_PATH):
        raise RuntimeError(f"FFmpeg not found at {FFMPEG_PATH}")

    vf = []
    if deinterlace:
        vf.append("yadif=0:-1:0")
    vf.append("hqdn3d=1.5:1.5:6:6")
    vf.append("unsharp=5:5:1.0:5:5:0.0")
    vf.append("eq=gamma=1.05:contrast=1.05")
    if scale_height:
        vf.append(f"scale=-2:{int(scale_height)}")
    vf.append("format=yuv420p")

    cmd = [
        FFMPEG_PATH,
        "-hide_banner",
        "-loglevel", FFMPEG_LOGLEVEL,
        "-y",
        "-i", in_path,
        "-vf", ",".join(vf),
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "18",
        "-movflags", "+faststart",
        out_path
    ]
    logger.info(f"Running FFmpeg: {' '.join(cmd)}")
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg failed: {proc.stderr.decode('utf-8', errors='ignore')}")
