"""Tests for secure .env generation used by the Docker quick-start script."""

import os
import pty
import select
import stat
import subprocess
import textwrap
import time
from pathlib import Path

import pytest
from dotenv import dotenv_values

import scripts.generate_admin_credentials as credential_generator
from scripts.generate_admin_credentials import ADMIN_KEYS, _env_assignment, write_admin_values


def test_generated_credentials_are_upserted_and_env_file_is_private(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "NVIDIA_API_KEY=nvapi-example\n"
        "ADMIN_USERNAME=\n"
        "ADMIN_PASSWORD_HASH=\n"
        "ADMIN_TOTP_SECRET=old-secret\n"
        "ADMIN_SESSION_SECRET=\n"
        "ADMIN_SESSION_TTL_MINUTES=30\n"
        "ADMIN_USERNAME=duplicate\n",
        encoding="utf-8",
    )
    values = {
        "ADMIN_USERNAME": "allo-admin",
        "ADMIN_PASSWORD_HASH": "$2b$12$abcdefghijklmnopqrstuv0123456789ABCDEFGHIJKLMNOPQRSTUV",
        "ADMIN_SESSION_SECRET": "session_secret-with-safe-characters_123456789",
    }

    result = write_admin_values(env_file, values)

    parsed = dotenv_values(result)
    assert {key: parsed[key] for key in ADMIN_KEYS} == values
    assert parsed["NVIDIA_API_KEY"] == "nvapi-example"
    assert parsed["ADMIN_SESSION_TTL_MINUTES"] == "30"
    assert parsed["ADMIN_USERNAME"] == "allo-admin"
    assert "ADMIN_TOTP_SECRET" not in parsed
    assert result.read_text(encoding="utf-8").count("ADMIN_USERNAME=") == 1
    assert "ADMIN_PASSWORD_HASH='$2b$12$" in result.read_text(encoding="utf-8")
    assert stat.S_IMODE(result.stat().st_mode) == 0o600


def test_bcrypt_value_is_single_quoted_for_compose_env_files():
    assert _env_assignment("ADMIN_PASSWORD_HASH", "$2b$12$hash") == "ADMIN_PASSWORD_HASH='$2b$12$hash'"
    assert _env_assignment("ADMIN_USERNAME", "allo-admin") == "ADMIN_USERNAME=allo-admin"


def test_password_setup_reprompts_after_invalid_or_unconfirmed_passwords(monkeypatch, capsys):
    username_inputs = iter(["sajjan"])
    password_inputs = iter([
        "too-short",
        "é" * 37,  # Valid character count, but more than bcrypt's 72-byte limit.
        "correct-password-123",
        "wrong-confirmation",
        "correct-horse-battery",
        "correct-horse-battery",
    ])
    monkeypatch.setattr("builtins.input", lambda _prompt: next(username_inputs))
    monkeypatch.setattr(credential_generator.getpass, "getpass", lambda _prompt: next(password_inputs))
    real_gensalt = credential_generator.bcrypt.gensalt
    monkeypatch.setattr(credential_generator.bcrypt, "gensalt", lambda rounds: real_gensalt(rounds=4))

    values = credential_generator._generate_values()

    assert values["ADMIN_USERNAME"] == "sajjan"
    assert set(values) == set(ADMIN_KEYS)
    assert len(values["ADMIN_SESSION_SECRET"]) >= 32
    assert credential_generator.bcrypt.checkpw(
        b"correct-horse-battery", values["ADMIN_PASSWORD_HASH"].encode("ascii")
    )
    errors = capsys.readouterr().err
    assert "at least 16 characters" in errors
    assert "at most 72 UTF-8 bytes" in errors
    assert "Passwords did not match" in errors


