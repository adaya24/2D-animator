import io
import logging
import os
import shlex
import tarfile
import time

import docker
import redis
from botocore.exceptions import ClientError

from llm_service import generate_manim_code
from render_service import validate_manim_code
from storage import create_storage_client

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("animation-worker")

redis_client = redis.Redis.from_url(
    os.getenv("REDIS_URL", "redis://redis:6379/0"),
    decode_responses=True,
)
JOB_TTL_SECONDS = int(os.getenv("JOB_TTL_SECONDS", "86400"))
RENDER_TIMEOUT = int(os.getenv("MANIM_RENDER_TIMEOUT", "300"))
MAX_VIDEO_BYTES = int(os.getenv("MAX_VIDEO_BYTES", str(100 * 1024 * 1024)))
RENDERER_IMAGE = os.getenv("RENDERER_IMAGE", "animation-renderer:latest")
S3_BUCKET = os.getenv("S3_BUCKET", "animations")


def _update_job(job_id: str, **values: str) -> None:
    key = f"animation-job:{job_id}"
    redis_client.hset(key, mapping=values)
    redis_client.expire(key, JOB_TTL_SECONDS)


def _make_code_archive(source: str) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as archive:
        content = source.encode("utf-8")
        info = tarfile.TarInfo("generated_animation.py")
        info.size = len(content)
        info.mode = 0o444
        archive.addfile(info, io.BytesIO(content))
    return buffer.getvalue()


def _render_in_container(source: str, job_id: str) -> bytes:
    client = docker.from_env(timeout=15)
    volumes = []
    staging = None
    renderer = None

    try:
        input_volume = client.volumes.create(name=f"animation-{job_id}-input")
        volumes.append(input_volume)

        staging = client.containers.create(
            RENDERER_IMAGE,
            command=["-c", "chown -R 1000:1000 /input && sleep 30"],
            entrypoint=["/bin/sh"],
            volumes={input_volume.name: {"bind": "/input", "mode": "rw"}},
            network_disabled=True,
            read_only=True,
            tmpfs={"/tmp": "rw,nosuid,nodev,size=16m"},
            mem_limit="128m",
            pids_limit=32,
            cap_drop=["ALL"],
            cap_add=["CHOWN"],
            security_opt=["no-new-privileges:true"],
            user="0:0",
        )
        staging.start()
        if not staging.put_archive("/input", _make_code_archive(source)):
            raise RuntimeError("Could not stage generated animation code.")
        staging.remove(force=True)
        staging = None

        render_command = [
            "manim",
            "-ql",
            "--media_dir",
            "/output",
            "/input/generated_animation.py",
            "GeneratedAnimation",
        ]
        shell_command = (
            f"{shlex.join(render_command)}; code=$?; "
            'printf "%s" "$code" > /tmp/manim-exit-code; '
            'sleep 30; exit "$code"'
        )
        renderer = client.containers.create(
            RENDERER_IMAGE,
            command=["-c", shell_command],
            entrypoint=["/bin/sh"],
            volumes={
                input_volume.name: {"bind": "/input", "mode": "ro"},
            },
            network_disabled=True,
            read_only=True,
            tmpfs={
                "/tmp": "rw,nosuid,nodev,size=256m",
                "/output": "rw,nosuid,nodev,size=512m,uid=1000,gid=1000,mode=755",
            },
            mem_limit=os.getenv("RENDERER_MEMORY_LIMIT", "2g"),
            nano_cpus=int(os.getenv("RENDERER_NANO_CPUS", "2000000000")),
            pids_limit=128,
            cap_drop=["ALL"],
            security_opt=["no-new-privileges:true"],
            user="1000:1000",
            environment={"HOME": "/tmp", "MPLCONFIGDIR": "/tmp/matplotlib"},
        )
        renderer.start()
        deadline = time.monotonic() + RENDER_TIMEOUT
        render_exit_code = None
        while time.monotonic() < deadline:
            renderer.reload()
            if renderer.status in {"exited", "dead"}:
                break
            exit_result = renderer.exec_run(
                ["/bin/sh", "-c", "cat /tmp/manim-exit-code 2>/dev/null"]
            )
            if exit_result.exit_code == 0:
                render_exit_code = int(exit_result.output.decode("utf-8").strip())
                break
            time.sleep(1)
        if render_exit_code is None and renderer.status not in {"exited", "dead"}:
            renderer.kill()
            raise TimeoutError(
                f"Manim rendering exceeded the configured {RENDER_TIMEOUT}-second timeout."
            )

        if render_exit_code != 0:
            logs = renderer.logs(stdout=False, stderr=True, tail=80).decode(
                "utf-8", errors="replace"
            )
            raise RuntimeError(logs[-4000:] or "Manim rendering failed.")

        video_path = "/output/videos/generated_animation/480p15/GeneratedAnimation.mp4"
        size_result = renderer.exec_run(
            [
                "python",
                "-c",
                "import os, sys; print(os.path.getsize(sys.argv[1]))",
                video_path,
            ]
        )
        if size_result.exit_code != 0:
            logs = renderer.logs(stdout=True, stderr=True, tail=80).decode(
                "utf-8", errors="replace"
            )
            raise RuntimeError(
                logs[-4000:] or "Manim completed without producing the expected video."
            )
        video_size = int(size_result.output.decode("utf-8").strip())
        if video_size > MAX_VIDEO_BYTES:
            raise RuntimeError("Rendered video exceeds the size limit.")
        video_result = renderer.exec_run(["cat", video_path])
        if video_result.exit_code != 0:
            raise RuntimeError("Could not read the rendered video from the container.")
        return video_result.output
    finally:
        for container in (staging, renderer):
            if container is not None:
                try:
                    container.remove(force=True)
                except docker.errors.NotFound:
                    pass
        for volume in volumes:
            try:
                volume.remove(force=True)
            except docker.errors.NotFound:
                pass
        client.close()


def _ensure_bucket(storage) -> None:
    try:
        storage.head_bucket(Bucket=S3_BUCKET)
    except ClientError as error:
        code = error.response.get("Error", {}).get("Code")
        if code not in {"404", "NoSuchBucket", "NotFound"}:
            raise
        try:
            storage.create_bucket(Bucket=S3_BUCKET)
        except ClientError as create_error:
            if create_error.response.get("Error", {}).get("Code") != "BucketAlreadyOwnedByYou":
                raise


def process_animation_job(job_id: str, prompt: str) -> None:
    started = time.monotonic()
    try:
        _update_job(job_id, status="generating", message="Generating animation code.")
        source = generate_manim_code(prompt)
        validate_manim_code(source)
        _update_job(
            job_id,
            status="rendering",
            message="Rendering animation.",
            code=source,
        )

        video = _render_in_container(source, job_id)
        storage = create_storage_client()
        _ensure_bucket(storage)
        video_key = f"animations/{job_id}/GeneratedAnimation.mp4"
        storage.put_object(
            Bucket=S3_BUCKET,
            Key=video_key,
            Body=video,
            ContentType="video/mp4",
        )
        _update_job(
            job_id,
            status="completed",
            message="Animation rendered successfully.",
            video_key=video_key,
        )
        logger.info(
            "Completed animation job %s in %.1f seconds",
            job_id,
            time.monotonic() - started,
        )
    except Exception as error:
        logger.exception("Animation job %s failed", job_id)
        try:
            _update_job(
                job_id,
                status="failed",
                message=f"Animation generation failed: {error}",
            )
        except redis.RedisError:
            logger.exception("Could not store failure state for job %s", job_id)
        raise