def test_write_admin_values_rejects_partial_or_unknown_value_sets(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("NVIDIA_API_KEY=nvapi-example\n", encoding="utf-8")
    with pytest.raises(ValueError):
        write_admin_values(env_file, {"ADMIN_USERNAME": "allo-admin"})


def _run_script_under_pty(script, cwd, env, *, fail_context=None, deadline_s=20.0, eof_grace_s=2.0):
    """Run a bash script under a pty and return (returncode, output_text).

    Fail with diagnostics if the script neither exits nor reaches pty EOF
    within ``deadline_s``.

    Why the grace poll: bash closes its pty fds during kernel exit teardown
    *before* it becomes a zombie, so the master side reports EOF/EIO while
    ``waitpid()`` (what ``Popen.poll()`` calls) can still transiently report
    "no exit yet". Under CPU contention that window stretches to ~100ms,
    which made these tests fail with "run.sh did not finish within 20
    seconds" even though run.sh had already printed all of its output and
    reached ``exit``. After pty EOF, keep polling for the real exit for
    ``eof_grace_s`` before declaring a hang, instead of trusting a single
    stale ``poll()`` result. A genuinely hung script (no EOF within
    ``deadline_s``) is still killed after the normal 20s deadline.
    """
    master_fd, slave_fd = pty.openpty()
    process = subprocess.Popen(
        ["bash", str(script)],
        cwd=cwd,
        stdin=slave_fd,
        stdout=slave_fd,
        stderr=slave_fd,
        env=env,
        close_fds=True,
    )
    os.close(slave_fd)
    output = bytearray()
    eof_seen = False
    deadline = time.monotonic() + deadline_s
    while process.poll() is None and time.monotonic() < deadline:
        ready, _, _ = select.select([master_fd], [], [], 0.2)
        if not ready:
            continue
        try:
            chunk = os.read(master_fd, 4096)
        except OSError:
            # Every slave fd is closed: the script and its children finished
            # their work and bash is exiting. waitpid() may still miss the
            # exit for a short window, so stop reading and grace-poll below.
            eof_seen = True
            break
        if chunk:
            output.extend(chunk)
    if eof_seen and process.poll() is None:
        grace_deadline = time.monotonic() + eof_grace_s
        while process.poll() is None and time.monotonic() < grace_deadline:
            time.sleep(0.02)
    hung = process.poll() is None
    if hung:
        process.kill()
        process.wait()
    while True:
        ready, _, _ = select.select([master_fd], [], [], 0)
        if not ready:
            break
        try:
            chunk = os.read(master_fd, 4096)
            if not chunk:
                break
            output.extend(chunk)
        except OSError:
            break
    os.close(master_fd)
    if hung:
        fake_log = ""
        if fail_context is not None:
            try:
                fake_log = Path(fail_context).read_text(encoding="utf-8")
            except OSError:
                pass
        pytest.fail(
            f"{Path(script).name} did not finish within {int(deadline_s)} seconds\n"
            f"fake docker log: {fake_log!r}\n"
            f"output so far: {output.decode('utf-8', errors='replace')!r}"
        )
    return process.returncode, output.decode("utf-8", errors="replace")


def test_run_sh_reports_credential_setup_failure_without_starting_app(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    run_script = Path(__file__).resolve().parents[1] / "run.sh"
    (repo / "run.sh").write_text(run_script.read_text(encoding="utf-8"), encoding="utf-8")
    (repo / ".env.example").write_text(
        "NVIDIA_API_KEY=nvapi-test-key\n"
        "ADMIN_USERNAME=\n"
        "ADMIN_PASSWORD_HASH=\n"
        "ADMIN_SESSION_SECRET=\n",
        encoding="utf-8",
    )

    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    fake_docker = fake_bin / "docker"
    fake_docker.write_text(
        textwrap.dedent(
            """\
            #!/usr/bin/env bash
            set -euo pipefail
            if [[ "$1" == "compose" ]]; then shift; fi
            if [[ "${1:-}" == "version" ]]; then exit 0; fi
            printf '%s\\n' "$*" >> "$FAKE_DOCKER_LOG"
            case "${1:-}" in
              build) exit 0 ;;
              run) exit 17 ;;
              up) exit 0 ;;
              *) exit 99 ;;
            esac
            """
        ),
        encoding="utf-8",
    )
    fake_docker.chmod(0o755)

    env = os.environ.copy()
    env["PATH"] = f"{fake_bin}:{env['PATH']}"
    env["FAKE_DOCKER_LOG"] = str(tmp_path / "docker.log")

    returncode, output = _run_script_under_pty(
        repo / "run.sh", repo, env, fail_context=tmp_path / "docker.log"
    )

    text = output
    assert returncode != 0
    assert "Admin credential setup did not complete" in text
    assert "Allo was not started" in text
    log = (tmp_path / "docker.log").read_text(encoding="utf-8").splitlines()
    assert log[0] == "build chatbot"
    assert log[1].startswith("run --rm --no-deps --user ")
    assert "python /app/scripts/generate_admin_credentials.py --env-file /workspace/.env" in log[1]
    assert "up -d" not in log


def test_run_sh_builds_then_runs_generator_to_populate_new_env(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    run_script = Path(__file__).resolve().parents[1] / "run.sh"
    (repo / "run.sh").write_text(run_script.read_text(encoding="utf-8"), encoding="utf-8")
    (repo / ".env.example").write_text(
        "NVIDIA_API_KEY=nvapi-test-key\n"
        "NVIDIA_MODEL=nvidia/test-model\n"
        "ADMIN_USERNAME=\n"
        "ADMIN_PASSWORD_HASH=\n"
        "ADMIN_SESSION_SECRET=\n",
        encoding="utf-8",
    )

    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    fake_docker = fake_bin / "docker"
    fake_docker.write_text(
        textwrap.dedent(
            """\
            #!/usr/bin/env bash
            set -euo pipefail
            if [[ "$1" == "compose" ]]; then shift; fi
            if [[ "${1:-}" == "version" ]]; then exit 0; fi
            printf '%s\\n' "$*" >> "$FAKE_DOCKER_LOG"
            case "${1:-}" in
              build|up) exit 0 ;;
              run)
                shift
                mount=''
                while (($#)); do
                  if [[ "$1" == "-v" ]]; then mount="$2"; shift 2; else shift; fi
                done
                host_dir="${mount%%:/workspace}"
                python3 - "$host_dir/.env" <<'PYGEN'
            import sys
            from pathlib import Path
            path = Path(sys.argv[1])
            text = path.read_text()
            for key, value in {
                "ADMIN_USERNAME": "allo-admin",
                "ADMIN_PASSWORD_HASH": "'$2b$12$generated-hash'",
                "ADMIN_SESSION_SECRET": "generated-session-secret-1234567890",
            }.items():
                import re
                text = re.sub(rf"(?m)^{key}=.*$", f"{key}={value}", text)
            path.write_text(text)
            PYGEN
                echo "fake credential script wrote .env"
                exit 0 ;;
              *) echo "Unexpected fake docker command: $*" >&2; exit 99 ;;
            esac
            """
        ),
        encoding="utf-8",
    )
    fake_docker.chmod(0o755)

    env = os.environ.copy()
    env["PATH"] = f"{fake_bin}:{env['PATH']}"
    env["FAKE_DOCKER_LOG"] = str(tmp_path / "docker.log")

    returncode, output = _run_script_under_pty(
        repo / "run.sh", repo, env, fail_context=tmp_path / "docker.log"
    )

    assert returncode == 0, output
    log = (tmp_path / "docker.log").read_text(encoding="utf-8").splitlines()
    assert log[0] == "build chatbot"
    assert log[1].startswith("run --rm --no-deps --user ")
    assert "python /app/scripts/generate_admin_credentials.py --env-file /workspace/.env" in log[1]
    assert log[2] == "up -d"
    env_values = dotenv_values(repo / ".env")
    assert env_values["ADMIN_USERNAME"] == "allo-admin"
    assert env_values["ADMIN_PASSWORD_HASH"] == "$2b$12$generated-hash"
    assert stat.S_IMODE((repo / ".env").stat().st_mode) == 0o600


def test_pty_runner_grace_polls_for_exit_after_pty_eof(tmp_path):
    """The pty runner must not declare a hang from a single stale poll().

    Regression for the intermittent "run.sh did not finish within 20 seconds"
    failures under full-suite load: bash closes its pty fds during kernel exit
    teardown before it becomes a zombie, so the master side reports EOF/EIO
    while ``Popen.poll()`` can still transiently report "no exit yet". The old
    harness broke on EIO, called ``poll()`` once, saw ``None``, and killed a
    run.sh that had already printed all of its output. This test stretches
    that EOF-to-exit window deterministically: the script closes stdio,
    lingers, and only then exits.
    """
    repo = tmp_path / "repo"
    repo.mkdir()
    script = repo / "slow-teardown.sh"
    script.write_text(
        textwrap.dedent(
            """\
            #!/usr/bin/env bash
            set -euo pipefail
            echo "work complete"
            exec 0<&- 1>&- 2>&-
            sleep 0.4
            exit 0
            """
        ),
        encoding="utf-8",
    )

    returncode, output = _run_script_under_pty(script, repo, os.environ.copy())

    assert returncode == 0, output
    assert "work complete" in output
